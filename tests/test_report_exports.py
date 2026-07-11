"""Report export unit tests."""

from utils.report_exports import export_csv_bytes, export_excel_bytes, export_pdf_bytes


def test_csv_export():
    rows = [{"report_family": "sales", "record_type": "sale", "reference": "1", "item_name": "A", "amount": 100, "currency": "TZS", "status": "posted"}]
    data = export_csv_bytes(rows)
    assert b"sales" in data
    assert b"TZS" in data


def test_excel_export():
    rows = [{"report_family": "sales", "record_type": "sale", "reference": "1", "item_name": "A", "amount": 100, "currency": "TZS", "status": "posted", "category": "", "customer_name": "", "employee_name": "", "event_date": ""}]
    data = export_excel_bytes(rows, title="Sales")
    assert data[:2] == b"PK"


def test_pdf_export():
    rows = [{"report_family": "sales", "record_type": "sale", "reference": "1", "item_name": "A", "amount": 100, "currency": "TZS", "status": "posted"}]
    data = export_pdf_bytes(rows, title="Sales Report")
    assert data.startswith(b"%PDF")
