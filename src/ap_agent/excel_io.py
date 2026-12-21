"""Excel import and export in the layout the web app accepts.

Sheets: Vendors, PurchaseOrders, Receipts, GoodsReturns, Invoices, CreditNotes, VendorChanges, BankReturns, PaymentRequests,
SupplierQueries, SupplierStatements, Prepayments, Delegations, ToleranceGroups and CreditRequests.
Order, receipt and invoice lines are one row per line, with header fields
repeated on each row. The web app also accepts the Invoices sheet on its own as
a CSV file, matched against the demo master data.
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

VENDOR_COLS = ["vendor_id", "name", "country", "category", "vat_number", "vat_treatment", "bank_ref", "bank_last_changed", "payment_terms",
               "receipt_type", "contact_phone_on_file", "wht_rate", "wht_certificate_expiry", "currency", "iban", "bic", "email_domain", "intercompany", "rct_contract", "rct_rate", "last_activity"]
PO_COLS = ["po_number", "vendor_id", "buyer", "cost_centre", "created", "currency", "line", "sku", "description", "qty", "unit_price", "item_category", "match", "requested_by", "recurring", "account_assignment", "asset",
           "retention_pct", "retention_terms"]
REC_COLS = ["grn_number", "type", "po_number", "received_on", "received_by", "line", "qty_received"]
RTV_COLS = ["return_id", "vendor_id", "po_number", "grn_number", "line", "description", "qty", "returned_on", "reason", "returned_by"]
INV_COLS = ["invoice_id", "invoice_number", "vendor_id", "po_number", "invoice_date", "received_date", "payment_terms_days", "bank_ref", "vat_rate", "vat",
            "status", "paid_on", "processed_by", "note_on_invoice", "currency", "non_po_category", "cost_centre", "nonpo_approved_by", "nonpo_approver_role",
            "nonpo_approved_on", "company_code", "channel", "capture_confidence", "line", "description", "qty", "unit_price",
            "confirmed_by", "confirmed_on", "service_period", "relevant_contract", "final_invoice", "fx_rate", "paid_fx_rate", "nonpo_on_behalf_of"]
CN_COLS = ["credit_id", "vendor_id", "credit_number", "date", "reference", "reason", "net", "vat", "gross", "type", "invoice_id", "po_number", "line", "qty", "return_id", "raised_by"]
VC_COLS = ["change_id", "vendor_id", "field", "old_value", "new_value", "source", "requested_by", "requested_on", "callback_by", "callback_on",
           "number_called", "callback_confirmed", "approved_by", "approved_on", "status", "new_iban", "new_bic", "vop_result", "vop_name", "vop_on", "vies_result", "vies_on", "bank_letter_on"]
RET_COLS = ["return_id", "invoice_id", "run_id", "returned_on", "reason_code", "reason", "amount", "message"]
PRQ_COLS = ["request_id", "vendor_id", "invoice_id", "invoice_number", "gross", "bank_ref", "requested_by", "requester_email", "channel", "requested_on",
            "value_date", "status", "reason", "vop_result", "vop_name", "vop_on"]
SQ_COLS = ["query_id", "vendor_id", "from_name", "from_email", "channel", "received_on", "subject", "body", "status"]
SST_COLS = ["query_id", "invoice_number", "invoice_date", "amount"]
TG_COLS = ["group_id", "name", "categories", "vendors", "pct", "abs", "reason"]
CR_COLS = ["request_id", "invoice_id", "vendor_id", "amount", "requested_on", "requested_by", "reason"]
DEL_COLS = ["delegation_id", "from", "from_role", "to", "start", "end", "reason", "created_by", "created_on", "status"]
PP_COLS = ["prepay_id", "vendor_id", "po_number", "amount", "paid_on", "run_id", "status", "reason"]


def _safe(v):
    """Guardrail: neutralise spreadsheet formula injection in exported text."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def _vendor_row(v: dict) -> list:
    w = v.get("wht") or {}
    return [v.get(c) for c in VENDOR_COLS[:11]] + [w.get("rate"), w.get("certificate_expiry"), v.get("currency", "EUR"), v.get("iban"), v.get("bic"), v.get("email_domain"), v.get("intercompany"),
                                                     (v.get("rct") or {}).get("contract_id"), (v.get("rct") or {}).get("rate"), v.get("last_activity")]


def _vop_cells(c: dict) -> list:
    x = c.get("vop") or {}
    return [x.get("result"), x.get("name_returned"), x.get("checked_on")]


def _vop_of(r: dict) -> dict:
    return {"vop": {"result": str(r["vop_result"]), "name_returned": r.get("vop_name") or None, "checked_on": str(r.get("vop_on") or "")[:10]} if r.get("vop_result") else None}


def _vc_row(c: dict) -> list:
    cb = c.get("callback") or {}
    return [c.get(k) for k in VC_COLS[:8]] + [cb.get("by"), cb.get("on"), cb.get("number_called"), "Y" if cb.get("confirmed") else "",
                                              c.get("approved_by"), c.get("approved_on"), c["status"], c.get("new_iban"), c.get("new_bic"), *_vop_cells(c),
                                              (c.get("vies") or {}).get("result"), (c.get("vies") or {}).get("checked_on"), (c.get("bank_letter") or {}).get("received_on")]


def _inv_head(i: dict) -> list:
    a = (i.get("nonpo_approvals") or [{}])[-1]
    cap = ";".join(f"{k}={c}" for k, c in (i.get("capture") or {}).items())
    return [i.get(c) for c in INV_COLS[:15]] + [i.get("non_po_category"), i.get("cost_centre"), a.get("by"), a.get("role"), a.get("on"), i.get("company_code"), i.get("channel"), cap]


def export_template(data: dict, path: Path) -> None:
    wb = Workbook()
    sheets = [
        ("Vendors", VENDOR_COLS, [_vendor_row(v) for v in data["vendors"]]),
        ("PurchaseOrders", PO_COLS, [[p.get(c, "EUR") for c in PO_COLS[:6]] + [x.get(c) for c in PO_COLS[6:13]]
                                     + [p.get("requested_by"), x.get("recurring"), x.get("account_assignment"), x.get("asset"), x.get("retention_pct"), x.get("retention_terms")] for p in data["purchase_orders"] for x in p["lines"]]),
        ("Receipts", REC_COLS, [[g[c] for c in REC_COLS[:5]] + [x["line"], x["qty_received"]] for g in data["goods_receipts"] for x in g["lines"]]),
        ("GoodsReturns", RTV_COLS, [[r.get(k) for k in RTV_COLS] for r in data.get("goods_returns", [])]),
        ("Invoices", INV_COLS, [_inv_head(i) + [x["line"], x["description"], x["qty"], x["unit_price"]]
                                    + [(i.get("delivery_confirmation") or {}).get("by"), (i.get("delivery_confirmation") or {}).get("on"), i.get("service_period"), i.get("relevant_contract"),
                                       "Y" if i.get("final_invoice") else "", i.get("fx_rate"), i.get("paid_fx_rate"), (i.get("nonpo_approvals") or [{}])[-1].get("on_behalf_of")]
                                    for i in data["invoices"] for x in i["lines"]]),
        ("CreditNotes", CN_COLS, [[c.get(k) for k in CN_COLS] for c in data.get("credit_notes", [])]),
        ("VendorChanges", VC_COLS, [_vc_row(c) for c in data.get("vendor_changes", [])]),
        ("BankReturns", RET_COLS, [[i["invoice_id"] if k == "invoice_id" else i["payment_return"].get(k) for k in RET_COLS] for i in data["invoices"] if i.get("payment_return")]),
        ("PaymentRequests", PRQ_COLS, [[c.get(k) for k in PRQ_COLS[:13]] + _vop_cells(c) for c in data.get("payment_requests", [])]),
        ("SupplierQueries", SQ_COLS, [[q.get(k) for k in SQ_COLS] for q in data.get("supplier_queries", [])]),
        ("SupplierStatements", SST_COLS, [[q["query_id"]] + [s.get(k) for k in SST_COLS[1:]] for q in data.get("supplier_queries", []) for s in q.get("statement") or []]),
        ("Prepayments", PP_COLS, [[x.get(k) for k in PP_COLS] for x in data.get("prepayments", [])]),
        ("Delegations", DEL_COLS, [[x.get(k) for k in DEL_COLS] for x in data.get("delegations", [])]),
        ("ToleranceGroups", TG_COLS, [[";".join(x.get(k) or []) if k in ("categories", "vendors") else x.get(k) for k in TG_COLS] for x in data.get("tolerance_groups", [])]),
        ("CreditRequests", CR_COLS, [[x.get(k) for k in CR_COLS] for x in data.get("credit_requests", [])]),
    ]
    wb.remove(wb.active)
    for name, cols, rows in sheets:
        ws = wb.create_sheet(name)
        ws.append(cols)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0D1B2E")
        for r in rows:
            ws.append([_safe(v) for v in r])
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 2))
        ws.freeze_panes = "A2"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def load_workbook_data(path: Path, base: dict) -> dict:
    """Read a filled template. Company, people, schedule, payment run history and the screening list come from base."""
    from .data_gen import parse_terms
    wb = load_workbook(path, data_only=True)

    def rows(name):
        if name not in wb.sheetnames:
            return []
        it = wb[name].iter_rows(values_only=True)
        head = [str(h) for h in next(it)]
        clean = lambda v: v[1:] if isinstance(v, str) and len(v) > 1 and v[0] == "'" and v[1] in "=+-@" else v
        return [dict(zip(head, map(clean, r), strict=False)) for r in it if any(v is not None for v in r)]

    s = lambda v: "" if v is None else str(v)
    vendors = []
    for r in rows("Vendors"):
        v = {k: r.get(k) for k in VENDOR_COLS[:11]} | {"currency": s(r.get("currency")) or "EUR", "iban": r.get("iban"), "bic": r.get("bic"),
                                                    "email_domain": s(r.get("email_domain")).lower() or None,
                                                    **({"intercompany": s(r["intercompany"])} if r.get("intercompany") else {})}
        v.update(parse_terms(s(r["payment_terms"]) or "NET30"))
        v.update({"bank_verified_by_callback": True, "status": "Active", "created_on": "", "wht": None})
        if r.get("last_activity"):
            v["last_activity"] = s(r["last_activity"])[:10]
        if r.get("rct_contract"):
            v["rct"] = {"contract_id": s(r["rct_contract"]), "rate": float(r.get("rct_rate") or 0.35), "notified_on": "", "description": ""}
        if r.get("wht_rate"):
            v["wht"] = {"type": "Royalties", "rate": float(r["wht_rate"]), "treaty_rate": 0.0, "certificate": "Certificate of residence", "certificate_expiry": s(r.get("wht_certificate_expiry"))}
        vendors.append(v)
    pos, recs, invs = {}, {}, {}
    for r in rows("PurchaseOrders"):
        p = pos.setdefault(r["po_number"], {k: r[k] for k in PO_COLS[:5]} | {"currency": s(r.get("currency")) or "EUR", "status": "Open", "approved_by": "", "lines": [],
                                                                       **({"requested_by": s(r["requested_by"])} if r.get("requested_by") else {})})
        p["lines"].append({k: r[k] for k in PO_COLS[6:11]} | {"item_category": s(r.get("item_category")) or "Non-stock material",
                                                              "match": "2-way" if s(r.get("match")).replace(" ", "").lower() in ("2-way", "2way", "two-way") else "3-way",
                                                              **({"recurring": s(r["recurring"])} if r.get("recurring") else {}),
                                                              **({"account_assignment": s(r["account_assignment"]), "asset": s(r.get("asset"))} if r.get("account_assignment") else {}),
                                                              **({"retention_pct": float(r["retention_pct"]), "retention_terms": s(r.get("retention_terms"))} if r.get("retention_pct") else {})})
    for r in rows("Receipts"):
        g = recs.setdefault(r["grn_number"], {k: r[k] for k in REC_COLS[:5]} | {"lines": []})
        g["lines"].append({"line": r["line"], "qty_received": r["qty_received"]})
    for r in rows("Invoices"):
        cap = {k: float(c) for k, c in (x.split("=") for x in s(r.get("capture_confidence")).split(";") if "=" in x)}
        i = invs.setdefault(r["invoice_id"], {k: r.get(k) for k in INV_COLS[:14]} | {"currency": s(r.get("currency")) or "EUR", "lines": [],
                            "company_code": s(r.get("company_code")) or "IE01", "channel": s(r.get("channel")) or None, "capture": cap or None})
        if r.get("non_po_category"):
            i.update({"non_po_category": r["non_po_category"], "cost_centre": r.get("cost_centre"),
                      "nonpo_approvals": [{"by": r["nonpo_approved_by"], "role": r.get("nonpo_approver_role"), "on": s(r.get("nonpo_approved_on"))[:10],
                                           **({"on_behalf_of": s(r["nonpo_on_behalf_of"])} if r.get("nonpo_on_behalf_of") else {})}] if r.get("nonpo_approved_by") else []})
        i["lines"].append({k: r[k] for k in ("line", "description", "qty", "unit_price")})
        if r.get("relevant_contract"):
            i["relevant_contract"] = s(r["relevant_contract"])
        if s(r.get("final_invoice")).upper() in ("Y", "YES", "TRUE", "1"):
            i["final_invoice"] = True
        if r.get("fx_rate"):
            i["fx_rate_doc"] = float(r["fx_rate"])
        if r.get("paid_fx_rate"):
            i["paid_fx_rate"] = float(r["paid_fx_rate"])
        if r.get("service_period"):
            i["service_period"] = s(r["service_period"])
        if r.get("confirmed_by"):
            i["delivery_confirmation"] = {"by": s(r["confirmed_by"]), "role": base.get("people", {}).get(s(r["confirmed_by"]), ""), "on": s(r.get("confirmed_on"))[:10]}
    from datetime import date, timedelta
    for i in invs.values():
        i["net"] = round(sum(x["qty"] * x["unit_price"] for x in i["lines"]), 2)
        i["gross"] = round(i["net"] + float(i["vat"] or 0), 2)
        i["status"] = i.get("status") or "Open"
        i["fx_rate"] = 1.0 if i["currency"] == "EUR" else i.pop("fx_rate_doc", None) or base.get("fx_rates", {}).get("rates", {}).get(i["currency"], 1.0)
        i.pop("fx_rate_doc", None)
        i["gross_eur"] = round(i["gross"] * i["fx_rate"], 2)
        i["due_date"] = str(date.fromisoformat(s(i["invoice_date"])[:10]) + timedelta(days=int(i["payment_terms_days"] or 30)))
    changes = [{**{k: r.get(k) for k in VC_COLS[:8]}, "callback": {"done": True, "by": r["callback_by"], "on": s(r.get("callback_on")), "number_called": r.get("number_called"),
                "confirmed": s(r.get("callback_confirmed")).upper() in ("Y", "YES", "TRUE", "1")} if r.get("callback_by") else None,
                "approved_by": r.get("approved_by"), "approved_on": r.get("approved_on"), "status": r["status"],
                **({"new_iban": r["new_iban"], "new_bic": r.get("new_bic")} if r.get("new_iban") else {}), **_vop_of(r),
                **({"vies": {"result": s(r["vies_result"]), "checked_on": s(r.get("vies_on"))[:10], "name_returned": None}} if r.get("vies_result") else {}),
                **({"bank_letter": {"on_file": True, "document": "Bank letter on supplier headed paper", "received_on": s(r["bank_letter_on"])[:10]}} if r.get("bank_letter_on") else {})}
               for r in rows("VendorChanges")]
    for r in rows("BankReturns"):
        if r.get("invoice_id") in invs:
            invs[r["invoice_id"]]["payment_return"] = {k: (s(r.get(k)) if k != "amount" else float(r["amount"] or 0)) for k in RET_COLS if k != "invoice_id"}
    reqs = [{**{k: (float(r[k] or 0) if k == "gross" else (r.get(k) or None) if k == "invoice_id" else s(r.get(k))) for k in PRQ_COLS[:13]}, **_vop_of(r)} for r in rows("PaymentRequests")]
    sts: dict[str, list] = {}
    for r in rows("SupplierStatements"):
        sts.setdefault(s(r["query_id"]), []).append({"invoice_number": s(r["invoice_number"]), "invoice_date": s(r.get("invoice_date"))[:10], "amount": float(r["amount"] or 0)})
    queries = [{**{k: s(r.get(k)) for k in SQ_COLS}, "received_on": s(r.get("received_on"))[:10], "status": s(r.get("status")) or "Open",
                **({"statement": sts[s(r["query_id"])]} if s(r["query_id"]) in sts else {})} for r in rows("SupplierQueries")]
    return {**{k: base[k] for k in ("company", "people", "schedule")}, "payment_runs": [], "supplier_queries": queries,
            "prepayments": [{**{k: s(r.get(k)) for k in PP_COLS}, "amount": float(r["amount"] or 0), "paid_on": s(r.get("paid_on"))[:10], "status": s(r.get("status")) or "Open"}
                            for r in rows("Prepayments")], "watchlist": base.get("watchlist"), "doa": base.get("doa"), "fx_rates": base.get("fx_rates"),
            "intercompany": base.get("intercompany"), "company_codes": base.get("company_codes"), "decision_history": base.get("decision_history", []),
            "delegations": [{**{k: s(r.get(k)) for k in DEL_COLS}, "start": s(r.get("start"))[:10], "end": s(r.get("end"))[:10], "created_on": s(r.get("created_on"))[:10]}
                            for r in rows("Delegations")],
            "tolerance_groups": [{**{k: s(r.get(k)) for k in TG_COLS}, "categories": [x for x in s(r.get("categories")).split(";") if x], "vendors": [x for x in s(r.get("vendors")).split(";") if x],
                                  "pct": float(r.get("pct") or 0), "abs": float(r.get("abs") or 0)} for r in rows("ToleranceGroups")],
            "credit_requests": [{**{k: s(r.get(k)) for k in CR_COLS}, "amount": float(r.get("amount") or 0), "requested_on": s(r.get("requested_on"))[:10]} for r in rows("CreditRequests")],
            "payment_requests": reqs, "vendors": vendors, "purchase_orders": list(pos.values()),
            "goods_receipts": list(recs.values()), "invoices": list(invs.values()), "credit_notes": [{k: r.get(k) for k in CN_COLS if k in CN_COLS[:9] or r.get(k) not in (None, "")} for r in rows("CreditNotes")],
            "goods_returns": [{k: (s(r.get(k))[:10] if k == "returned_on" else r.get(k)) for k in RTV_COLS} for r in rows("GoodsReturns")],
            "vendor_changes": changes}
