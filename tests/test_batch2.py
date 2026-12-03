"""Controls added in 3.2: non-PO approval under the delegation of authority, foreign currency invoices, IBAN and BIC validation."""
from ap_agent.engine import Engine, bic_valid, iban_valid, position, proposal


def _row(rows, item_id):
    return next(r for r in rows if r["item_id"] == item_id)


def test_iban_and_bic_validation():
    assert iban_valid("GB82 WEST 1234 5698 7654 32")          # published ISO 13616 example
    assert iban_valid("DE89370400440532013000")
    assert not iban_valid("GB82WEST12345698765433")           # one digit changed
    assert not iban_valid("IE29AIBK9311521234567")            # too short for IE
    assert bic_valid("HBRNIE2D", "IE") and not bic_valid("HBRNIE2D", "GB") and not bic_valid("HBRN1E2D", "IE")


def test_every_supplier_iban_is_valid_and_matches_the_masked_account(data):
    for v in data["vendors"]:
        if v["iban"]:
            assert iban_valid(v["iban"]) and v["iban"].endswith(v["bank_ref"][-4:]) and bic_valid(v["bic"], v["country"]), v["vendor_id"]


def test_mistyped_iban_on_a_bank_change_is_returned(rows, triage):
    r = _row(rows, "VC-308")
    assert r["checks"]["IBAN_CHECK"] == "fail" and r["checks"]["CALLBACK_CHECK"] == "pass"
    assert triage(r)["recommendation"] == "Return for correction"
    assert _row(rows, "VC-305")["checks"]["IBAN_CHECK"] == "pass"


def test_non_po_spend_follows_the_delegation_of_authority(data, rows, triage):
    ok, over = (next(r for r in rows if r["kind"] == "invoice" and r["record"].get("non_po_category") == c) for c in ("Utilities", "Legal fees"))
    assert not ok["findings"] and ok["checks"]["DOA_CHECK"] == "pass" and ok["checks"]["PO_FOUND"] == "skipped"
    assert [f["code"] for f in over["findings"]] == ["DOA_LIMIT"]
    a = triage(over)
    assert a["route_to"] == "Department head" and a["recommendation"] == "Route for higher approval" and a["approvals_required"] == 2


def test_higher_approval_clears_the_limit(data):
    import copy
    d = copy.deepcopy(data)
    inv = next(i for i in d["invoices"] if i.get("non_po_category") == "Legal fees")
    inv["nonpo_approvals"].append({"by": "Declan Ryan", "role": "Department head", "on": "2026-11-24"})
    assert not Engine(d).evaluate_invoice(inv)["findings"]
    inv["nonpo_approvals"] = [{"by": inv["processed_by"], "role": "Department head", "on": "2026-11-24"}]
    assert Engine(d).evaluate_invoice(inv)["findings"][0]["code"] == "DOA_LIMIT"   # the processor cannot approve


def test_foreign_currency_invoice_is_paid_in_euro_equivalent(data, rows):
    gbp = next(r for r in rows if r["kind"] == "invoice" and r["record"]["currency"] == "GBP")
    assert not gbp["findings"] and gbp["record"]["gross_eur"] == round(gbp["record"]["gross"] * data["fx_rates"]["rates"]["GBP"], 2)
    line = next(x for x in proposal(data, rows)["included"] if x["invoice_id"] == gbp["item_id"])
    assert line["currency"] == "GBP" and line["doc_gross"] == gbp["record"]["gross"] and line["gross"] == gbp["record"]["gross_eur"]
    P = position(data, rows)
    assert abs(sum(b["gross"] for b in P["ageing"]) - P["open_gross"]) < 0.05


def test_currency_mismatch_is_blocked(rows, triage):
    r = next(r for r in rows if r["findings"] and r["findings"][0]["code"] == "CURRENCY_MISMATCH")
    assert r["record"]["currency"] == "EUR" and "GBP" in r["findings"][0]["message"]
    assert triage(r)["recommendation"] == "Return to supplier"
