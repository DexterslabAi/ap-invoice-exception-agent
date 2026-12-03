"""Read-only tools the agent can call. The same functions serve Claude tool use and the offline agent.

There is deliberately no tool that releases a payment, changes a block, edits the
vendor master or sends a message. The agent can only read and recommend.
"""
from __future__ import annotations

from .engine import Engine, scan_injection


class APTools:
    def __init__(self, data: dict, engine: Engine):
        self.data = data
        self.engine = engine
        self.inv_by_id = {i["invoice_id"]: i for i in data["invoices"]}

    def get_invoice(self, invoice_id: str) -> dict:
        """Guardrail: free text that looks like an instruction never reaches the model."""
        inv = dict(self.inv_by_id.get(invoice_id, {"error": "not found"}))
        if scan_injection(inv.get("note_on_invoice")):
            inv["note_on_invoice"] = "[withheld: instruction-like text, not shown to the model]"
        return inv

    def get_purchase_order(self, po_number: str) -> dict:
        return self.engine.pos.get(po_number, {"error": "no PO with that number"})

    def get_receipt(self, po_number: str) -> dict:
        return self.engine.receipts.get(po_number, {"error": "no goods receipt or service entry for that PO"})

    def get_vendor(self, vendor_id: str) -> dict:
        return self.engine.vendors.get(vendor_id, {"error": "unknown supplier"})

    def search_invoice_history(self, vendor_id: str) -> list:
        return [{k: i.get(k) for k in ("invoice_id", "invoice_number", "invoice_date", "gross", "po_number", "status", "paid_on")}
                for i in self.data["invoices"] if i["vendor_id"] == vendor_id]

    def search_open_pos(self, vendor_id: str) -> list:
        return [{"po_number": p["po_number"], "created": p["created"], "buyer": p["buyer"], "value": round(sum(x["qty"] * x["unit_price"] for x in p["lines"]), 2)}
                for p in self.data["purchase_orders"] if p["vendor_id"] == vendor_id]

    def get_vendor_changes(self, vendor_id: str) -> list:
        return [c for c in self.data.get("vendor_changes", []) if c["vendor_id"] == vendor_id]

    def get_payment_history(self, vendor_id: str) -> list:
        return [{"run_id": r["run_id"], "run_date": r["run_date"], "paid": x["paid"], "invoice_id": x["invoice_id"]}
                for r in self.data.get("payment_runs", []) for x in r["items"] if x["vendor_id"] == vendor_id]

    def get_supplier_query(self, query_id: str) -> dict:
        """Guardrail: a supplier message with instruction-like text is withheld from the model."""
        q = dict(next((x for x in self.data.get("supplier_queries", []) if x["query_id"] == query_id), {"error": "not found"}))
        if scan_injection(q.get("body")):
            q["body"] = "[withheld: instruction-like text, not shown to the model]"
        return q

    def call(self, name: str, args: dict):
        if name not in TOOL_NAMES:
            raise ValueError(f"Unknown or non read-only tool: {name}")
        return getattr(self, name)(**args)


def _schema(name: str, desc: str, arg: str) -> dict:
    return {"name": name, "description": desc, "input_schema": {"type": "object", "properties": {arg: {"type": "string"}}, "required": [arg]}}


TOOL_SCHEMAS = [
    _schema("get_invoice", "Fetch a supplier invoice by internal document number, for example INV-4089.", "invoice_id"),
    _schema("get_purchase_order", "Fetch a purchase order with its lines, agreed prices and buyer.", "po_number"),
    _schema("get_receipt", "Fetch the goods receipt or service entry recorded against a PO.", "po_number"),
    _schema("get_vendor", "Fetch the supplier master record: bank details on file, callback number, terms, VAT treatment, withholding tax.", "vendor_id"),
    _schema("search_invoice_history", "List all invoices from a supplier, with status and payment date.", "vendor_id"),
    _schema("search_open_pos", "List purchase orders raised with a supplier.", "vendor_id"),
    _schema("get_vendor_changes", "List vendor master change requests for a supplier, with callback and approval details.", "vendor_id"),
    _schema("get_supplier_query", "Fetch a supplier email or portal message from the AP mailbox, by query number, for example SQ-601.", "query_id"),
    _schema("get_payment_history", "List payments made to a supplier in released payment runs.", "vendor_id"),
]
TOOL_NAMES = {t["name"] for t in TOOL_SCHEMAS}
