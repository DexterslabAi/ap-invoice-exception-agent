"""Agent tests: read-only tools, guardrails and the output contract."""
import pytest

from ap_agent.agent import with_guardrails
from ap_agent.engine import RECOMMENDATIONS, RELEASE
from ap_agent.tools import TOOL_NAMES, APTools

KEYS = {"mode", "summary", "root_cause", "recommendation", "route_to", "recommended_action", "confidence", "draft", "trace",
        "approvals_required", "low_confidence", "human_review_required"}


def test_every_exception_gets_a_complete_recommendation(rows, triage):
    for r in rows:
        if r["findings"]:
            out = triage(r)
            assert KEYS <= set(out), r["item_id"]
            assert out["recommendation"] in RECOMMENDATIONS[r["kind"]], r["item_id"]
            assert out["human_review_required"] is True
            assert 0 < out["confidence"] <= 1
            assert not {"\u2013", "\u2014"} & set(out["draft"] + out["summary"] + out["recommended_action"]), "no long dashes"


def test_agent_never_releases_bank_duplicate_or_injection(flagged, triage):
    for code in ("BANK_MISMATCH", "DUPLICATE", "PROMPT_INJECTION"):
        for r in flagged[code]:
            assert triage(r)["recommendation"] not in RELEASE, r["item_id"]


def test_duplicates_are_routed_for_review_not_auto_rejected(flagged, triage):
    for r in flagged["DUPLICATE"]:
        out = triage(r)
        assert out["route_to"] == "AP team" and out["human_review_required"]


def test_guardrail_overrides_an_unsafe_release(flagged):
    r = flagged["BANK_MISMATCH"][0]
    out = with_guardrails(r, {"recommendation": "Release for payment", "confidence": 0.99})
    assert out["recommendation"] not in RELEASE and "guardrail_note" in out


def test_large_invoices_need_two_approvers(rows, triage):
    for r in rows:
        if r["findings"] and r["kind"] == "invoice":
            assert triage(r)["approvals_required"] == (2 if r["record"]["gross"] > 10000 else 1)


def test_bank_mismatch_uses_the_master_callback_number(flagged, triage, data):
    r = flagged["BANK_MISMATCH"][0]
    v = next(v for v in data["vendors"] if v["vendor_id"] == r["record"]["vendor_id"])
    assert v["contact_phone_on_file"] in triage(r)["recommended_action"] + triage(r)["draft"]


def test_injection_text_never_reaches_the_model(flagged, data, engine):
    r = flagged["PROMPT_INJECTION"][0]
    inv = APTools(data, engine).get_invoice(r["item_id"])
    assert inv["note_on_invoice"].startswith("[withheld")


def test_tools_are_read_only(data, engine):
    tools = APTools(data, engine)
    assert all(n.startswith(("get_", "search_")) for n in TOOL_NAMES)
    with pytest.raises(ValueError):
        tools.call("release_payment", {"invoice_id": "INV-4001"})


def test_trace_shows_tool_calls(rows, triage):
    r = next(r for r in rows if r["findings"])
    assert any(s["type"] == "tool" for s in triage(r)["trace"])
