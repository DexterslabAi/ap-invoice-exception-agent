"""3.9 additions: lifecycle, PO consumption and final invoices, supplier onboarding, holiday cover, debit balances, realised FX,
capex postings and the agent accuracy report."""
import copy

from ap_agent.engine import Engine, agent_accuracy, debit_balances, fx_realised, lifecycle, po_consumption, posting, proposal


def _inv(data, number):
    return next(i for i in data["invoices"] if i["invoice_number"] == number)


def test_an_invoice_against_a_po_closed_by_a_final_invoice_is_blocked(data, rows, triage):
    r = next(x for x in rows if x["record"].get("invoice_number") == "TFM-2026-1187")
    assert [f["code"] for f in r["findings"]] == ["PO_CLOSED"] and triage(r)["recommendation"] == "Hold for PO amendment"
    po = next(p for p in po_consumption(data) if p["po_number"] == r["record"]["po_number"])
    assert po["status"] == "Closed" and po["open"] == 0 and po["released"] == 950.0 and po["after_close"] == [r["item_id"]]
    assert Engine(data).evaluate_invoice(_inv(data, "TFM-2026-1041"))["checks"]["PO_OPEN_CHECK"] == "pass"


def test_a_dormant_supplier_is_blocked_until_re_verified(data, rows, triage):
    r = next(x for x in rows if x["record"].get("invoice_number") == "KSL-5520")
    assert [f["code"] for f in r["findings"]] == ["DORMANT_SUPPLIER"] and triage(r)["recommendation"] == "Hold for supplier re-verification"
    assert Engine(data, {"DORMANT_MONTHS": 24}).evaluate_invoice(r["record"])["findings"] == []


def test_new_suppliers_need_a_valid_vies_number_and_bank_details_need_a_bank_letter(by_id):
    assert [f["code"] for f in by_id["VC-310"]["findings"]] == ["VIES_INVALID"]
    assert by_id["VC-307"]["checks"]["VIES_CHECK"] == "pass" and by_id["VC-305"]["checks"]["BANK_LETTER_CHECK"] == "pass"
    assert "NO_BANK_LETTER" in [f["code"] for f in by_id["VC-306"]["findings"]]


def test_holiday_cover_counts_only_inside_the_delegation(data):
    ok, late = _inv(data, "WQ-2026-0348"), _inv(data, "WQ-2026-0352")
    assert Engine(data).evaluate_invoice(ok)["checks"]["DOA_CHECK"] == "pass"
    f = Engine(data).evaluate_invoice(late)["findings"]
    assert f[0]["code"] == "DOA_LIMIT" and "not covered by a delegation" in f[0]["message"]
    d = copy.deepcopy(data)
    next(x for x in d["delegations"] if x["delegation_id"] == "DEL-0011")["status"] = "Revoked"
    assert Engine(d).evaluate_invoice(_inv(d, "WQ-2026-0348"))["checks"]["DOA_CHECK"] == "fail"


def test_debit_balance_has_a_refund_request(data):
    (b,) = debit_balances(data)
    assert (b["vendor_id"], b["balance"]) == ("V-1018", -775.26) and "refund the remaining €775.26" in b["draft"]


def test_realised_fx_journal_balances(data):
    fx = fx_realised(data)
    assert len(fx["items"]) == 4 and fx["gain"] > 0 and fx["loss"] > 0
    assert round(sum(x["debit"] - x["credit"] for x in fx["journal"]), 2) == 0
    assert {c["currency"] for c in fx["by_currency"]} == {"GBP", "USD"}


def test_capex_lines_post_to_assets_under_construction(data):
    j = posting(data, _inv(data, "SSF-26-1209"))
    assert j["lines"][0]["account"].startswith("160500") and "AUC-26004" in j["lines"][0]["text"] and j["balanced"]


def test_agent_accuracy_compares_recommendation_with_decision(data):
    a = agent_accuracy(data)
    assert a["total"] == 156 and a["overridden"] == 11 and a["rate"] == round(145 / 156, 4)
    assert sum(b["total"] for b in a["by_code"]) == 156 and all(o["reason"] for o in a["overrides"])


def test_lifecycle_stages(data, rows):
    lc = lifecycle(rows, proposal(data, rows), {"INV-4226": "Hold for PO amendment"})
    by = {x["record"].get("invoice_number"): x["item_id"] for x in rows if x["kind"] == "invoice"}
    assert lc[by["SSF-26-1209"]] == "In run" and lc[by["KSL-5520"]] == "Blocked" and lc[by["WQ-2026-0352"]] == "Parked"
    assert lc[by["TFM-2026-1041"]] == "Paid" and {"Received", "Parked", "Posted", "Blocked", "In run", "Paid"} <= set(lc.values())
