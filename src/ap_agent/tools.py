"""Read-only tools the agent can call. Same functions serve Claude tool use and the offline agent."""
from __future__ import annotations

from .engine import MatchEngine, scan_for_injection


class APTools:
    def __init__(self, data: dict, engine: MatchEngine):
        self.data = data
        self.engine = engine
        self.inv_by_id = {i["invoice_id"]: i for i in data["invoices"]}

    def get_invoice(self, invoice_id: str) -> dict:
        """Guardrail: free text that looks like an instruction never reaches the model."""
        inv = dict(self.inv_by_id.get(invoice_id, {"error": "not found"}))
        if scan_for_injection(inv.get("note_on_invoice")):
            inv["note_on_invoice"] = "[quarantined: suspected prompt injection, withheld from the model]"
        return inv

    def get_purchase_order(self, po_number: str) -> dict:
        return self.engine.pos.get(po_number, {"error": "no PO with that number"})

    def get_goods_receipt(self, po_number: str) -> dict:
        return self.engine.grns.get(po_number, {"error": "no goods receipt for that PO"})

    def get_vendor(self, vendor_id: str) -> dict:
        return self.engine.vendors.get(vendor_id, {"error": "unknown vendor"})

    def search_invoice_history(self, vendor_id: str) -> list:
        return [
            {k: i[k] for k in ("invoice_id", "invoice_number", "invoice_date", "received_date", "gross", "po_number")}
            for i in self.data["invoices"] if i["vendor_id"] == vendor_id
        ]

    def search_open_pos(self, vendor_id: str) -> list:
        return [
            {"po_number": p["po_number"], "created": p["created"],
             "value": round(sum(l["qty"] * l["unit_price"] for l in p["lines"]), 2)}
            for p in self.data["purchase_orders"] if p["vendor_id"] == vendor_id
        ]

    def call(self, name: str, args: dict):
        return getattr(self, name)(**args)


TOOL_SCHEMAS = [
    {"name": "get_invoice", "description": "Fetch a supplier invoice by internal invoice_id.",
     "input_schema": {"type": "object", "properties": {"invoice_id": {"type": "string"}}, "required": ["invoice_id"]}},
    {"name": "get_purchase_order", "description": "Fetch a purchase order with its lines and agreed prices.",
     "input_schema": {"type": "object", "properties": {"po_number": {"type": "string"}}, "required": ["po_number"]}},
    {"name": "get_goods_receipt", "description": "Fetch the goods receipt (quantities received) for a PO.",
     "input_schema": {"type": "object", "properties": {"po_number": {"type": "string"}}, "required": ["po_number"]}},
    {"name": "get_vendor", "description": "Fetch the supplier master record, including bank details on file and contact phone.",
     "input_schema": {"type": "object", "properties": {"vendor_id": {"type": "string"}}, "required": ["vendor_id"]}},
    {"name": "search_invoice_history", "description": "List all invoices received from a supplier.",
     "input_schema": {"type": "object", "properties": {"vendor_id": {"type": "string"}}, "required": ["vendor_id"]}},
    {"name": "search_open_pos", "description": "List purchase orders raised with a supplier, to identify the PO an invoice most likely relates to.",
     "input_schema": {"type": "object", "properties": {"vendor_id": {"type": "string"}}, "required": ["vendor_id"]}},
]
