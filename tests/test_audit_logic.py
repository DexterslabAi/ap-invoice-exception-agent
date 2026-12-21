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
    inv = {"vendor_id": "V-1", "invoice_number": "A-1", "invoice_date": "2026-11-02", "received_date": "2026-11-06", "status": "Open", "payment_terms_days": 30, "due_date": "2026-12-02"}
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


def test_a_reminder_copy_keeps_the_original_due_date(data, rows):
    copy_ = next(i for i in data["invoices"] if i["invoice_number"] == "03-58114" and i["status"] == "Open")
    orig = next(i for i in data["invoices"] if i["invoice_number"] == "03-58114" and i["status"] == "Paid")
    assert copy_["due_date"] == orig["due_date"] and copy_["received_date"] > orig["due_date"]
    assert copy_["invoice_id"] in {x["invoice_id"] for x in proposal(data, rows)["excluded"]}


# ---------- 3.11 ----------
def _no(data, number):
    return next(i for i in data["invoices"] if i["invoice_number"] == number)


def test_cutoff_defers_december_invoices_and_accrues_missing_monthly_services(data):
    from ap_agent.engine import cutoff, posting
    c = cutoff(data)
    assert c["cutoff_date"] == "2026-11-27" and c["reverse_on"] == "2026-12-01"
    assert [x["invoice_number"] for x in c["deferred"]] == ["KIT-MPS-2612"]
    assert posting(data, _no(data, "KIT-MPS-2612"))["period_label"] == "December 2026"
    assert [(a["description"], a["amount"]) for a in c["accruals"]] == [("Contract cleaning, production areas, monthly fee", 3180.0)]
    assert abs(sum(j["debit"] for j in c["journal"]) - sum(j["credit"] for j in c["journal"])) < 0.01


def test_vat_report_ties_t2_to_input_and_reverse_charge_and_holds_vat_findings(data, rows):
    from ap_agent.engine import vat_report
    v = vat_report(data, rows)
    assert abs(v["t2"] - (v["input_vat"] + v["reverse_charge"]["total"])) < 0.01 and v["t1"] == v["reverse_charge"]["total"]
    assert {h["reason"] for h in v["held"]} == {"VAT calculation error", "Wrong VAT treatment", "VAT charged under RCT"}
    assert v["reverse_charge"]["rct"] > 0 and v["e2"] > 0 and v["es2"] > 0


def test_retention_is_held_before_rct_and_tracked_to_completion(data, rows):
    from ap_agent.engine import retentions
    r = retentions(data, proposal(data, rows))[0]
    assert (r["held"], r["this_run"], r["total_held"], r["full"]) == (930.0, 930.0, 1860.0, 3720.0)


def test_credit_requests_are_received_awaiting_or_due_for_a_chase(data):
    from ap_agent.engine import credit_chase
    out = {x["request_id"]: x for x in credit_chase(data)}
    assert out["CR-401"]["state"] == "Received" and out["CR-401"]["credit_id"] == "CN-7004"
    assert out["CR-402"]["state"] == "Chase due" and "not received it yet" in out["CR-402"]["draft"]
    assert out["CR-403"]["state"] == "Awaiting credit note"
    assert credit_chase(data, {"CREDIT_CHASE_DAYS": 30})[0]["state"] != "Chase due"


def test_pareto_counts_every_exception_and_reaches_100_percent(data, rows):
    from ap_agent.engine import exception_pareto
    p = exception_pareto(data, rows)
    assert sum(x["count"] for x in p["by_cause"]) == p["total"] and p["by_cause"][-1]["cumulative"] == 1.0
    assert p["by_cause"][0]["count"] >= p["by_cause"][1]["count"] and p["vital_share"] <= 0.8


def test_supplier_risk_ranks_fraud_targets_high_and_clean_suppliers_low(data, rows):
    from ap_agent.engine import supplier_risk
    r = {x["vendor_id"]: x for x in supplier_risk(data, rows)}
    assert r["V-1012"]["band"] == "High" and r["V-1016"]["band"] == "High"
    assert r["V-1022"]["band"] == "Medium" and r["V-1001"]["band"] == "Low"


def test_tolerance_groups_widen_commodity_and_tighten_capital_items(by_id, data):
    commodity, capex = _no(data, "04-74102"), _no(data, "SSF-26-1248")
    assert not by_id[commodity["invoice_id"]]["findings"]  # 2.6% above the PO, within the 3% commodity band
    f = by_id[capex["invoice_id"]]["findings"]
    assert [x["code"] for x in f] == ["PRICE_VARIANCE"] and f[0]["detail"]["group"] == "TG-02"
