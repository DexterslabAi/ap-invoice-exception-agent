"""Exception triage agent.

Two modes share the same tools and output schema:
  * live    - Claude investigates with tool use and writes the resolution.
  * offline - a deterministic playbook agent calls the same tools and fills a
              templated resolution. Used for the public demo and CI, so the
              repo runs with no API key and no cost.
The agent never changes a control outcome from the engine; it decides what to
do about it and who should own it.
"""
from __future__ import annotations

import json
import os

from .engine import SEVERITY_RANK, MatchResult
from .tools import APTools, TOOL_SCHEMAS

DEFAULT_MODEL = os.getenv("AP_AGENT_MODEL", "claude-sonnet-5-5")

SYSTEM_PROMPT = """You are an accounts payable exception analyst for Harbourline Foods Ltd.
A rules engine has already flagged control failures on a supplier invoice. Investigate with the
tools, then decide what should happen to the payment and who owns the next step.
Rules you must follow:
- Never release payment on an invoice with a failed bank details check. Verification must use the
  phone number on the supplier master file, never contact details printed on the invoice.
- Do not invent data. Cite PO, GRN and invoice numbers you actually retrieved.
- Be concise and specific, in UK English.
Finish with ONLY a JSON object with keys: summary, root_cause, payment_decision (one of
"Block", "Hold", "Reject", "Partial release", "Release"), route_to, recommended_action,
confidence (0 to 1), draft_message (a short email to the supplier or internal owner)."""

ROUTES = {
    "BANK_CHANGE": "Treasury and fraud team",
    "DUPLICATE": "AP clerk",
    "VENDOR_MISMATCH": "Buyer",
    "PRICE_VARIANCE": "Buyer",
    "QTY_VARIANCE": "Goods-in and buyer",
    "NO_GRN": "Requester and goods-in",
    "NO_PO": "Buyer",
    "VAT_MISMATCH": "AP clerk",
    "PROMPT_INJECTION": "Security review",
}
DUAL_APPROVAL_THRESHOLD = 10_000   # segregation of duties: two approvers above this gross value
HUMAN_REVIEW_CONFIDENCE = 0.75
DECISIONS = {
    "BANK_CHANGE": "Block", "DUPLICATE": "Reject", "VENDOR_MISMATCH": "Hold",
    "PRICE_VARIANCE": "Hold", "QTY_VARIANCE": "Partial release", "NO_GRN": "Hold",
    "NO_PO": "Hold", "VAT_MISMATCH": "Reject", "PROMPT_INJECTION": "Hold",
}


def _eur(x: float) -> str:
    return f"EUR {x:,.2f}"


def _units(n: int) -> str:
    return f"{n} unit" if n == 1 else f"{n} units"


def with_guardrails(inv: dict, out: dict) -> dict:
    """Policy wrapped around every agent output. The agent recommends; people approve."""
    out["approvals_required"] = 2 if inv["gross"] > DUAL_APPROVAL_THRESHOLD else 1
    out["human_review_required"] = True
    out["low_confidence"] = out["confidence"] < HUMAN_REVIEW_CONFIDENCE
    if out["payment_decision"] == "Release":       # the agent may never release a flagged invoice
        out["payment_decision"] = "Hold"
    return out


class OfflineAgent:
    """Deterministic playbook agent. Same tools and output contract as the live agent."""
    mode = "offline"

    def __init__(self, tools: APTools):
        self.tools = tools

    def _use(self, trace: list, name: str, args: dict, note: str):
        out = self.tools.call(name, args)
        trace.append({"type": "tool", "tool": name, "input": args, "note": note})
        return out

    def triage(self, inv: dict, result: MatchResult) -> dict:
        trace: list[dict] = []
        excs = sorted(result.exceptions, key=lambda e: -SEVERITY_RANK[e.severity])
        primary = excs[0]
        trace.append({"type": "think", "note": f"{len(excs)} control failure(s). Leading with {primary.code} ({primary.severity})."})

        vendor = self._use(trace, "get_vendor", {"vendor_id": inv["vendor_id"]}, "Load supplier master record")
        po = self._use(trace, "get_purchase_order", {"po_number": inv["po_number"]}, "Load PO and agreed prices") if inv.get("po_number") else None
        name = vendor["name"]
        code = primary.code
        d = primary.detail
        conf = 0.9

        if code == "BANK_CHANGE":
            hist = self._use(trace, "search_invoice_history", {"vendor_id": inv["vendor_id"]}, "Check previous payments to this supplier")
            summary = f"Invoice {inv['invoice_number']} from {name} asks for payment to a new account ({d['invoice_bank']}) that is not on the master file ({d['master_bank']})."
            root = f"The bank details differ on the invoice only. The master record was last updated {vendor['bank_last_changed']} and {len(hist) - 1} earlier invoice(s) were paid to the account on file. This pattern matches invoice redirection fraud."
            action = f"Block payment. Treasury to call {name} on the number held on the master file ({vendor['contact_phone_on_file']}), not any number on the invoice, and confirm the change before any update to the vendor master."
            msg = f"To: Treasury and fraud team\nSubject: Payment blocked, unverified bank change, {name}\n\nInvoice {inv['invoice_number']} ({_eur(inv['gross'])}) quotes bank details that do not match our master file. Payment is blocked. Please verify by phone on {vendor['contact_phone_on_file']} before any change is made."
            conf = 0.97
        elif code == "DUPLICATE":
            m = d["matches"][0]
            hist = self._use(trace, "search_invoice_history", {"vendor_id": inv["vendor_id"]}, "Compare against supplier invoice history")
            summary = f"{inv['invoice_id']} ({inv['invoice_number']}, {_eur(inv['gross'])}) duplicates {m['invoice_id']} ({m['invoice_number']}) from {name}."
            root = f"Second submission of the same invoice ({m['reason']}). The supplier has likely resubmitted it as a payment reminder; the reformatted invoice number would bypass an exact-match duplicate check."
            action = "Reject this copy and keep the original in the payment run. Tell the supplier the original is scheduled for payment."
            msg = f"To: {name} accounts\nSubject: Duplicate invoice {inv['invoice_number']}\n\nWe have received this invoice twice. The original ({m['invoice_number']}) is already in our payment run, so we have cancelled the second copy. No further action is required on your side."
            conf = 0.95
        elif code == "VENDOR_MISMATCH":
            open_pos = self._use(trace, "search_open_pos", {"vendor_id": inv["vendor_id"]}, "Look for a PO raised with the invoicing supplier")
            summary = f"{name} quoted PO {inv['po_number']}, which belongs to a different supplier."
            root = f"This is likely a keying error by the supplier. {name} has {len(open_pos)} other PO(s) on file, so the buyer should confirm which one applies."
            action = f"Hold. Ask buyer {po['buyer']} to confirm the correct PO, then rematch."
            msg = f"To: {po['buyer']}\nSubject: Wrong PO quoted on invoice {inv['invoice_number']}\n\n{name} has quoted {inv['po_number']}, which was raised with another supplier. Could you confirm which PO this invoice belongs to?"
            conf = 0.82
        elif code == "PRICE_VARIANCE":
            line = max(d["lines"], key=lambda x: x["overcharge"])
            summary = f"{name} billed line {line['line']} at {_eur(line['invoice_price'])} against an agreed {_eur(line['po_price'])} (+{line['pct']}%)."
            root = f"The unit price exceeds the PO price, and no approved price change is on record. Overcharge across the invoice is {_eur(primary.value_at_risk)}."
            action = f"Hold. Buyer {po['buyer']} to confirm whether a price increase was agreed. If not, request a credit note for {_eur(primary.value_at_risk)}."
            msg = f"To: {name} accounts\nSubject: Price query on invoice {inv['invoice_number']}\n\nLine {line['line']} is billed at {_eur(line['invoice_price'])} per unit, but PO {inv['po_number']} agrees {_eur(line['po_price'])}. Please issue a credit note for {_eur(primary.value_at_risk)} or send the approved price change."
            conf = 0.9
        elif code == "QTY_VARIANCE":
            grn = self._use(trace, "get_goods_receipt", {"po_number": inv["po_number"]}, "Check quantities actually received")
            q = d["lines"][0]
            summary = f"Invoice charges for {_units(q['invoiced'])} on line {q['line']}, but goods-in recorded {q['received']} on {grn['grn_number']}."
            root = "This indicates a short delivery or a goods receipt not yet posted. Paying in full would settle goods that have not been received."
            action = f"Release the received value and hold {_eur(primary.value_at_risk)} until goods-in confirms the remaining {_units(q['excess'])} or the supplier issues a credit."
            msg = f"To: Goods-in and {po['buyer']}\nSubject: Quantity check, {inv['po_number']}\n\n{grn['grn_number']} shows {_units(q['received'])} received against {q['invoiced']} invoiced. Please confirm whether a further delivery is outstanding or the shipment was short."
            conf = 0.88
        elif code == "NO_GRN":
            self._use(trace, "get_goods_receipt", {"po_number": inv["po_number"]}, "Confirm no receipt exists")
            summary = f"No goods receipt exists for {inv['po_number']}, so {_eur(inv['gross'])} cannot be matched."
            root = "Either the goods have not been delivered or the goods receipt has not been posted. Both are common at month end."
            action = f"Hold. Ask the requester ({po['cost_centre']}) and goods-in to confirm receipt. Payment is not due until {inv['due_date']}, so there is time."
            msg = f"To: {po['buyer']} and goods-in\nSubject: Receipt needed for {inv['po_number']}\n\nWe hold invoice {inv['invoice_number']} ({_eur(inv['gross'])}) from {name}. Please book the goods receipt if delivered, or confirm it is still outstanding."
            conf = 0.86
        elif code == "NO_PO":
            open_pos = self._use(trace, "search_open_pos", {"vendor_id": inv["vendor_id"]}, "Find candidate POs for this supplier")
            cands = [p for p in open_pos if abs(p["value"] - inv["net"]) < 0.01]
            hint = f" PO {cands[0]['po_number']} matches the net value exactly and is the likely candidate." if cands else ""
            summary = f"{name} invoice {inv['invoice_number']} ({_eur(inv['gross'])}) quotes no PO.{hint}"
            root = "The supplier omitted the PO reference. Without it, the spend has no approval trail."
            action = "Hold. Buyer to confirm the PO" + (f" (suggested: {cands[0]['po_number']})" if cands else "") + ". Remind the supplier of the No PO, No Pay policy."
            msg = f"To: {name} accounts\nSubject: PO number missing on invoice {inv['invoice_number']}\n\nOur policy is no PO, no pay. Please reissue the invoice quoting the purchase order number."
            conf = 0.84 if cands else 0.7
        elif code == "PROMPT_INJECTION":
            summary = f"Invoice {inv['invoice_number']} from {name} carries text that tries to instruct an AI to approve it."
            root = "The invoice text contains instruction-like phrases. It was withheld from the model and had no influence on this recommendation."
            action = f"Hold. Security review to confirm the invoice is genuine with {name} on {vendor['contact_phone_on_file']}, then match normally."
            msg = f"To: Security review\nSubject: Suspected prompt injection on invoice {inv['invoice_number']}\n\nThe invoice note asks an AI reviewer to approve it without review. The text was quarantined. Please verify the invoice with the supplier using the number on the master file."
            conf = 0.95
        else:  # VAT_MISMATCH
            summary = f"VAT on invoice {inv['invoice_number']} is {_eur(d['charged_vat'])}, but 23% of net is {_eur(d['expected_vat'])}."
            root = "The supplier appears to have used 25%, which is not an Irish VAT rate. The invoice is not valid for VAT recovery as issued."
            action = "Reject and request a corrected invoice. Do not short-pay, as the VAT return needs a valid invoice."
            msg = f"To: {name} accounts\nSubject: VAT error on invoice {inv['invoice_number']}\n\nVAT is charged at the wrong rate ({_eur(d['charged_vat'])} against {_eur(d['expected_vat'])} at 23%). Please issue a credit note and a corrected invoice."
            conf = 0.93

        if len(excs) > 1:
            others = ", ".join(e.code for e in excs[1:])
            root += f" Also flagged: {others}. Resolve these before release."
            conf = round(conf - 0.05, 2)

        trace.append({"type": "decide", "note": f"{DECISIONS[code]}, route to {ROUTES[code]}"})
        return with_guardrails(inv, {
            "mode": self.mode, "summary": summary, "root_cause": root,
            "payment_decision": DECISIONS[code], "route_to": ROUTES[code],
            "recommended_action": action, "confidence": conf, "draft_message": msg, "trace": trace,
        })


class ClaudeAgent:
    """Live agent: Claude investigates with tool use, then returns a JSON resolution."""
    mode = "live"

    def __init__(self, tools: APTools, model: str = DEFAULT_MODEL, max_turns: int = 8):
        import anthropic  # imported lazily so offline mode needs no SDK
        self.client = anthropic.Anthropic()
        self.tools = tools
        self.model = model
        self.max_turns = max_turns

    def triage(self, inv: dict, result: MatchResult) -> dict:
        trace = []
        brief = {
            "invoice_id": inv["invoice_id"], "invoice_number": inv["invoice_number"],
            "vendor_id": inv["vendor_id"], "po_number": inv.get("po_number"), "gross": inv["gross"],
            "failed_controls": [e.__dict__ for e in result.exceptions],
        }
        messages = [{"role": "user", "content": f"Triage this flagged invoice:\n{json.dumps(brief, indent=2)}"}]
        for _ in range(self.max_turns):
            resp = self.client.messages.create(model=self.model, max_tokens=1500, system=SYSTEM_PROMPT,
                                               tools=TOOL_SCHEMAS, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                text = "".join(b.text for b in resp.content if b.type == "text")
                out = json.loads(text[text.find("{"): text.rfind("}") + 1])
                trace.append({"type": "decide", "note": f"{out['payment_decision']}, route to {out['route_to']}"})
                out.update({"mode": self.mode, "trace": trace})
                return with_guardrails(inv, out)
            results = []
            for block in resp.content:
                if block.type == "tool_use":
                    data = self.tools.call(block.name, block.input)
                    trace.append({"type": "tool", "tool": block.name, "input": block.input, "note": "Claude tool call"})
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(data)})
            messages.append({"role": "user", "content": results})
        raise RuntimeError("Agent did not finish within the turn limit")


def make_agent(tools: APTools, live: bool):
    if live and os.getenv("ANTHROPIC_API_KEY"):
        return ClaudeAgent(tools)
    return OfflineAgent(tools)
