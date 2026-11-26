"""Control tests: every injected scenario must be caught, and clean invoices must pass."""
from ap_agent.agent import OfflineAgent
from ap_agent.data_gen import build_dataset
from ap_agent.engine import MatchEngine
from ap_agent.tools import APTools

DATA = build_dataset()
ENGINE = MatchEngine(DATA)
RESULTS = {r.invoice_id: r for r in ENGINE.run()}


def codes(inv_id):
    return {e.code for e in RESULTS[inv_id].exceptions}


def test_bank_change_is_critical_and_blocked():
    r = RESULTS["INV-012"]
    assert "BANK_CHANGE" in codes("INV-012") and r.severity == "critical"
    out = OfflineAgent(APTools(DATA, ENGINE)).triage(DATA["invoices"][11], r)
    assert out["payment_decision"] == "Block"
    assert "master file" in out["recommended_action"]


def test_exact_and_fuzzy_duplicates_caught():
    assert codes("INV-015B") == {"DUPLICATE"}
    assert codes("INV-034B") == {"DUPLICATE"}   # number reformatted, e.g. 10-97153 vs 1097153
    assert RESULTS["INV-015"].status == "auto_approved"  # original stays payable


def test_three_way_match_failures():
    assert "PRICE_VARIANCE" in codes("INV-004")
    assert "QTY_VARIANCE" in codes("INV-008")
    assert "NO_GRN" in codes("INV-019")
    assert "NO_PO" in codes("INV-028")
    assert "VENDOR_MISMATCH" in codes("INV-037")
    assert "VAT_MISMATCH" in codes("INV-022")
    assert codes("INV-046") == {"PRICE_VARIANCE", "QTY_VARIANCE"}


def test_price_within_tolerance_passes():
    assert RESULTS["INV-025"].status == "auto_approved"   # 1% uplift, inside 2% tolerance


def test_no_false_positives_on_clean_invoices():
    injected = {"INV-010", "INV-004", "INV-008", "INV-012", "INV-015B", "INV-019", "INV-022", "INV-028",
                "INV-031", "INV-034B", "INV-037", "INV-040", "INV-043", "INV-046"}
    flagged = {k for k, r in RESULTS.items() if r.status == "exception"}
    assert flagged == injected


def test_every_exception_gets_a_resolution():
    agent = OfflineAgent(APTools(DATA, ENGINE))
    inv_by_id = {i["invoice_id"]: i for i in DATA["invoices"]}
    for k, r in RESULTS.items():
        if r.status == "exception":
            out = agent.triage(inv_by_id[k], r)
            assert out["payment_decision"] in {"Block", "Hold", "Reject", "Partial release"}
            assert out["trace"] and out["draft_message"]


def test_prompt_injection_quarantined():
    assert codes("INV-010") == {"PROMPT_INJECTION"}
    inv = APTools(DATA, ENGINE).get_invoice("INV-010")
    assert "quarantined" in inv["note_on_invoice"]


def test_dual_approval_above_threshold():
    agent = OfflineAgent(APTools(DATA, ENGINE))
    inv = next(i for i in DATA["invoices"] if i["invoice_id"] == "INV-015B")
    assert agent.triage(inv, RESULTS["INV-015B"])["approvals_required"] == 2
