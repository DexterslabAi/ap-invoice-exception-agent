"""Payment controls added in 3.1: proposal editing, returned payments, urgent payment requests and sanctions screening."""
from ap_agent.engine import Engine, proposal, similarity


def _row(rows, item_id):
    return next(r for r in rows if r["item_id"] == item_id)


def test_hold_and_supplier_block_move_invoices_out_of_the_run(data, rows):
    base = proposal(data, rows)
    first, other = base["included"][0], next(x for x in base["included"] if x["vendor_id"] != base["included"][0]["vendor_id"])
    p = proposal(data, rows, holds={"invoices": {first["invoice_id"]: "Supplier query open"}, "vendors": {other["vendor_id"]: "Statement dispute"}})
    ids = {x["invoice_id"] for x in p["included"]}
    assert first["invoice_id"] not in ids and other["vendor_id"] not in {x["vendor_id"] for x in p["included"]}
    held = {x["invoice_id"]: x for x in p["excluded"] if x["held"]}
    assert held[first["invoice_id"]]["reason"] == "Held from this run: Supplier query open"
    assert any(x["reason"] == "Supplier payment block: Statement dispute" and x["held"] == "vendor" for x in held.values())
    assert p["total"] < base["total"]


def test_hold_never_releases_a_blocked_invoice(data, rows):
    blocked = proposal(data, rows)["excluded"][0]
    p = proposal(data, rows, holds={"invoices": {blocked["invoice_id"]: "test"}})
    x = next(x for x in p["excluded"] if x["invoice_id"] == blocked["invoice_id"])
    assert x["reason"] == blocked["reason"] and x["held"] == ""


def test_returned_payment_blocks_until_reissued(data, rows, triage):
    r = _row(rows, "INV-4171")
    assert r["findings"][0]["code"] == "PAYMENT_RETURNED" and r["record"]["payment_return"]["reason_code"] == "AC04"
    a = triage(r)
    assert a["recommendation"] == "Hold for new bank details" and a["related"] == ["VC-305"]
    assert "INV-4171" in {x["invoice_id"] for x in proposal(data, rows)["excluded"]}
    line = next(x for x in proposal(data, rows, {"INV-4171": "Reissue payment"})["included"] if x["invoice_id"] == "INV-4171")
    assert line["reissue"] is True
    run = next(x for x in data["payment_runs"] if x["run_id"] == "PR-261119")
    assert run["bank_status"].startswith("Settled, 1 payment returned")


def test_sanctions_screening_flags_only_the_close_match(data, rows, engine):
    assert similarity("Baltikor Freight UAB", "Balticor Freight LLC") >= 0.8
    assert similarity("Kestrel IT Solutions", "Kestrovia Ironworks Trading") < 0.5
    hits = {v["vendor_id"] for v in data["vendors"] if engine.screen(v)["score"] >= 0.8}
    assert hits == {"V-1016"}
    inv = next(r for r in rows if r["kind"] == "invoice" and r["record"]["vendor_id"] == "V-1016")
    assert inv["severity"] == "critical" and inv["checks"]["SANCTIONS_CHECK"] == "fail"
    assert _row(rows, "VC-307")["findings"][0]["code"] == "SANCTIONS_MATCH"


def test_screening_threshold_is_a_setting(data):
    rows = Engine(data, {"SCREEN_THRESHOLD": 0.9}).run()
    assert not any(f["code"].startswith("SANCTIONS") for r in rows for f in r["findings"])


def test_genuine_urgent_request_passes_and_needs_two_approvers(rows, triage):
    r = _row(rows, "PRQ-501")
    assert [f["code"] for f in r["findings"]] == ["URGENT_READY"] and all(v == "pass" for v in r["checks"].values())
    a = triage(r)
    assert a["recommendation"] == "Approve urgent payment" and a["approvals_required"] == 2


def test_impersonation_request_is_rejected(rows, triage):
    r = _row(rows, "PRQ-502")
    assert {f["code"] for f in r["findings"]} == {"SPOOFED_SENDER", "REQUEST_BANK", "VOP_NO_MATCH", "NO_INVOICE"}
    assert "lookalike" in r["findings"][0]["message"]
    a = triage(r)
    assert a["recommendation"] == "Reject request" and a["confidence"] >= 0.95
    assert "business email compromise" in a["root_cause"]


def test_urgent_request_for_an_invoice_in_the_run_is_caught(data):
    d = {**data, "payment_requests": [dict(data["payment_requests"][0])]}
    due = next(i for i in data["invoices"] if i["status"] == "Open" and i["vendor_id"] == "V-1003" and i["due_date"] < data["schedule"]["next_run"]
               and not Engine(data).evaluate_invoice(i)["findings"])
    d["payment_requests"][0].update(invoice_id=due["invoice_id"], gross=due["gross"])
    r = next(x for x in Engine(d).run() if x["kind"] == "payment_request")
    assert r["findings"][0]["code"] == "ALREADY_SCHEDULED"


def test_released_request_is_history(data):
    d = {**data, "payment_requests": [dict(data["payment_requests"][0], status="Released")]}
    r = next(x for x in Engine(d).run() if x["kind"] == "payment_request")
    assert r.get("history") and not r["findings"]
