"""Token-based inter-business inventory transfers — no tenant browsing."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, or_
from sqlalchemy.orm import aliased

from database.db import (
    InventoryTransferAuditRow,
    InventoryTransferRequestItemRow,
    InventoryTransferRequestRow,
    OrganizationRow,
    ProductRow,
    SaleRow,
    BillRow,
    TRANSFER_TOKEN_STATUSES,
    get_session,
)
from utils.service_guard import audit_action
from utils.transfer_token import generate_transfer_token, normalize_transfer_token

DEFAULT_TOKEN_TTL_HOURS = 168  # 7 days
ACTIVE_TOKEN_STATUSES = {"draft", "requested", "partially_fulfilled", "dispatched", "partially_received"}


def _org_id(auth) -> int | None:
    u = getattr(auth, "current_user", None)
    return getattr(u, "organization_id", None) or getattr(auth, "organization_id", None)


def _uid(auth) -> int | None:
    u = getattr(auth, "current_user", None)
    return getattr(u, "id", None)


class TransferTokenService:
    def __init__(self, auth, inventory_service=None, accounts_service=None, sales_service=None):
        self._auth = auth
        self._inv = inventory_service
        self._acc = accounts_service
        self._sales = sales_service

    # ── Permissions (mirror inventory transfer roles) ─────────────────────────

    def _is_admin(self) -> bool:
        u = getattr(self._auth, "current_user", None)
        return (getattr(u, "role", None) or "").strip().lower() == "admin"

    def _is_manager(self) -> bool:
        u = getattr(self._auth, "current_user", None)
        return (getattr(u, "role", None) or "").strip().lower() == "manager"

    def _is_storekeeper(self) -> bool:
        u = getattr(self._auth, "current_user", None)
        return (getattr(u, "role", None) or "").strip().lower() == "inventory"

    def can_request_stock(self) -> bool:
        return self._is_admin() or self._is_storekeeper() or self._is_manager()

    def can_transfer_inventory(self) -> bool:
        return self._is_admin() or self._is_storekeeper()

    def can_receive_transfers(self) -> bool:
        return self._is_admin() or self._is_manager()

    def can_view_transfer_reports(self) -> bool:
        return self._is_admin() or self._is_manager()

    def capabilities(self) -> dict[str, bool]:
        return {
            "can_request_stock": self.can_request_stock(),
            "can_transfer_inventory": self.can_transfer_inventory(),
            "can_receive_transfers": self.can_receive_transfers(),
            "can_view_reports": self.can_view_transfer_reports(),
            # Legacy flags for Manager page compatibility
            "can_request": self.can_transfer_inventory(),
            "can_approve": self.can_receive_transfers(),
            "can_view_history": self.can_view_transfer_reports(),
        }

    # ── Audit ─────────────────────────────────────────────────────────────────

    def _audit(
        self,
        db,
        request_id: int,
        action: str,
        *,
        details: str = "",
        organization_id: int | None = None,
    ) -> None:
        db.add(
            InventoryTransferAuditRow(
                request_id=request_id,
                organization_id=organization_id or _org_id(self._auth),
                user_id=_uid(self._auth),
                action=action,
                details=details,
            )
        )

    # ── Receiver: request stock + token ───────────────────────────────────────

    def create_stock_request(
        self,
        *,
        lines: list[dict[str, Any]],
        notes: str = "",
        branch: str = "",
        transfer_mode: str = "stock_transfer",
    ) -> dict[str, Any]:
        if not self.can_request_stock():
            raise ValueError("You do not have permission to request stock.")
        oid = _org_id(self._auth)
        if not oid:
            raise ValueError("No workspace selected.")
        if not lines:
            raise ValueError("Add at least one requested product.")
        mode = (transfer_mode or "stock_transfer").strip().lower()
        if mode not in ("stock_transfer", "inter_business_sale"):
            raise ValueError("Invalid transfer mode.")

        with get_session() as db:
            req = InventoryTransferRequestRow(
                requesting_org_id=oid,
                branch=(branch or "").strip(),
                status="draft",
                transfer_mode=mode,
                notes=(notes or "").strip(),
                created_by=_uid(self._auth),
            )
            db.add(req)
            db.flush()
            for line in lines:
                pid = line.get("product_id")
                pname = (line.get("product_name") or "").strip()
                qty = int(line.get("quantity") or 0)
                if qty <= 0:
                    raise ValueError("Quantity must be positive.")
                if pid:
                    prod = db.get(ProductRow, int(pid))
                    if not prod or prod.organization_id != oid:
                        raise ValueError("Product not found in this workspace.")
                    if (getattr(prod, "product_type", "storable") or "storable") != "storable":
                        raise ValueError(
                            f"'{prod.name}' is a service and cannot be included in stock transfers."
                        )
                    pname = prod.name
                if not pname:
                    raise ValueError("Product name is required.")
                db.add(
                    InventoryTransferRequestItemRow(
                        request_id=req.id,
                        product_name=pname,
                        requested_product_id=int(pid) if pid else None,
                        requested_quantity=qty,
                    )
                )
            self._audit(db, req.id, "request.created", details=notes)
            db.commit()
            db.refresh(req)
            return self._request_out(db, req)

    def generate_token(self, request_id: int, *, ttl_hours: int = DEFAULT_TOKEN_TTL_HOURS) -> dict[str, Any]:
        if not self.can_request_stock():
            raise ValueError("You do not have permission to generate transfer tokens.")
        oid = _org_id(self._auth)
        with get_session() as db:
            req = db.get(InventoryTransferRequestRow, int(request_id))
            if not req or req.requesting_org_id != oid:
                raise ValueError("Request not found.")
            if req.status not in ("draft", "requested"):
                raise ValueError("Token can only be generated for draft or active requests.")
            if req.token and req.status == "requested":
                return self._request_out(db, req, include_qr=True)

            for _ in range(10):
                token = generate_transfer_token()
                clash = db.query(InventoryTransferRequestRow).filter_by(token=token).first()
                if not clash:
                    req.token = token
                    break
            else:
                raise ValueError("Could not generate unique token. Try again.")

            req.status = "requested"
            req.expires_at = datetime.now() + timedelta(hours=max(1, int(ttl_hours)))
            req.updated_at = datetime.now()
            self._audit(db, req.id, "token.generated", details=req.token)
            db.commit()
            db.refresh(req)
            return self._request_out(db, req, include_qr=True)

    # ── Sender: validate token (no tenant list) ───────────────────────────────

    def validate_token(self, raw_token: str) -> dict[str, Any]:
        if not self.can_transfer_inventory():
            raise ValueError("You do not have permission to transfer inventory.")
        token = normalize_transfer_token(raw_token)
        supplying_oid = _org_id(self._auth)
        if not supplying_oid:
            raise ValueError("No workspace selected.")

        with get_session() as db:
            req = db.query(InventoryTransferRequestRow).filter_by(token=token).first()
            if not req:
                raise ValueError("Transfer token not found.")
            self._expire_if_needed(db, req)
            if req.status == "expired":
                raise ValueError("This transfer token has expired.")
            if req.status in ("received", "cancelled"):
                raise ValueError("This transfer token is no longer active.")
            if req.requesting_org_id == supplying_oid:
                raise ValueError("You cannot fulfill a transfer request for your own workspace.")
            if req.expires_at and req.expires_at < datetime.now():
                req.status = "expired"
                self._audit(db, req.id, "token.expired")
                db.commit()
                raise ValueError("This transfer token has expired.")

            org = db.get(OrganizationRow, req.requesting_org_id)
            if not org:
                raise ValueError("Receiving business not found.")

            if not req.supplying_org_id:
                req.supplying_org_id = supplying_oid
                req.token_used_at = datetime.now()
            elif req.supplying_org_id != supplying_oid:
                raise ValueError("This token is already linked to another supplier.")

            self._audit(
                db,
                req.id,
                "token.viewed",
                organization_id=supplying_oid,
                details=token,
            )
            db.commit()
            out = self._request_out(db, req, partner_view=True)
            out["receiving_business_name"] = org.name
            out["branch"] = req.branch or ""
            return out

    def validate_receive_token(self, raw_token: str) -> dict[str, Any]:
        if not self.can_receive_transfers():
            raise ValueError("You do not have permission to receive transfers.")
        token = normalize_transfer_token(raw_token)
        receiving_oid = _org_id(self._auth)
        if not receiving_oid:
            raise ValueError("No workspace selected.")

        with get_session() as db:
            req = db.query(InventoryTransferRequestRow).filter_by(token=token).first()
            if not req:
                raise ValueError("Transfer token not found.")
            if req.requesting_org_id != receiving_oid:
                raise ValueError("This transfer request does not belong to your workspace.")
            self._expire_if_needed(db, req)
            if req.status == "expired":
                raise ValueError("This transfer token has expired.")
            if req.status in ("received", "cancelled"):
                raise ValueError("This transfer token is no longer active.")
            if req.status not in ("dispatched", "partially_fulfilled", "partially_received"):
                raise ValueError("No shipment is ready for this token yet.")

            org = db.get(OrganizationRow, req.supplying_org_id) if req.supplying_org_id else None
            out = self._request_out(db, req)
            out["supplying_business_name"] = org.name if org else "Unknown Supplier"
            return out

    # ── Sender: dispatch ──────────────────────────────────────────────────────

    def dispatch_transfer(
        self,
        request_id: int,
        *,
        lines: list[dict[str, Any]],
        transfer_mode: str | None = None,
    ) -> dict[str, Any]:
        if not self.can_transfer_inventory():
            raise ValueError("You do not have permission to dispatch transfers.")
        supplying_oid = _org_id(self._auth)
        if not supplying_oid:
            raise ValueError("No workspace selected.")

        with get_session() as db:
            req = db.get(InventoryTransferRequestRow, int(request_id))
            if not req or req.supplying_org_id != supplying_oid:
                raise ValueError("Transfer request not found.")
            self._expire_if_needed(db, req)
            if req.status not in ("requested", "partially_fulfilled"):
                raise ValueError("This request is not ready for dispatch.")

            if transfer_mode:
                mode = transfer_mode.strip().lower()
                if mode in ("stock_transfer", "inter_business_sale"):
                    req.transfer_mode = mode

            items = (
                db.query(InventoryTransferRequestItemRow)
                .filter_by(request_id=req.id)
                .all()
            )
            item_map = {it.id: it for it in items}
            total_dispatched = 0
            for line in lines:
                item_id = int(line.get("item_id"))
                qty = int(line.get("quantity") or 0)
                product_id = line.get("from_product_id") or line.get("product_id")
                if qty <= 0:
                    continue
                it = item_map.get(item_id)
                if not it:
                    raise ValueError(f"Line item {item_id} not found.")
                remaining = int(it.requested_quantity) - int(it.dispatched_quantity)
                if qty > remaining:
                    raise ValueError(
                        f"Cannot dispatch {qty} of '{it.product_name}'. Remaining: {remaining}"
                    )
                src = db.query(ProductRow).filter_by(id=int(product_id)).with_for_update().first() if product_id else None
                if not src or src.organization_id != supplying_oid:
                    raise ValueError(f"Select a valid source product for '{it.product_name}'.")
                if (getattr(src, "product_type", "storable") or "storable") != "storable":
                    raise ValueError(
                        f"'{src.name}' is a service and cannot be transferred as inventory."
                    )
                if int(src.stock) < qty:
                    raise ValueError(
                        f"Insufficient stock for '{src.name}'. Available: {src.stock}"
                    )
                src.stock = int(src.stock) - qty
                
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=supplying_oid,
                        product_id=src.id,
                        quantity=-float(qty),
                        type="TRANSFER_OUT",
                        reference=f"TRF-{req.token}",
                    )
                )
                
                it.from_product_id = int(src.id)
                it.dispatched_quantity = int(it.dispatched_quantity) + qty
                it.unit_price = float(src.price)
                it.unit_cost_price = float(src.cost_price)
                total_dispatched += qty

            if total_dispatched <= 0:
                raise ValueError("Dispatch at least one item.")

            all_done = all(
                int(it.dispatched_quantity) >= int(it.requested_quantity) for it in items
            )
            any_dispatched = any(int(it.dispatched_quantity) > 0 for it in items)
            if all_done:
                req.status = "dispatched"
            elif any_dispatched:
                req.status = "partially_fulfilled"
            req.updated_at = datetime.now()
            self._audit(
                db,
                req.id,
                "transfer.dispatched",
                organization_id=supplying_oid,
                details=json.dumps({"lines": lines}),
            )
            audit_action(
                self._auth,
                "inventory.transfer.dispatch",
                resource_type="inventory_transfer_request",
                resource_id=str(req.id),
            )
            db.commit()
            return self._request_out(db, req)

    # ── Receiver: accept / reject / partial receive ───────────────────────────

    def receive_transfer(
        self,
        request_id: int,
        *,
        lines: list[dict[str, Any]] | None = None,
        action: str = "accept",
    ) -> dict[str, Any]:
        if not self.can_receive_transfers():
            raise ValueError("You do not have permission to receive transfers.")
        receiving_oid = _org_id(self._auth)
        if not receiving_oid:
            raise ValueError("No workspace selected.")
        act = (action or "accept").strip().lower()

        with get_session() as db:
            req = db.get(InventoryTransferRequestRow, int(request_id))
            if not req or req.requesting_org_id != receiving_oid:
                raise ValueError("Transfer request not found.")
            if req.status not in ("dispatched", "partially_fulfilled", "partially_received"):
                raise ValueError("No shipment is ready to receive.")

            if act == "reject":
                req.status = "cancelled"
                req.received_by = _uid(self._auth)
                req.updated_at = datetime.now()
                self._audit(db, req.id, "transfer.rejected", details="Shipment rejected")
                db.commit()
                return self._request_out(db, req)

            items = (
                db.query(InventoryTransferRequestItemRow)
                .filter_by(request_id=req.id)
                .all()
            )
            item_map = {it.id: it for it in items}
            recv_lines = lines or [
                {
                    "item_id": it.id,
                    "quantity": int(it.dispatched_quantity) - int(it.received_quantity),
                }
                for it in items
                if int(it.dispatched_quantity) > int(it.received_quantity)
            ]
            total_received = 0
            for line in recv_lines:
                item_id = int(line.get("item_id"))
                qty = int(line.get("quantity") or 0)
                if qty <= 0:
                    continue
                it = item_map.get(item_id)
                if not it:
                    raise ValueError(f"Line item {item_id} not found.")
                pending = int(it.dispatched_quantity) - int(it.received_quantity)
                if qty > pending:
                    raise ValueError(
                        f"Cannot receive {qty} of '{it.product_name}'. Pending: {pending}"
                    )
                pname = (it.product_name or "").strip()
                dest = (
                    db.query(ProductRow)
                    .filter_by(organization_id=receiving_oid, name=pname)
                    .with_for_update()
                    .first()
                )
                if dest:
                    dest.stock = int(dest.stock) + qty
                    dest_prod = dest
                else:
                    dest_prod = ProductRow(
                        organization_id=receiving_oid,
                        name=pname,
                        price=float(it.unit_price),
                        cost_price=float(it.unit_cost_price),
                        stock=qty,
                        min_stock=0,
                    )
                    db.add(dest_prod)
                
                db.flush()
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=receiving_oid,
                        product_id=dest_prod.id,
                        quantity=float(qty),
                        type="TRANSFER_IN",
                        reference=f"TRF-{req.token}",
                    )
                )
                
                it.received_quantity = int(it.received_quantity) + qty
                total_received += qty

            if total_received <= 0:
                raise ValueError("Receive at least one item.")

            if req.transfer_mode == "inter_business_sale":
                self._post_inter_business_accounting(db, req, items)

            all_received = all(
                int(it.received_quantity) >= int(it.dispatched_quantity)
                for it in items
                if int(it.dispatched_quantity) > 0
            )
            any_received = any(int(it.received_quantity) > 0 for it in items)
            if all_received:
                req.status = "received"
            elif any_received:
                req.status = "partially_received"
            req.received_by = _uid(self._auth)
            req.updated_at = datetime.now()
            self._audit(
                db,
                req.id,
                "transfer.received",
                details=json.dumps({"action": act, "lines": recv_lines}),
            )
            audit_action(
                self._auth,
                "inventory.transfer.receive",
                resource_type="inventory_transfer_request",
                resource_id=str(req.id),
            )
            db.commit()
            return self._request_out(db, req)

    def cancel_request(self, request_id: int) -> dict[str, Any]:
        oid = _org_id(self._auth)
        if not self._is_admin():
            raise ValueError("Only workspace admins can cancel transfer requests.")
        with get_session() as db:
            req = db.get(InventoryTransferRequestRow, int(request_id))
            if not req:
                raise ValueError("Request not found.")
            if oid not in (req.requesting_org_id, req.supplying_org_id):
                raise ValueError("You cannot cancel this request.")
            if req.status in ("received", "cancelled", "expired"):
                raise ValueError("This request cannot be cancelled.")
            req.status = "cancelled"
            req.updated_at = datetime.now()
            self._audit(db, req.id, "transfer.cancelled")
            db.commit()
            return self._request_out(db, req)

    # ── Lists & reports ───────────────────────────────────────────────────────

    def list_incoming(self) -> list[dict]:
        oid = _org_id(self._auth)
        if not oid or not self.can_receive_transfers():
            return []
        statuses = ("requested", "partially_fulfilled", "dispatched", "partially_received")
        with get_session() as db:
            rows = (
                db.query(InventoryTransferRequestRow)
                .filter(
                    InventoryTransferRequestRow.requesting_org_id == oid,
                    InventoryTransferRequestRow.status.in_(statuses),
                )
                .order_by(desc(InventoryTransferRequestRow.created_at))
                .all()
            )
            return [self._request_out(db, r) for r in rows]

    def list_outgoing(self) -> list[dict]:
        oid = _org_id(self._auth)
        if not oid or not self.can_transfer_inventory():
            return []
        statuses = ("requested", "partially_fulfilled", "dispatched", "partially_received")
        with get_session() as db:
            rows = (
                db.query(InventoryTransferRequestRow)
                .filter(
                    InventoryTransferRequestRow.supplying_org_id == oid,
                    InventoryTransferRequestRow.status.in_(statuses),
                )
                .order_by(desc(InventoryTransferRequestRow.created_at))
                .all()
            )
            return [self._request_out(db, r, partner_view=True) for r in rows]

    def list_reports(self, report_type: str = "all", limit: int = 100) -> list[dict]:
        oid = _org_id(self._auth)
        if not oid or not self.can_view_transfer_reports():
            return []
        rt = (report_type or "all").strip().lower()
        with get_session() as db:
            q = db.query(InventoryTransferRequestRow).filter(
                or_(
                    InventoryTransferRequestRow.requesting_org_id == oid,
                    InventoryTransferRequestRow.supplying_org_id == oid,
                )
            )
            if rt == "incoming":
                q = q.filter(InventoryTransferRequestRow.requesting_org_id == oid)
            elif rt == "outgoing":
                q = q.filter(InventoryTransferRequestRow.supplying_org_id == oid)
            elif rt == "pending":
                q = q.filter(
                    InventoryTransferRequestRow.status.in_(
                        ("requested", "partially_fulfilled", "dispatched", "partially_received")
                    )
                )
            elif rt == "completed":
                q = q.filter(InventoryTransferRequestRow.status == "received")
            elif rt == "expired":
                q = q.filter(InventoryTransferRequestRow.status == "expired")

            rows = q.order_by(desc(InventoryTransferRequestRow.created_at)).limit(int(limit)).all()
            return [
                self._request_out(db, r, partner_view=(r.supplying_org_id == oid))
                for r in rows
            ]

    def get_audit_trail(self, request_id: int) -> list[dict]:
        oid = _org_id(self._auth)
        with get_session() as db:
            req = db.get(InventoryTransferRequestRow, int(request_id))
            if not req or oid not in (req.requesting_org_id, req.supplying_org_id or -1):
                raise ValueError("Request not found.")
            rows = (
                db.query(InventoryTransferAuditRow)
                .filter_by(request_id=req.id)
                .order_by(InventoryTransferAuditRow.created_at)
                .all()
            )
            return [
                {
                    "action": r.action,
                    "organization_id": r.organization_id,
                    "user_id": r.user_id,
                    "details": r.details,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _expire_if_needed(self, db, req: InventoryTransferRequestRow) -> None:
        if (
            req.expires_at
            and req.expires_at < datetime.now()
            and req.status in ACTIVE_TOKEN_STATUSES
        ):
            req.status = "expired"
            self._audit(db, req.id, "token.expired")

    def _post_inter_business_accounting(self, db, req, items) -> None:
        """Mode B: record sale on supplier, bill on receiver (best-effort)."""
        supplier_oid = req.supplying_org_id
        receiver_oid = req.requesting_org_id
        if not supplier_oid or not receiver_oid:
            return
        supplier_org = db.get(OrganizationRow, supplier_oid)
        total = 0.0
        for it in items:
            qty = int(it.received_quantity)
            if qty <= 0 or not it.from_product_id:
                continue
            total += float(it.unit_price) * qty
            db.add(
                SaleRow(
                    organization_id=supplier_oid,
                    product_id=int(it.from_product_id),
                    product_name=it.product_name,
                    quantity=qty,
                    unit_price=float(it.unit_price),
                    unit_cost=float(it.unit_cost_price),
                    created_by=_uid(self._auth),
                )
            )
        if total <= 0:
            return
        db.add(
            BillRow(
                organization_id=receiver_oid,
                bill_number=f"TRF-{req.token}",
                vendor_name=supplier_org.name if supplier_org else "Supplier",
                amount=round(total, 2),
                notes=f"Inter-business transfer {req.token}",
                created_by=_uid(self._auth),
            )
        )

    def _request_out(
        self,
        db,
        req: InventoryTransferRequestRow,
        *,
        include_qr: bool = False,
        partner_view: bool = False,
    ) -> dict[str, Any]:
        items = (
            db.query(InventoryTransferRequestItemRow)
            .filter_by(request_id=req.id)
            .all()
        )
        requesting_name = None
        supplying_name = None
        if not partner_view or req.supplying_org_id:
            ro = db.get(OrganizationRow, req.requesting_org_id)
            requesting_name = ro.name if ro else None
        if req.supplying_org_id and not partner_view:
            so = db.get(OrganizationRow, req.supplying_org_id)
            supplying_name = so.name if so else None
        elif partner_view:
            ro = db.get(OrganizationRow, req.requesting_org_id)
            requesting_name = ro.name if ro else "Receiving business"

        summary = ", ".join(
            f"{it.product_name} x{it.requested_quantity}" for it in items
        ) or "—"

        out: dict[str, Any] = {
            "id": req.id,
            "token": req.token,
            "status": req.status,
            "transfer_mode": req.transfer_mode,
            "branch": req.branch or "",
            "notes": req.notes or "",
            "expires_at": req.expires_at.isoformat() if req.expires_at else None,
            "created_at": req.created_at.isoformat() if req.created_at else None,
            "requesting_name": requesting_name,
            "supplying_name": supplying_name,
            "summary": summary,
            "items": [
                {
                    "id": it.id,
                    "product_name": it.product_name,
                    "requested_quantity": it.requested_quantity,
                    "dispatched_quantity": it.dispatched_quantity,
                    "received_quantity": it.received_quantity,
                    "requested_product_id": it.requested_product_id,
                    "from_product_id": it.from_product_id,
                    "unit_price": it.unit_price,
                    "unit_cost_price": it.unit_cost_price,
                }
                for it in items
            ],
        }
        if include_qr and req.token:
            out["qr_url"] = (
                f"https://api.qrserver.com/v1/create-qr-code/?size=200x200&data={req.token}"
            )
        return out
