"""Public restaurant QR API tests."""

from utils.qr_signing import sign_restaurant_table
from tests.conftest import admin_client, client


def test_public_menu_invalid_org(client):
    r = client.get("/api/v1/public/restaurant/99999/invalid-table/menu")
    assert r.status_code in (403, 404, 422)


def test_public_menu_with_signed_token(admin_client):
    cli, headers, org_id = admin_client
    table = cli.post(
        "/api/v1/restaurant/tables",
        json={"name": "QR Table", "seats": 2, "zone": "Patio"},
        headers=headers,
    )
    assert table.status_code == 200
    slug = table.json().get("slug") or "qr-table"
    token = sign_restaurant_table(org_id, slug)
    menu = cli.get(
        f"/api/v1/public/restaurant/{org_id}/{slug}/menu",
        params={"token": token, "exp": 0},
    )
    assert menu.status_code == 200, menu.text
    assert "menu" in menu.json()
