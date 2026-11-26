"""Excel import/export in the same four-sheet layout the web app accepts.

Sheets: Vendors, PurchaseOrders, GoodsReceipts, Invoices. Order and invoice
lines are one row per line, with header fields repeated on each row.
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

VENDOR_COLS = ["vendor_id", "name", "country", "category", "vat_number", "bank_ref",
               "bank_last_changed", "payment_terms_days", "contact_phone_on_file"]
PO_COLS = ["po_number", "vendor_id", "buyer", "cost_centre", "created", "line", "sku", "description", "qty", "unit_price"]
GRN_COLS = ["grn_number", "po_number", "received_on", "received_by", "line", "qty_received"]
INV_COLS = ["invoice_id", "invoice_number", "vendor_id", "po_number", "invoice_date", "received_date", "due_date",
            "bank_ref", "vat_rate", "vat", "note_on_invoice", "line", "description", "qty", "unit_price"]


def _safe(v):
    """Guardrail: neutralise spreadsheet formula injection in exported text."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def export_template(data: dict, path: Path) -> None:
    wb = Workbook()
    sheets = [
        ("Vendors", VENDOR_COLS, [[v.get(c) for c in VENDOR_COLS] for v in data["vendors"]]),
        ("PurchaseOrders", PO_COLS, [[p[c] for c in PO_COLS[:5]] + [l[c] for c in PO_COLS[5:]]
                                    for p in data["purchase_orders"] for l in p["lines"]]),
        ("GoodsReceipts", GRN_COLS, [[g[c] for c in GRN_COLS[:4]] + [l["line"], l["qty_received"]]
                                     for g in data["goods_receipts"] for l in g["lines"]]),
        ("Invoices", INV_COLS, [[i.get(c) for c in INV_COLS[:11]] + [l["line"], l["description"], l["qty"], l["unit_price"]]
                                for i in data["invoices"] for l in i["lines"]]),
    ]
    wb.remove(wb.active)
    for name, cols, rows in sheets:
        ws = wb.create_sheet(name)
        ws.append(cols)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="0C2D33")
        for r in rows:
            ws.append([_safe(v) for v in r])
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 2))
        ws.freeze_panes = "A2"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def load_workbook_data(path: Path) -> dict:
    wb = load_workbook(path, data_only=True)

    def rows(name):
        ws = wb[name]
        it = ws.iter_rows(values_only=True)
        head = [str(h) for h in next(it)]
        # Undo the export guard: a leading apostrophe was added to text starting with = + - @
        clean = lambda v: v[1:] if isinstance(v, str) and len(v) > 1 and v[0] == "'" and v[1] in "=+-@" else v
        return [dict(zip(head, map(clean, r))) for r in it if any(v is not None for v in r)]

    vendors = rows("Vendors")
    pos, grns, invs = {}, {}, {}
    for r in rows("PurchaseOrders"):
        p = pos.setdefault(r["po_number"], {k: r[k] for k in PO_COLS[:5]} | {"status": "Open", "lines": []})
        p["lines"].append({k: r[k] for k in PO_COLS[5:]})
    for r in rows("GoodsReceipts"):
        g = grns.setdefault(r["grn_number"], {k: r[k] for k in GRN_COLS[:4]} | {"lines": []})
        g["lines"].append({"line": r["line"], "qty_received": r["qty_received"]})
    for r in rows("Invoices"):
        i = invs.setdefault(r["invoice_id"], {k: r[k] for k in INV_COLS[:11]} | {"currency": "EUR", "lines": []})
        i["lines"].append({k: r[k] for k in ("line", "description", "qty", "unit_price")})
    for i in invs.values():
        i["net"] = round(sum(l["qty"] * l["unit_price"] for l in i["lines"]), 2)
        i["gross"] = round(i["net"] + i["vat"], 2)
    return {"company": "Uploaded data", "vendors": vendors, "purchase_orders": list(pos.values()),
            "goods_receipts": list(grns.values()), "invoices": list(invs.values())}
