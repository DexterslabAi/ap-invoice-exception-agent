"""Two-way match: services and non-stock items matched on the PO and invoice only, with their own tolerance and controls."""
import copy

from ap_agent.engine import Engine, grir, two_way


def _row(data, number):
    return next(r for r in Engine(data).run() if r["record"].get("invoice_number") == number)


def test_flag_is_per_po_line_and_never_applies_to_stock():
    assert two_way({"match": "2-way", "item_category": "Service"})
    assert two_way({"match": "2-way", "item_category": "Non-stock material"})
    assert not two_way({"match": "2-way", "item_category": "Stock material"})
    assert not two_way({"match": "3-way", "item_category": "Service"})


def test_clean_two_way_invoices_need_no_receipt(by_id, data):
    for num in ("10-58240", "HLC-2026-4471"):
        r = next(x for x in by_id.values() if x["record"].get("invoice_number") == num)
        assert not r["findings"]
        assert r["checks"]["RECEIPT_FOUND"] == "skipped" and r["checks"]["PO_QTY_CHECK"] == "pass" and r["checks"]["CONFIRM_CHECK"] == "pass"
        assert not any(g["po_number"] == r["record"]["po_number"] for g in data["goods_receipts"])


def test_two_way_tolerance_is_tighter_than_three_way(flagged):
    r = flagged["TWO_WAY_PRICE"][0]
    ln = r["findings"][0]["detail"]["lines"][0]
    assert 1.0 < ln["pct"] <= 2.0          # inside the 2% three-way tolerance, outside the 1% two-way tolerance
    assert "PRICE_VARIANCE" not in {f["code"] for f in r["findings"]}


def test_po_quantity_counts_earlier_invoices(flagged):
    f = flagged["PO_QTY_EXCEEDED"][0]["findings"][0]
    q = f["detail"]["lines"][0]
    assert (q["ordered"], q["invoiced_before"], q["remaining"], q["excess"]) == (50, 40, 10, 10)
    assert f["detail"]["earlier"]


def test_confirmation_needed_above_limit_and_not_by_the_processor(data, flagged):
    assert flagged["NO_CONFIRMATION"][0]["record"]["gross"] > 5000
    d = copy.deepcopy(data)
    inv = next(i for i in d["invoices"] if i["invoice_number"] == "KIT-55821")
    inv["delivery_confirmation"] = {"by": inv["processed_by"], "role": "AP processor", "on": "2026-11-20"}
    r = _row(d, "KIT-55821")
    assert r["checks"]["CONFIRM_CHECK"] == "fail" and "also processed the invoice" in r["findings"][0]["message"]
    inv["delivery_confirmation"] = {"by": "Declan Ryan", "role": "Department head", "on": "2026-11-20"}
    assert not _row(d, "KIT-55821")["findings"]


def test_limit_and_tolerance_follow_settings(data):
    r = next(x for x in Engine(data, {"CONFIRM_LIMIT": 20000.0}).run() if x["record"].get("invoice_number") == "KIT-55821")
    assert not r["findings"]
    r = next(x for x in Engine(data, {"TWO_WAY_TOL_PCT": 0.02}).run() if x["record"].get("invoice_number") == "TFM-2026-1124")
    assert not r["findings"]


def test_stock_item_set_to_two_way_still_needs_a_receipt(flagged):
    r = flagged["MATCH_SETUP"][0]
    assert r["severity"] == "high" and {f["code"] for f in r["findings"]} == {"MATCH_SETUP", "NO_RECEIPT"}


def test_two_way_orders_are_not_reported_as_invoiced_without_receipt(data):
    ir = {x["invoice_id"] for x in grir(data)["ir_not_gr"]}
    two = {i["invoice_id"] for i in data["invoices"] if i["invoice_number"] in ("KIT-55821", "10-58240", "HLC-2026-4471")}
    assert not ir & two
    assert any(i["invoice_number"] == "08-39114" for i in data["invoices"] if i["invoice_id"] in ir)


def test_two_way_blocks_keep_invoices_out_of_the_run(data, rows, flagged):
    from ap_agent.engine import proposal
    p = proposal(data, rows)
    blocked = {flagged[c][0]["item_id"] for c in ("TWO_WAY_PRICE", "PO_QTY_EXCEEDED", "NO_CONFIRMATION", "MATCH_SETUP")}
    assert not blocked & {x["invoice_id"] for x in p["included"]}


def test_agent_explains_two_way_exceptions(flagged, triage):
    for code, rec in (("TWO_WAY_PRICE", "Request credit note"), ("PO_QTY_EXCEEDED", "Hold for PO amendment"),
                      ("NO_CONFIRMATION", "Await requester confirmation"), ("MATCH_SETUP", "Hold for PO amendment")):
        a = triage(flagged[code][0])
        assert a["recommendation"] == rec and a["summary"] and a["draft"]
