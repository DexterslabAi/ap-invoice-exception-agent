"""Batch 4 controls: capture confidence, intercompany netting, early payment offers, duplicate recovery and payment file integrity."""
from ap_agent.engine import early_offers, ic_position, payment_file, proposal, recoveries


def test_low_capture_confidence_blocks_until_checked(flagged, data):
    r = flagged["LOW_CAPTURE"][0]
    assert r["record"]["channel"] == "Paper scan" and min(r["record"]["capture"].values()) < 0.85
    assert all(i["capture"] is None for i in data["invoices"] if i["channel"] == "PEPPOL e-invoice")


def test_intercompany_is_netted_not_paid(data, rows, flagged):
    assert flagged["IC_MISMATCH"][0]["record"]["invoice_number"] == "HFBV-26-0447"
    p = proposal(data, rows)
    ic_ids = {i["invoice_id"] for i in data["invoices"] if i["vendor_id"] == "V-1020"}
    assert not ic_ids & {x["invoice_id"] for x in p["included"] + p["excluded"]}
    nl = next(x for x in ic_position(data) if x["entity"] == "NL01")
    assert nl["payable_disputed"] == 9450.0 and nl["net"] == round(12300.0 - 18200.0, 2)


def test_early_offers_only_on_clean_invoices_and_reduce_the_payment(data, rows, by_id):
    offers = early_offers(data, rows)
    assert offers and all(not by_id[o["invoice_id"]]["findings"] and o["days_early"] >= 10 for o in offers)
    base = proposal(data, rows)
    p = proposal(data, rows, early=[offers[0]["invoice_id"]])
    line = next(x for x in p["included"] if x["invoice_id"] == offers[0]["invoice_id"])
    assert line["early"] and line["discount"] == offers[0]["discount"]
    assert abs(p["total"] - (base["total"] + offers[0]["paid"])) < 0.01


def test_duplicate_paid_twice_is_found_and_offset(data, rows):
    cases = recoveries(data)
    assert [(c["original_number"], c["duplicate_number"]) for c in cases] == [("04-72070", "0472070")]
    base = proposal(data, rows)
    p = proposal(data, rows, offsets=["RC-001"])
    assert p["recovery_total"] == 2584.0 and abs(base["total"] - p["total"] - 2584.0) < 0.01


def test_payment_file_changes_when_a_bank_account_is_altered(data, rows):
    p = proposal(data, rows)
    f = payment_file(data, p)
    ctl = f.splitlines()[-1].split()
    assert ctl[0] == "CONTROL" and abs(float(ctl[2]) - p["total"]) < 0.05  # the file pays the approved total, net of credits
    assert payment_file(data, p) == f and payment_file(data, p, tamper=True) != f
