"""The browser engine (docs/engine.js) must reach the same conclusions as the Python engine, word for word."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ap_agent.engine import agent_accuracy, debit_balances, early_offers, fx_realised, grir, ic_position, lifecycle, payment_file, payment_practices, po_consumption, position, posting, proposal, recoveries, remittance, team_kpis

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["summary", "root_cause", "recommendation", "route_to", "recommended_action", "confidence", "draft",
          "approvals_required", "low_confidence", "human_review_required", "related", "trace"]


def _norm(x):
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_norm(v) for v in x]
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, float):
        return round(x, 4)
    return x


@pytest.fixture(scope="module")
def js(data):
    if shutil.which("node") is None:
        pytest.skip("Node.js not installed")
    out = subprocess.run(["node", str(ROOT / "tests" / "ui" / "engine_dump.js")], input=json.dumps(data), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_controls_match(js, rows):
    j = {r["item_id"]: r for r in js["rows"]}
    assert len(j) == len(rows)
    for r in rows:
        x = j[r["item_id"]]
        assert x["checks"] == r["checks"] and x["severity"] == r["severity"], r["item_id"]
        assert abs(x["impact"] - r["impact"]) < 0.01, r["item_id"]
        assert [(f["code"], f["severity"], f["message"]) for f in x["findings"]] == [(f["code"], f["severity"], f["message"]) for f in r["findings"]], r["item_id"]


def test_agent_output_matches(js, rows, triage):
    j = {r["item_id"]: r for r in js["rows"]}
    for r in rows:
        if r["findings"]:
            a = triage(r)
            for k in FIELDS:
                assert _norm(json.loads(json.dumps(a.get(k)))) == _norm(j[r["item_id"]]["agent"].get(k)), (r["item_id"], k)


def test_payment_proposal_and_position_match(js, data, rows):
    assert _norm(js["proposal"]) == _norm(json.loads(json.dumps(proposal(data, rows))))
    assert _norm(js["position"]) == _norm(json.loads(json.dumps(position(data, rows))))


def test_edited_proposal_matches(js, data, rows):
    holds = {"invoices": {"INV-4086": "Supplier query open"}, "vendors": {"V-1004": "Statement dispute"}}
    py = proposal(data, rows, {"INV-4171": "Reissue payment"}, holds, {"INV-4060": "Paid to the wrong account"})
    assert any(x["held"] for x in py["excluded"]) and any(x["reissue"] for x in py["included"])
    assert _norm(js["edited"]) == _norm(json.loads(json.dumps(py)))


def test_reports_match(js, data, rows):
    assert _norm(js["practices"]) == _norm(json.loads(json.dumps(payment_practices(data))))
    assert _norm(js["kpis"]) == _norm(json.loads(json.dumps(team_kpis(data, rows))))
    assert _norm(js["grir"]) == _norm(json.loads(json.dumps(grir(data))))


def test_remittance_advice_matches(js, data, rows):
    p = proposal(data, rows)
    run = {"run_id": p["run_id"], "run_date": p["run_date"], "items": p["included"]}
    vendors = list(dict.fromkeys(x["vendor_id"] for x in p["included"]))
    assert js["remittances"] == [remittance(data, run, v, p["credits"], p["prepayments"]) for v in vendors]


def test_batch4_matches(js, data, rows):
    o = early_offers(data, rows)
    p = proposal(data, rows, early=[x["invoice_id"] for x in o[:2]], offsets=["RC-001"])
    py = {"offers": o, "recoveries": recoveries(data), "ic": ic_position(data), "proposal": p, "file": payment_file(data, p), "tampered": payment_file(data, p, True)}
    assert _norm(js["batch4"]) == _norm(json.loads(json.dumps(py)))
    assert js["batch4"]["file"] != js["batch4"]["tampered"]


def test_posting_preview_matches(js, data):
    assert js["postings"] == [posting(data, i) for i in data["invoices"]]
    assert all(p["balanced"] for p in js["postings"])


def test_lifecycle_po_debits_fx_and_accuracy_match(js, data, rows):
    assert js["lifecycle"] == lifecycle(rows, proposal(data, rows), {"INV-4226": "Hold for PO amendment"})
    assert _norm(js["pos"]) == _norm(json.loads(json.dumps(po_consumption(data))))
    assert _norm(js["debits"]) == _norm(json.loads(json.dumps(debit_balances(data))))
    assert _norm(js["fx"]) == _norm(json.loads(json.dumps(fx_realised(data))))
    assert _norm(js["accuracy"]) == _norm(json.loads(json.dumps(agent_accuracy(data))))


def test_baseline_date_setting_matches(js, data):
    import copy

    from ap_agent.engine import BASELINES, Engine
    for mode in BASELINES:
        d = copy.deepcopy(data)
        Engine(d, {"BASELINE_DATE": mode})
        assert js["baselines"][mode] == {i["invoice_id"]: i["due_date"] for i in d["invoices"]}


def test_cutoff_vat_retention_chase_pareto_and_risk_match(js, data, rows):
    from ap_agent.engine import credit_chase, cutoff, exception_pareto, retentions, supplier_risk, vat_report
    py = {"cutoff": cutoff(data), "vat": vat_report(data, rows), "retentions": retentions(data, proposal(data, rows)), "chase": credit_chase(data),
          "pareto": exception_pareto(data, rows), "risk": supplier_risk(data, rows)}
    for k, v in py.items():
        assert _norm(js["audit311"][k]) == _norm(json.loads(json.dumps(v))), k
