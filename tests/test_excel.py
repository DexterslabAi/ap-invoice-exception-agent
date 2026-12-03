"""Excel template round trip: a filled template gives the same control results as the source data."""
from ap_agent.data_gen import build_dataset
from ap_agent.engine import Engine
from ap_agent.excel_io import export_template, load_workbook_data


def _codes(rows):
    return {r["item_id"]: sorted(f["code"] for f in r["findings"]) for r in rows if r["findings"]}


def test_template_round_trip_gives_the_same_exceptions(tmp_path):
    data = build_dataset()
    path = tmp_path / "ap.xlsx"
    export_template(data, path)
    back = load_workbook_data(path, data)
    assert len(back["invoices"]) == len(data["invoices"]) and len(back["vendors"]) == len(data["vendors"])
    assert _codes(Engine(back).run()) == _codes(Engine(data).run())


def test_export_neutralises_formula_injection(tmp_path):
    from openpyxl import load_workbook
    data = build_dataset()
    data["invoices"][0]["note_on_invoice"] = "=HYPERLINK(\"http://example.com\")"
    path = tmp_path / "ap.xlsx"
    export_template(data, path)
    ws = load_workbook(path)["Invoices"]
    col = [c.value for c in ws[1]].index("note_on_invoice")
    assert ws.cell(row=2, column=col + 1).value.startswith("'=")
