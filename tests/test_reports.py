"""Batch 3 controls: payment method, void and reissue, down payments, remittance, late payment, KPIs and GR/IR."""
from ap_agent.engine import grir, pay_method, payment_practices, proposal, remittance, team_kpis


def test_payment_method_follows_currency_and_urgency(data):
    eur = next(v for v in data["vendors"] if v.get("currency", "EUR") == "EUR")
    assert pay_method(data, eur, "EUR", 1000)["method"].startswith("SEPA")
    assert "Instant" in pay_method(data, eur, "EUR", 1000, urgent=True)["method"]
    assert "SEPA" not in pay_method(data, eur, "USD", 1000)["method"]


def test_every_included_payment_has_a_method_and_value_date(data, rows):
    p = proposal(data, rows)
    assert all(x["method"] and x["house_bank"] and x["value_date"] >= p["run_date"] for x in p["included"])
    assert sum(f["count"] for f in p["files"]) == len(p["included"])


def test_voided_payment_is_reissued_in_the_run(data, rows):
    p = proposal(data, rows, voids={"INV-4060": "Paid to the wrong account"})
    line = next(x for x in p["included"] if x["invoice_id"] == "INV-4060")
    assert line["reissue"] and line["void"]


def test_down_payment_is_cleared_against_the_final_invoice(data, rows):
    p = proposal(data, rows)
    st = {x["prepay_id"]: x["state"] for x in p["prepayments"]}
    assert st["DP-0410"] == "Cleared against the final invoice"
    assert st["DP-0417"].startswith("Open")
    assert p["prepayment_total"] > 0


def test_remittance_lists_the_invoices_paid(data):
    run = data["payment_runs"][-1]
    vid = run["items"][0]["vendor_id"]
    text = remittance(data, run, vid)
    assert run["run_id"] in text and run["items"][0]["invoice_id"] in text or run["items"][0].get("invoice_number", "") in text


def test_late_payments_carry_interest_and_compensation(data):
    m = payment_practices(data)
    assert len(m["late"]) == 5
    assert all(x["interest"] > 0 and x["compensation"] >= 40 for x in m["late"])
    assert 0 < m["within_30"] <= 1


def test_team_kpis_age_every_open_exception(data, rows):
    k = team_kpis(data, rows)
    assert sum(a["count"] for a in k["ageing"]) == k["exceptions"]
    assert 0 < k["touchless"] < 1 and k["escalated"] <= k["exceptions"]


def test_grni_accrual_journal_balances(data):
    g = grir(data)
    assert g["grni"] and abs(g["total"] - sum(x["value"] for x in g["grni"])) < 0.01
    assert abs(sum(j["debit"] or 0 for j in g["journal"]) - sum(j["credit"] or 0 for j in g["journal"])) < 0.01
