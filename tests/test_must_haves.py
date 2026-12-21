"""3.8: Relevant Contracts Tax, posting preview, unplanned delivery costs and Verification of Payee."""
import copy

from ap_agent.engine import Engine, posting, proposal, remittance


def _inv(data, number):
    return next(i for i in data["invoices"] if i["invoice_number"] == number)


def test_rct_is_deducted_at_the_authorised_rate_and_shown_on_the_remittance(data, rows):
    stage2 = _inv(data, "SSF-26-1209")
    p = proposal(data, rows)
    x = next(x for x in p["included"] if x["invoice_id"] == stage2["invoice_id"])
    # 5% retention is held first; RCT is deducted from the amount paid: 20% of (18,600 - 930)
    assert (x["retention"], x["rct"], x["paid"]) == (930.0, 3534.0, 14136.0) and p["rct"] == 3534.0
    text = remittance(data, {"run_id": p["run_id"], "run_date": p["run_date"], "items": p["included"]}, "V-1005", p["credits"], p["prepayments"])
    assert "less retention €930.00" in text and "less Relevant Contracts Tax €3,534.00" in text


def test_vat_charged_on_construction_under_rct_is_returned(flagged, triage):
    r = flagged["RCT_VAT"][0]
    assert r["record"]["invoice_number"] == "SSF-26-1251" and triage(r)["recommendation"] == "Return to supplier"


def test_every_posting_balances_and_reverse_charge_is_self_accounted(data):
    assert all(posting(data, i)["balanced"] for i in data["invoices"])
    j = posting(data, _inv(data, "SSF-26-1209"))
    rc = [x for x in j["lines"] if x["account"].startswith("250300")]
    assert rc and rc[0]["credit"] == 2511.0   # 13.5% self-accounted on construction services
    ppv = posting(data, _inv(data, "04-61936") if any(i["invoice_number"] == "04-61936" for i in data["invoices"]) else data["invoices"][0])
    assert ppv["balanced"]


def test_small_charges_not_on_the_po_are_accepted_larger_ones_are_blocked(data):
    e = Engine(data)
    assert e.evaluate_invoice(_inv(data, "09-44871"))["checks"]["UDC_CHECK"] == "pass"
    f = e.evaluate_invoice(_inv(data, "03-62877"))["findings"]
    assert [x["code"] for x in f] == ["UNPLANNED_COST"] and f[0]["value"] == 185.0
    assert Engine(data, {"UDC_LIMIT": 200}).evaluate_invoice(_inv(data, "03-62877"))["findings"] == []


def test_verification_of_payee_close_match_holds_and_no_match_blocks(rows, data, triage):
    by = {r["item_id"]: r for r in rows}
    assert [f["code"] for f in by["VC-309"]["findings"]] == ["VOP_CLOSE"] and triage(by["VC-309"])["recommendation"] == "Hold for callback"
    assert "VOP_NO_MATCH" in [f["code"] for f in by["VC-306"]["findings"]]
    assert by["VC-305"]["checks"]["VOP_CHECK"] == "pass"
    d = copy.deepcopy(data)
    next(c for c in d["vendor_changes"] if c["change_id"] == "VC-305")["vop"] = None
    assert "VOP_NO_MATCH" in [f["code"] for f in Engine(d).evaluate_change(next(c for c in d["vendor_changes"] if c["change_id"] == "VC-305"))["findings"]]
