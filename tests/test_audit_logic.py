"""Logic fixes from the full audit: payment terms baseline date and related checks."""
import copy

from ap_agent.engine import DEFAULTS, Engine, baseline, proposal


def _sanctions(d):
    return next(i for i in d["invoices"] if i["vendor_id"] == "V-1016" and i["invoice_date"] == "2026-11-10" and i["received_date"] == "2026-11-25")


def test_terms_run_from_the_later_of_invoice_and_receipt_date_by_default(data):
    assert DEFAULTS["BASELINE_DATE"] == "Later of the two"
    inv = _sanctions(data)
    from datetime import date, timedelta
    assert inv["baseline_date"] == "2026-11-25"
    assert inv["due_date"] == str(date(2026, 11, 25) + timedelta(days=inv["payment_terms_days"]))


def test_each_baseline_setting_moves_open_invoices_only(data):
    out = {}
    for mode in ("Invoice date", "Receipt date", "Later of the two"):
        d = copy.deepcopy(data)
        Engine(d, {"BASELINE_DATE": mode})
        out[mode] = {i["invoice_id"]: i for i in d["invoices"]}
    late = _sanctions(data)["invoice_id"]
    assert out["Invoice date"][late]["baseline_date"] == "2026-11-10"
    assert out["Receipt date"][late]["baseline_date"] == out["Later of the two"][late]["baseline_date"] == "2026-11-25"
    shift = (out["Later of the two"][late]["due_date"], out["Invoice date"][late]["due_date"])
    assert shift[0] > shift[1]
    for i in data["invoices"]:
        if i["status"] != "Open":
            assert all(out[m][i["invoice_id"]]["due_date"] == i["due_date"] for m in out)


def test_back_dated_invoice_leaves_the_run_under_the_later_baseline(data):
    d = copy.deepcopy(data)
    cfg = {"BASELINE_DATE": "Invoice date"}
    rows = Engine(d, cfg).run()
    old = {x["invoice_id"] for x in proposal(d, rows, config=cfg)["included"]}
    rows2 = Engine(d, {"BASELINE_DATE": "Later of the two"}).run()
    new = {x["invoice_id"] for x in proposal(d, rows2)["included"]}
    assert new < old  # invoices received days after their date are paid on their full terms, not early


def test_extract_without_a_baseline_date_runs_from_the_invoice_date():
    inv = {"invoice_date": "2026-11-02", "received_date": "2026-11-06", "status": "Open", "payment_terms_days": 30, "due_date": "2026-12-02"}
    d = {"invoices": [inv]}
    from ap_agent.engine import apply_baseline
    apply_baseline(d, DEFAULTS)
    assert inv["baseline_date"] == "2026-11-06" and inv["due_date"] == "2026-12-06"
    assert baseline(inv, {"BASELINE_DATE": "Invoice date"}) == "2026-11-02"


def test_a_credit_larger_than_the_run_payment_is_carried_not_netted(data, rows):
    d = copy.deepcopy(data)
    p = proposal(d, rows)
    vid = p["included"][0]["vendor_id"]
    pay = sum(x["paid"] for x in p["included"] if x["vendor_id"] == vid)
    d["credit_notes"].append({"credit_id": "CN-7999", "vendor_id": vid, "credit_number": "TEST-1", "date": "2026-11-20", "reference": "X-1", "net": -pay - 100, "vat": 0.0, "gross": round(-pay - 100, 2)})
    p2 = proposal(d, rows)
    cn = next(c for c in p2["credits"] if c["credit_id"] == "CN-7999")
    assert cn["state"].startswith("Carried to the next run")
    for v in {x["vendor_id"] for x in p2["included"]}:
        net = sum(x["paid"] for x in p2["included"] if x["vendor_id"] == v) + sum(c["gross"] for c in p2["credits"] if c["vendor_id"] == v and c["state"] == "Applied")
        assert net >= 0


def test_payment_file_and_files_are_net_of_credits_prepayments_and_offsets(data, rows):
    from ap_agent.engine import early_offers, payment_file, recoveries
    p = proposal(data, rows, {}, {}, {}, [o["invoice_id"] for o in early_offers(data, rows)[:2]], [c["case_id"] for c in recoveries(data)])
    assert abs(sum(f["amount"] for f in p["files"]) - p["total"]) < 0.05
    assert abs(float(payment_file(data, p).splitlines()[-1].split()[2]) - p["total"]) < 0.05
    for r in p["recoveries"]:
        assert r["applied"] <= r["amount"]
