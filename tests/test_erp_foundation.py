import unittest
import uuid
from datetime import date, datetime, timedelta
from database.db import get_session, init_db, ProductRow, OrganizationRow, UserRow
from services.services import AuthService, InventoryService, SalesService

def _seed_org_and_user():
    init_db()
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="ERP Org", slug=f"erp-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="ERP User",
            email=f"erp-{suffix}@test.local",
            password_hash="ERPPass1!",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.commit()
        return org.id, user.id, user.email


class MockUser:
    def __init__(self, id: int, organization_id: int, role: str):
        self.id = id
        self.organization_id = organization_id
        self.role = role
    def can_access(self, module: str) -> bool:
        return True


class ERPFoundationTests(unittest.TestCase):
    def setUp(self):
        init_db()

    def test_phase_1_product_typing(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        inv_svc = InventoryService(auth)
        sales_svc = SalesService(inv_svc, auth)

        # 1. Create a storable product
        p_store = inv_svc.add_product("Storable Widget", 10.0, 5.0, 10, 2, product_type="storable")
        self.assertEqual(p_store.product_type, "storable")

        # 2. Create a service product
        p_service = inv_svc.add_product("Consulting Fee", 100.0, 0.0, 0, 0, product_type="service")
        self.assertEqual(p_service.product_type, "service")

        # Seed accounts needed for transaction validation
        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("4000", "Sales", "revenue")
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        # 3. Try to sell storable product exceeding stock (should fail)
        with self.assertRaises(ValueError):
            sales_svc.create_sale(p_store.id, 15)

        # 4. Try to sell service product (should succeed even though stock is 0!)
        sale = sales_svc.create_sale(p_service.id, 5)
        self.assertIsNotNone(sale)
        self.assertEqual(sale.product_name, "Consulting Fee")
        self.assertEqual(sale.total_revenue, 500.0)

        # Verify stock of service is still 0
        with get_session() as db:
            p_row = db.get(ProductRow, p_service.id)
            self.assertEqual(p_row.stock, 0)

    def test_phase_2_customer_architecture(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import CRMService, InvoiceService
        crm_svc = CRMService(auth)
        invoice_svc = InvoiceService(auth)

        # 1. Create a CRM Contact
        from database.db import CrmContactRow
        with get_session() as db:
            contact = CrmContactRow(
                organization_id=org_id,
                name="John Doe",
                company="Doe Enterprises",
                email="john@doe.local",
                phone="555-0199",
                created_by="ERP User"
            )
            db.add(contact)
            db.commit()
            contact_id = contact.id

        # 2. Create invoice linking to CRM Contact
        inv = invoice_svc.create_invoice(
            customer_name="",  # should default to contact name
            customer_email="",  # should default to contact email
            customer_address="",  # should default to contact company
            customer_id=contact_id,
            created_by=user_id
        )

        self.assertEqual(inv.customer_name, "John Doe")
        self.assertEqual(inv.customer_email, "john@doe.local")
        self.assertEqual(inv.customer_address, "Doe Enterprises")
        self.assertEqual(inv.customer_id, contact_id)

        # 3. Retrieve Customer Profile and check fields
        profile = crm_svc.get_customer_profile(contact_id)
        self.assertEqual(profile["customer"]["name"], "John Doe")
        self.assertEqual(profile["outstanding_balance"], 0.0)
        self.assertEqual(profile["total_purchases"], 0.0)

    def test_phase_3_invoice_erp_integration(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import CRMService, InvoiceService, InventoryService, AccountsService
        inv_svc = InventoryService(auth)
        acc_svc = AccountsService(auth)
        invoice_svc = InvoiceService(auth, accounts=acc_svc)
        crm_svc = CRMService(auth)
        
        # Seed accounts needed for transaction validation
        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("1100", "AR", "asset"),
                ("1200", "Inventory", "asset"),
                ("4000", "Sales", "revenue"),
                ("2100", "Tax", "liability"),
                ("5000", "COGS", "expense")
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        # 1. Create a CRM Contact
        from database.db import CrmContactRow
        with get_session() as db:
            contact = CrmContactRow(
                organization_id=org_id,
                name="Jane Doe",
                company="Jane Corp",
                created_by="ERP User"
            )
            db.add(contact)
            db.commit()
            contact_id = contact.id

        # 2. Create products
        p_store = inv_svc.add_product("Widget X", 10.0, 4.0, 10, 2, product_type="storable")
        p_service = inv_svc.add_product("Service Y", 50.0, 0.0, 0, 0, product_type="service")

        # 3. Create invoice draft and add lines
        inv = invoice_svc.create_invoice(
            customer_name="Jane Doe",
            customer_email="",
            customer_id=contact_id,
            created_by=user_id
        )
        invoice_svc.add_line(inv.id, p_store.id, p_store.name, 3.0, 10.0)
        invoice_svc.add_line(inv.id, p_service.id, p_service.name, 1.0, 50.0)

        # 4. Confirm invoice
        inv_confirmed = invoice_svc.confirm(inv.id)
        self.assertEqual(inv_confirmed.status, "Confirmed")

        # 5. Asserts:
        # Stock: storable reduced (10 - 3 = 7), service untouched
        with get_session() as db:
            prod_store = db.get(ProductRow, p_store.id)
            prod_svc = db.get(ProductRow, p_service.id)
            self.assertEqual(prod_store.stock, 7)
            self.assertEqual(prod_svc.stock, 0)

            # Central SaleRow logs exist (2 logs)
            from database.db import SaleRow
            sales = db.query(SaleRow).filter_by(organization_id=org_id, invoice_id=inv.id).all()
            self.assertEqual(len(sales), 2)
            self.assertEqual(sum(s.quantity * s.unit_price for s in sales), 80.0)

            # Inventory movement exists (signed quantity negative)
            from database.db import InventoryMovementRow
            movements = db.query(InventoryMovementRow).filter_by(organization_id=org_id, product_id=p_store.id, type="SALE").all()
            self.assertEqual(len(movements), 1)
            self.assertEqual(movements[0].quantity, -3.0)
            self.assertEqual(movements[0].type, "SALE")

            # Double-entry journals check
            from database.db import JournalEntryRow
            journals = db.query(JournalEntryRow).filter_by(organization_id=org_id).all()
            self.assertTrue(len(journals) >= 2)

    def test_phase_3b_invoice_cancel_reverses_erp(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InvoiceService, InventoryService, AccountsService
        inv_svc = InventoryService(auth)
        acc_svc = AccountsService(auth)
        invoice_svc = InvoiceService(auth, accounts=acc_svc)

        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("1100", "AR", "asset"),
                ("1200", "Inventory", "asset"),
                ("4000", "Sales", "revenue"),
                ("2100", "Tax", "liability"),
                ("5000", "COGS", "expense"),
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        p_store = inv_svc.add_product("Cancel Widget", 10.0, 4.0, 10, 2, product_type="storable")
        inv = invoice_svc.create_invoice(
            customer_name="Cancel Customer",
            customer_email="",
            created_by=user_id,
        )
        invoice_svc.add_line(inv.id, p_store.id, p_store.name, 3.0, 10.0)
        invoice_svc.confirm(inv.id)

        cancelled = invoice_svc.cancel(inv.id)
        self.assertEqual(cancelled.status, "Cancelled")

        with get_session() as db:
            from database.db import SaleRow, InventoryMovementRow, JournalEntryRow

            prod = db.get(ProductRow, p_store.id)
            self.assertEqual(prod.stock, 10)

            sales = db.query(SaleRow).filter_by(organization_id=org_id, invoice_id=inv.id).all()
            self.assertEqual(len(sales), 0)

            returns = db.query(InventoryMovementRow).filter_by(
                organization_id=org_id, product_id=p_store.id, type="RETURN"
            ).all()
            self.assertEqual(len(returns), 1)
            self.assertEqual(returns[0].quantity, 3.0)

            refs = {
                j.reference
                for j in db.query(JournalEntryRow).filter_by(organization_id=org_id).all()
            }
            self.assertIn(f"INV-AR-{inv.id}", refs)
            self.assertIn(f"INV-AR-REV-{inv.id}", refs)
            self.assertIn(f"INV-COGS-{inv.id}", refs)
            self.assertIn(f"INV-COGS-REV-{inv.id}", refs)

    def test_phase_4_payment_workflow(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import CRMService, InvoiceService, InventoryService, AccountsService
        inv_svc = InventoryService(auth)
        acc_svc = AccountsService(auth)
        invoice_svc = InvoiceService(auth, accounts=acc_svc)
        crm_svc = CRMService(auth)
        
        # Seed accounts
        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("1100", "AR", "asset"),
                ("1200", "Inventory", "asset"),
                ("4000", "Sales", "revenue"),
                ("2100", "Tax", "liability"),
                ("5000", "COGS", "expense")
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        # 1. Create CRM Contact
        from database.db import CrmContactRow
        with get_session() as db:
            contact = CrmContactRow(
                organization_id=org_id,
                name="Alice Doe",
                company="Alice Corp",
                created_by="ERP User"
            )
            db.add(contact)
            db.commit()
            contact_id = contact.id

        # 2. Create product & invoice
        p_store = inv_svc.add_product("Widget Z", 10.0, 4.0, 10, 2, product_type="storable")
        inv = invoice_svc.create_invoice(
            customer_name="Alice Doe",
            customer_email="",
            customer_id=contact_id,
            created_by=user_id
        )
        invoice_svc.add_line(inv.id, p_store.id, p_store.name, 5.0, 10.0)
        
        invoice_svc.confirm(inv.id)
        
        # 3. Partial Payment
        inv_part = invoice_svc.receive_payment(inv.id, 20.0, payment_method="cash", reference="REF1")
        self.assertEqual(inv_part.status, "Partially Paid")
        self.assertEqual(inv_part.amount_paid, 20.0)

        # 4. Check CRM statement
        profile = crm_svc.get_customer_profile(contact_id)
        self.assertEqual(profile["outstanding_balance"], 38.0)
        self.assertEqual(len(profile["payment_history"]), 1)
        self.assertEqual(profile["payment_history"][0]["amount"], 20.0)

        # 5. Full Payment
        inv_full = invoice_svc.receive_payment(inv.id, 38.0, payment_method="bank", reference="REF2")
        self.assertEqual(inv_full.status, "Paid")
        self.assertEqual(inv_full.amount_paid, 58.0)

        # 6. Re-check CRM statement
        profile = crm_svc.get_customer_profile(contact_id)
        self.assertEqual(profile["outstanding_balance"], 0.0)
        self.assertEqual(len(profile["payment_history"]), 2)

    def test_phase_5_sales_unification(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InvoiceService, InventoryService, AccountsService, SalesService
        from services.restaurant_service import RestaurantService
        
        inv_svc = InventoryService(auth)
        acc_svc = AccountsService(auth)
        sales_svc = SalesService(inv_svc, auth, accounts=acc_svc)
        invoice_svc = InvoiceService(auth, accounts=acc_svc)
        rest_svc = RestaurantService(auth, sales=sales_svc, invoices=invoice_svc, inventory=inv_svc)

        # Seed accounts
        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("1100", "AR", "asset"),
                ("1200", "Inventory", "asset"),
                ("4000", "Sales", "revenue"),
                ("2100", "Tax", "liability"),
                ("5000", "COGS", "expense")
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        # Seed restaurant floor store layout JSON with at least one table
        store = rest_svc.load()
        store["tables"] = [{"id": "t1", "name": "Table 1", "status": "vacant"}]
        rest_svc.save(store)

        # 1. Create product and served item
        p_store = inv_svc.add_product("Spaghetti", 12.0, 5.0, 20, 2, product_type="storable")
        
        # Add a manual kitchen ticket for that table
        ticket = rest_svc.create_manual_ticket("Spaghetti", 2.0, 12.0, table_id="t1")
        
        # Link it to the inventory product
        store = rest_svc.load()
        for tk in store.get("tickets", []):
            if tk["id"] == ticket["id"]:
                tk["product_id"] = p_store.id
                tk["status"] = "served"
        rest_svc.save(store)

        # 2. Close table tab - which syncs, confirms, and pays the invoice
        res = rest_svc.close_table("t1", payment_method="cash")
        self.assertEqual(res["invoice_status"], "Paid")

        # 3. Assert SaleRow contains restaurant line items
        with get_session() as db:
            from database.db import SaleRow
            sales = db.query(SaleRow).filter_by(organization_id=org_id, product_id=p_store.id).all()
            if len(sales) != 1:
                for idx, s in enumerate(sales):
                    print(f"DEBUG SALE: {idx}: qty={s.quantity}, price={s.unit_price}, invoice_id={s.invoice_id}, created_by={s.created_by}")
            self.assertEqual(len(sales), 1)
            self.assertEqual(sales[0].quantity, 2)
            self.assertEqual(sales[0].unit_price, 12.0)
            
            # Stock is correctly decremented (20 - 2 = 18)
            p_row = db.get(ProductRow, p_store.id)
            self.assertEqual(p_row.stock, 18)

    def test_phase_6_transfer_token_network(self):
        # 1. Register Receiver and Supplier orgs
        r_oid, r_uid, r_email = _seed_org_and_user()
        s_oid, s_uid, s_email = _seed_org_and_user()
        
        with get_session() as db:
            # Set explicit business names so that validate_token preview matches
            from database.db import OrganizationRow
            r_org = db.get(OrganizationRow, r_oid)
            r_org.name = "Recv Org"
            s_org = db.get(OrganizationRow, s_oid)
            s_org.name = "Supp Org"
            db.commit()

        # Setup auth mocks
        r_auth = AuthService()
        r_auth._organization_id = r_oid
        r_auth._user = MockUser(id=r_uid, organization_id=r_oid, role="admin")

        s_auth = AuthService()
        s_auth._organization_id = s_oid
        s_auth._user = MockUser(id=s_uid, organization_id=s_oid, role="admin")

        from services.transfer_token_service import TransferTokenService
        from services.services import InventoryService
        
        r_inv = InventoryService(r_auth)
        s_inv = InventoryService(s_auth)
        r_trf = TransferTokenService(r_auth, r_inv)
        s_trf = TransferTokenService(s_auth, s_inv)

        # Create products in both orgs
        p_r = r_inv.add_product("Tokenized SKU", 20.0, 10.0, 0, 2, product_type="storable")
        p_s = s_inv.add_product("Tokenized SKU", 20.0, 10.0, 50, 2, product_type="storable")

        # Create transfer request
        req = r_trf.create_stock_request(lines=[{"product_id": p_r.id, "quantity": 10}])
        tok = r_trf.generate_token(req["id"])
        
        self.assertTrue(tok["token"].startswith("TRF-"))

        # Fulfill transfer (dispatch)
        preview = s_trf.validate_token(tok["token"])
        self.assertEqual(preview["receiving_business_name"], "Recv Org")

        s_trf.dispatch_transfer(
            req["id"],
            lines=[{"item_id": preview["items"][0]["id"], "quantity": 10, "from_product_id": p_s.id}]
        )

        # Receive transfer
        r_trf.receive_transfer(req["id"])

        # Check final stocks
        with get_session() as db:
            prod_r = db.get(ProductRow, p_r.id)
            prod_s = db.get(ProductRow, p_s.id)
            self.assertEqual(prod_r.stock, 10)
            self.assertEqual(prod_s.stock, 40)

    def test_phase_7_inventory_movement_ledger(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InventoryService, SalesService
        inv_svc = InventoryService(auth)
        sales_svc = SalesService(inv_svc, auth)

        # 1. Product Addition (Opening Balance)
        p = inv_svc.add_product("Spanner A", 15.0, 7.0, 15, 2, product_type="storable")
        
        with get_session() as db:
            from database.db import InventoryMovementRow
            mv_opening = db.query(InventoryMovementRow).filter_by(organization_id=org_id, product_id=p.id, type="OPENING_BALANCE").all()
            self.assertEqual(len(mv_opening), 1)
            self.assertEqual(mv_opening[0].quantity, 15.0)

        # 2. POS sale (Sale movement)
        sales_svc.create_sale(p.id, 3)
        
        with get_session() as db:
            mv_sale = db.query(InventoryMovementRow).filter_by(organization_id=org_id, product_id=p.id, type="SALE").all()
            self.assertEqual(len(mv_sale), 1)
            self.assertEqual(mv_sale[0].quantity, -3.0)

        # 3. Manual Stock adjustments
        inv_svc.update_stock(p.id, 5)
        
        with get_session() as db:
            mv_adj = db.query(InventoryMovementRow).filter_by(organization_id=org_id, product_id=p.id, type="ADJUSTMENT").all()
            self.assertEqual(len(mv_adj), 1)
            self.assertEqual(mv_adj[0].quantity, 5.0)

    def test_phase_8_accounting_maturity(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import AccountsService, InvoiceService, InventoryService
        acc_svc = AccountsService(auth)
        inv_svc = InventoryService(auth)
        invoice_svc = InvoiceService(auth, accounts=acc_svc)

        # 1. Seed chart of accounts
        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("1100", "AR", "asset"),
                ("1200", "Inventory", "asset"),
                ("3000", "Equity", "equity"),
                ("4000", "Sales", "revenue"),
                ("2100", "Tax", "liability"),
                ("5000", "COGS", "expense")
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        # Fetch resolved account mappings
        code_map = acc_svc._account_ids_by_code(("1000", "1100", "1200", "3000", "4000", "2100", "5000"))

        # 2. Record journal entries for Cash Flow Statement testing
        acc_svc.create_journal_entry("JE-1", date.today(), "Sale", [
            {"account_id": code_map["1000"], "debit": 100.0, "credit": 0.0},
            {"account_id": code_map["4000"], "debit": 0.0, "credit": 100.0}
        ], created_by=user_id)

        acc_svc.create_journal_entry("JE-2", date.today(), "Purchase Asset", [
            {"account_id": code_map["1200"], "debit": 50.0, "credit": 0.0},
            {"account_id": code_map["1000"], "debit": 0.0, "credit": 50.0}
        ], created_by=user_id)

        acc_svc.create_journal_entry("JE-3", date.today(), "Capital Injection", [
            {"account_id": code_map["1000"], "debit": 200.0, "credit": 0.0},
            {"account_id": code_map["3000"], "debit": 0.0, "credit": 200.0}
        ], created_by=user_id)

        # 3. Test Trial Balance
        tb = acc_svc.get_trial_balance()
        self.assertTrue(len(tb) >= 7)
        total_deb = sum(x["debit"] for x in tb)
        total_cred = sum(x["credit"] for x in tb)
        self.assertAlmostEqual(total_deb, total_cred)

        # 4. Test Cash Flow
        cf = acc_svc.get_cash_flow_statement()
        self.assertEqual(cf["operating"], 100.0)
        self.assertEqual(cf["investing"], -50.0)
        self.assertEqual(cf["financing"], 200.0)
        self.assertEqual(cf["net_change"], 250.0)
        self.assertEqual(cf["ending_balance"], 250.0)

        # 5. Test AR Aging
        p = inv_svc.add_product("Item T", 100.0, 50.0, 10, 2, product_type="storable")
        
        # Unpaid invoice past due 40 days
        inv1 = invoice_svc.create_invoice("Bob Aging", created_by=user_id)
        invoice_svc.add_line(inv1.id, p.id, p.name, 1.0, 100.0)
        
        with get_session() as db:
            from database.db import InvoiceRow
            row1 = db.get(InvoiceRow, inv1.id)
            row1.due_date = date.today() - timedelta(days=40)
            db.commit()
            
        invoice_svc.confirm(inv1.id)
        
        # Fetch AR aging report
        ar_aging = acc_svc.get_ar_aging()
        self.assertEqual(ar_aging["categories"]["31_60"], 116.0)
        self.assertEqual(ar_aging["total"], 116.0)

    def test_phase_9_reporting_unification(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InventoryService, SalesService, ExpenseService, ExpenseLimitService, FinanceService, InvoiceService, AccountsService
        from services.restaurant_service import RestaurantService
        
        inv_svc = InventoryService(auth)
        acc_svc = AccountsService(auth)
        sales_svc = SalesService(inv_svc, auth, accounts=acc_svc)
        limit_svc = ExpenseLimitService(auth)
        exp_svc = ExpenseService(limit_svc, auth)
        finance_svc = FinanceService(sales_svc, exp_svc)
        invoice_svc = InvoiceService(auth, accounts=acc_svc)
        rest_svc = RestaurantService(auth, sales=sales_svc, invoices=invoice_svc, inventory=inv_svc)

        # Seed accounts
        with get_session() as db:
            from database.db import AccountRow
            existing = {a.code: a for a in db.query(AccountRow).filter_by(organization_id=org_id).all()}
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("1100", "AR", "asset"),
                ("1200", "Inventory", "asset"),
                ("4000", "Sales", "revenue"),
                ("2100", "Tax", "liability"),
                ("5000", "COGS", "expense")
            ]:
                if code not in existing:
                    db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        p = inv_svc.add_product("Uni SKU", 10.0, 4.0, 100, 2, product_type="storable")

        # 1. POS Sale: Qty 5, Price 10.0 (Rev 50, Profit 30)
        sales_svc.create_sale(p.id, 5)

        # 2. Invoice: Qty 10, Price 10.0 (Rev 100, Profit 60)
        inv = invoice_svc.create_invoice("Alice Reporting", created_by=user_id)
        invoice_svc.add_line(inv.id, p.id, p.name, 10.0, 10.0)
        invoice_svc.confirm(inv.id)

        # 3. Restaurant order: Qty 2, Price 10.0 (Rev 20, Profit 12)
        store = rest_svc.load()
        store["tables"] = [{"id": "t1", "name": "Table 1", "status": "vacant"}]
        rest_svc.save(store)
        ticket = rest_svc.create_manual_ticket("Uni SKU", 2.0, 10.0, table_id="t1")
        
        store = rest_svc.load()
        for tk in store.get("tickets", []):
            if tk["id"] == ticket["id"]:
                tk["product_id"] = p.id
                tk["status"] = "served"
        rest_svc.save(store)
        rest_svc.close_table("t1", payment_method="cash")

        # Consolidated Dashboard Verification
        summ = finance_svc.summary()
        self.assertEqual(summ["revenue"], 170.0)
        self.assertEqual(summ["gross_profit"], 102.0)

    def test_phase_9b_financial_report_intervals(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InventoryService, SalesService, ExpenseService, ExpenseLimitService, FinanceService

        inv_svc = InventoryService(auth)
        sales_svc = SalesService(inv_svc, auth)
        exp_svc = ExpenseService(ExpenseLimitService(auth), auth)
        finance_svc = FinanceService(sales_svc, exp_svc)

        p = inv_svc.add_product("Report SKU", 20.0, 8.0, 50, 2, product_type="storable")
        sales_svc.create_sale(p.id, 2)  # revenue 40, profit 24
        exp_svc.add_expense("Office supplies", 10.0, "General")

        today = date.today()
        report = finance_svc.financial_report("day", start=today - timedelta(days=7), end=today)
        self.assertEqual(report["interval"], "day")
        self.assertGreaterEqual(len(report["rows"]), 1)
        self.assertEqual(report["totals"]["revenue"], 40.0)
        self.assertEqual(report["totals"]["profit"], 24.0)
        self.assertEqual(report["totals"]["expenses"], 10.0)
        self.assertEqual(report["totals"]["net"], 14.0)

        monthly = finance_svc.financial_report("month")
        self.assertEqual(monthly["interval"], "month")
        self.assertIn("totals", monthly)

    def test_invoice_affects_business_flag(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InventoryService, SalesService, ExpenseService, ExpenseLimitService, FinanceService, InvoiceService

        inv_svc = InventoryService(auth)
        sales_svc = SalesService(inv_svc, auth)
        exp_svc = ExpenseService(ExpenseLimitService(auth), auth)
        finance_svc = FinanceService(sales_svc, exp_svc)
        invoice_svc = InvoiceService(auth)

        p = inv_svc.add_product("Doc SKU", 50.0, 20.0, 100, 5, product_type="storable")
        stock_before = inv_svc.get_by_id(p.id).stock

        doc_inv = invoice_svc.create_invoice("Doc Customer", affects_business=False)
        invoice_svc.add_line(doc_inv.id, p.id, p.name, 2, 50.0)
        invoice_svc.confirm(doc_inv.id)

        summ = finance_svc.summary()
        self.assertEqual(summ["revenue"], 0.0)
        self.assertEqual(summ["sales_count"], 0)
        self.assertEqual(inv_svc.get_by_id(p.id).stock, stock_before)

        biz_inv = invoice_svc.create_invoice("Biz Customer", affects_business=True)
        invoice_svc.add_line(biz_inv.id, p.id, p.name, 1, 50.0)
        invoice_svc.confirm(biz_inv.id)

        summ2 = finance_svc.summary()
        self.assertEqual(summ2["revenue"], 50.0)
        self.assertEqual(summ2["sales_count"], 1)
        self.assertEqual(inv_svc.get_by_id(p.id).stock, stock_before - 1)

    def test_invoice_verification_qr(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InventoryService, InvoiceService
        from utils.qr_signing import sign_invoice, verify_invoice, invoice_verify_url

        inv_svc = InventoryService(auth)
        invoice_svc = InvoiceService(auth)
        p = inv_svc.add_product("QR SKU", 30.0, 10.0, 20, 1, product_type="storable")
        inv = invoice_svc.create_invoice("QR Customer")
        self.assertTrue(inv.public_id)
        invoice_svc.add_line(inv.id, p.id, p.name, 1, 30.0)

        token = sign_invoice(org_id, inv.public_id)
        self.assertTrue(verify_invoice(org_id, inv.public_id, token))
        self.assertFalse(verify_invoice(org_id, inv.public_id, "forged-token"))
        self.assertFalse(verify_invoice(org_id + 1, inv.public_id, token))

        url = invoice_verify_url(org_id, inv.public_id)
        self.assertIn(f"/api/v1/public/invoices/{org_id}/{inv.public_id}/view", url)
        self.assertIn("token=", url)

        from database.db import ProductRow, SaleRow, InvoiceRow, InvoicePaymentRow, InventoryMovementRow
        
        self.assertTrue(ProductRow.organization_id.index)
        self.assertTrue(InvoiceRow.organization_id.index)
        self.assertTrue(InvoiceRow.customer_id.index)
        self.assertTrue(InvoicePaymentRow.invoice_id.index)
        self.assertTrue(InventoryMovementRow.organization_id.index)
        self.assertTrue(InventoryMovementRow.product_id.index)
        self.assertTrue(SaleRow.organization_id.index)
        self.assertTrue(SaleRow.customer_id.index)
        self.assertTrue(SaleRow.invoice_id.index)

        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")

        from services.services import InventoryService
        inv_svc = InventoryService(auth)
        
        for i in range(15):
            inv_svc.add_product(f"Bulk SKU {i}", 10.0, 5.0, 5, 1, product_type="storable")

        paged = inv_svc.search_products(query="Bulk", page=1, page_size=5)
        self.assertEqual(len(paged.items), 5)
        self.assertEqual(paged.total, 15)

        paged_2 = inv_svc.search_products(query="Bulk", page=2, page_size=5)
        self.assertEqual(len(paged_2.items), 5)

    def test_services_flags_default_false(self):
        org_id, user_id, email = _seed_org_and_user()
        from utils.org_settings import get_services_flags, is_services_flag_enabled

        flags = get_services_flags(org_id)
        self.assertFalse(flags["catalog"])
        self.assertFalse(flags["job_cards"])
        self.assertFalse(is_services_flag_enabled(org_id, "catalog"))

    def test_product_create_without_type_defaults_storable(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv_svc = InventoryService(auth)
        p = inv_svc.add_product("Implicit Storable", 10.0, 4.0, 5, 1)
        self.assertEqual(p.product_type, "storable")

    def test_low_stock_excludes_services(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv_svc = InventoryService(auth)
        inv_svc.add_product("Low Part", 10.0, 4.0, 1, 5, product_type="storable")
        inv_svc.add_product("Labour", 80.0, 0.0, 0, 0, product_type="service")
        low = inv_svc.get_low_stock()
        names = {getattr(x, "name", None) or x.get("name") for x in low}
        self.assertIn("Low Part", names)
        self.assertNotIn("Labour", names)

    def test_transfer_rejects_service_product(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv_svc = InventoryService(auth)
        svc_prod = inv_svc.add_product("Install Fee", 50.0, 0.0, 0, 0, product_type="service")

        # Second org as transfer destination
        with get_session() as db:
            org2 = OrganizationRow(name="Dest Org", slug=f"dest-{uuid.uuid4().hex[:8]}", business_type="Other")
            db.add(org2)
            db.flush()
            db.commit()
            dest_id = org2.id

        with self.assertRaises(ValueError):
            inv_svc.request_inventory_transfer_to_workspace(
                dest_id, [(svc_prod.id, 1)], note="should fail"
            )

    def test_update_stock_rejects_service(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv_svc = InventoryService(auth)
        p = inv_svc.add_product("Consult", 100.0, 0.0, 0, 0, product_type="service")
        with self.assertRaises(ValueError):
            inv_svc.update_stock(p.id, 10)

    def test_pos_service_sale_skips_cogs_without_inventory_accounts(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv_svc = InventoryService(auth)
        sales_svc = SalesService(inv_svc, auth)

        with get_session() as db:
            from database.db import AccountRow
            for code, name, atype in [("1000", "Cash", "asset"), ("4000", "Sales", "revenue")]:
                db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        p = inv_svc.add_product("Hourly Rate", 120.0, 0.0, 0, 0, product_type="service")
        sale = sales_svc.create_sale(p.id, 2)
        self.assertEqual(sale.total_revenue, 240.0)
        self.assertEqual(sale.total_cost, 0.0)

    def test_compensate_failed_sale_skips_service_stock_restore(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv_svc = InventoryService(auth)
        sales_svc = SalesService(inv_svc, auth)
        p = inv_svc.add_product("Svc Comp", 40.0, 0.0, 0, 0, product_type="service")
        # Should not raise / should leave stock at 0
        sales_svc._compensate_failed_sale(sale_id=999999, product_id=p.id, quantity=3, oid=org_id)
        with get_session() as db:
            row = db.get(ProductRow, p.id)
            self.assertEqual(row.stock, 0)

    def test_job_cards_require_flag(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        from services.service_job_cards import ServicesFeatureDisabled, ServicesJobCardService
        from utils.org_settings import set_org_setting

        svc = ServicesJobCardService(auth)
        with self.assertRaises(ServicesFeatureDisabled):
            svc.list_job_cards()

        set_org_setting(org_id, "services", {"job_cards": True})
        created = svc.create_job_card(title="Brake service", customer_name="Ada", status="draft")
        self.assertEqual(created["title"], "Brake service")
        self.assertEqual(created["status"], "draft")
        listed = svc.list_job_cards()
        self.assertEqual(len(listed), 1)
        updated = svc.update_job_card(created["id"], status="in_progress")
        self.assertEqual(updated["status"], "in_progress")
        self.assertTrue(svc.delete_job_card(created["id"]))
        self.assertEqual(svc.list_job_cards(), [])
