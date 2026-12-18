"""3.7: cumulative three-way match, recurring fees, matched credit notes, goods returns and debit notes."""
import copy

from ap_agent.engine import Engine, credit_match, merge_receipts, proposal


def _by_number(data, number):
    return next(i for i in data["invoices"] if i["invoice_number"] == number)


def _codes(data, inv):
    return [f["code"] for f in Engine(data).evaluate_invoice(inv)["findings"]]


def test_several_receipts_are_summed_per_po(data):
    inv = _by_number(data, "09-44871")
    rec = merge_receipts(data)[inv["po_number"]]
    assert len(rec["receipts"]) == 2 and " and " in rec["grn_number"] and rec["lines"][0]["qty_received"] == 60
    assert _codes(data, inv) == []


def test_quantity_already_invoiced_is_deducted(data):
    inv = _by_number(data, "01-79342")
    f = Engine(data).evaluate_invoice(inv)["findings"]
    q = f[0]["detail"]["lines"][0]
    assert [x["code"] for x in f] == ["QTY_VARIANCE"]
    assert (q["received"], q["invoiced_before"], q["remaining"], q["excess"]) == (3400, 2400, 1000, 600)
    assert "2400 are already invoiced, so 1000 remain" in f[0]["message"]


def test_an_exact_duplicate_also_fails_the_quantity_check(flagged):
    dup = next(r for r in flagged["DUPLICATE"] if r["record"]["invoice_number"] == "03-58114")
    assert "QTY_VARIANCE" in [f["code"] for f in dup["findings"]]


def test_recurring_fee_for_a_new_period_is_not_a_duplicate(data):
    nov = _by_number(data, "KIT-MPS-2611")
    assert _codes(data, nov) == []
    d = copy.deepcopy(data)
    _by_number(d, "KIT-MPS-2611")["service_period"] = "2026-10"   # same period billed twice
    assert "DUPLICATE" in _codes(d, _by_number(d, "KIT-MPS-2611"))
    d = copy.deepcopy(data)
    for p in d["purchase_orders"]:
        if p["po_number"] == nov["po_number"]:
            p["lines"][0].pop("recurring")   # without the recurring flag the old rule applies
    assert "DUPLICATE" in _codes(d, _by_number(d, "KIT-MPS-2611"))


def test_a_matched_credit_note_clears_the_price_block_and_is_netted(data, rows):
    inv = _by_number(data, "SSF-26-1187")
    assert _codes(data, inv) == []
    d = copy.deepcopy(data)
    d["credit_notes"] = [c for c in d["credit_notes"] if c["credit_id"] != "CN-7004"]
    assert _codes(d, _by_number(d, "SSF-26-1187")) == ["PRICE_VARIANCE"]
    p = proposal(data, rows)
    cn = next(c for c in p["credits"] if c["credit_id"] == "CN-7004")
    assert cn["state"] == "Applied" and cn["match"]["invoice_id"] == inv["invoice_id"] and cn["match"]["line"] == 1
    assert next(c for c in p["credits"] if c["credit_id"] == "CN-7002")["match"]["status"] == "Unmatched"
    assert credit_match(data, next(c for c in data["credit_notes"] if c["credit_id"] == "CN-7001"))["status"] == "Matched"


def test_goods_returned_reduce_the_quantity_received_until_a_debit_note_is_raised(data):
    tips = _by_number(data, "HLC-2026-4519")
    f = Engine(data).evaluate_invoice(tips)["findings"]
    assert [x["code"] for x in f] == ["QTY_VARIANCE"] and "6 returned to the supplier (RTV-3002)" in f[0]["message"]
    d = copy.deepcopy(data)
    t = _by_number(d, "HLC-2026-4519")
    d["credit_notes"].append({"credit_id": "DN-9002", "type": "Debit note", "vendor_id": t["vendor_id"], "credit_number": "DN-9002", "date": "2026-11-26",
                              "reference": t["invoice_number"], "reason": "Return RTV-3002", "net": -312.0, "vat": 0.0, "gross": -312.0,
                              "invoice_id": t["invoice_id"], "po_number": t["po_number"], "line": 1, "qty": 6, "return_id": "RTV-3002"})
    assert _codes(d, t) == []
    assert _codes(data, _by_number(data, "04-73318")) == []   # DN-9001 already raised for RTV-3001
