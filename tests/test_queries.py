"""Supplier query desk (3.3): classification, ledger lookup, supplier-safe replies and sender controls."""
from ap_agent.agent import OfflineAgent
from ap_agent.engine import SUPPLIER_SAFE, classify_query
from ap_agent.tools import APTools

LEAKS = ("fraud", "duplicate", "sanction", "watch list", "cooling", "screening", "mismatch")


def _q(rows):
    return {r["item_id"]: r for r in rows if r["kind"] == "supplier_query"}


def test_queries_are_classified():
    assert classify_query({"subject": "Updated bank details", "body": ""}) == "Bank details change"
    assert classify_query({"subject": "Statement", "body": "", "statement": [{"invoice_number": "1", "amount": 1}]}) == "Statement reconciliation"
    assert classify_query({"subject": "Remittance advice please", "body": ""}) == "Remittance advice"
    assert classify_query({"subject": "Invoice not received", "body": "the money has not arrived"}) == "Payment not received"
    assert classify_query({"subject": "When will you pay?", "body": "Invoice 01-123"}) == "Payment status"


def test_every_query_is_in_the_work_queue_with_a_reply_target(rows):
    q = _q(rows)
    assert len(q) == 10
    assert all(r["findings"] and r["findings"][0]["detail"].get("reply_by") for r in q.values())
    assert all("-13" not in r["findings"][0]["detail"]["reply_by"] for r in q.values())


def test_replies_never_disclose_internal_review_reasons(rows, engine, data):
    agent = OfflineAgent(APTools(data, engine))
    for r in _q(rows).values():
        out = agent.triage(r)
        if out["recommendation"] == "Send reply":
            assert out["draft"].startswith(f"To: {r['record']['from_email']}")
            assert not any(w in out["draft"].lower() for w in LEAKS), r["item_id"]
    assert not any(w in t.lower() for t in SUPPLIER_SAFE.values() for w in LEAKS)


def test_bank_change_and_unknown_senders_get_no_reply(rows, engine, data):
    q = _q(rows)
    agent = OfflineAgent(APTools(data, engine))
    assert agent.triage(q["SQ-604"])["recommendation"] == "Refer to fraud team, do not reply"
    assert agent.triage(q["SQ-609"])["recommendation"] == "Verify sender by callback"
    assert {f["code"] for f in q["SQ-604"]["findings"]} == {"QUERY_BANK_CHANGE", "QUERY_SENDER"}


def test_statement_gap_and_withheld_instruction_text(rows, engine, data):
    q = _q(rows)
    lines = q["SQ-603"]["findings"][0]["detail"]["lines"]
    assert [x["state"] for x in lines].count("Not received") == 1
    tool = APTools(data, engine).get_supplier_query("SQ-607")
    assert tool["body"].startswith("[withheld")
    assert q["SQ-607"]["findings"][0]["code"] == "QUERY_INJECTION"
