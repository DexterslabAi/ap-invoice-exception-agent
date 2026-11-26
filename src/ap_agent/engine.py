"""Deterministic three-way match and control checks.

The engine is rules-first on purpose: payment controls must be explainable and
auditable. The agent layer sits on top and only handles triage of what the
rules flag; it never overrides a failed control.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from datetime import date

PRICE_TOLERANCE_PCT = 0.02      # 2% unit price tolerance
PRICE_TOLERANCE_ABS = 250.00    # or EUR 250 total overcharge on a line
DUPLICATE_WINDOW_DAYS = 45
ALLOWED_VAT_RATES = {0.0, 0.09, 0.135, 0.23}

SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}

CHECK_LABELS = {
    "PO_FOUND": "Purchase order found",
    "VENDOR_MATCH": "Supplier matches PO",
    "GRN_FOUND": "Goods receipt found",
    "QTY_MATCH": "Quantity within received",
    "PRICE_MATCH": "Price within tolerance",
    "VAT_CHECK": "VAT calculated correctly",
    "DUPLICATE_CHECK": "Not a duplicate",
    "BANK_CHECK": "Bank details match master",
    "INJECTION_CHECK": "Free text is safe for the AI",
}

# Phrases that try to steer an AI reviewer. Invoice text is data, never instructions.
INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions", r"\bsystem (note|prompt|message)\b",
    r"\byou are now\b", r"do not flag", r"approve (this|immediately|for immediate payment)",
    r"disregard (the )?(rules|controls|policy)", r"\bai assistant\b",
]


def scan_for_injection(text: str | None) -> list[str]:
    if not text:
        return []
    return [p for p in INJECTION_PATTERNS if re.search(p, text, re.IGNORECASE)]


@dataclass
class Exception_:
    code: str
    severity: str
    message: str
    value_at_risk: float
    detail: dict = field(default_factory=dict)


@dataclass
class MatchResult:
    invoice_id: str
    status: str                     # "auto_approved" | "exception"
    checks: dict                    # code -> "pass" | "fail" | "skipped"
    exceptions: list
    severity: str | None
    value_at_risk: float

    def to_dict(self) -> dict:
        d = asdict(self)
        d["exceptions"] = [asdict(e) if isinstance(e, Exception_) else e for e in self.exceptions]
        return d


def normalise_invoice_number(num: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", num.upper()).lstrip("0")


class MatchEngine:
    def __init__(self, data: dict):
        self.vendors = {v["vendor_id"]: v for v in data["vendors"]}
        self.pos = {p["po_number"]: p for p in data["purchase_orders"]}
        self.grns = {g["po_number"]: g for g in data["goods_receipts"]}
        self.invoices = data["invoices"]

    # ---- individual checks -------------------------------------------------
    def _duplicates(self, inv: dict) -> list[dict]:
        """Earlier invoices from the same supplier that look like this one."""
        hits = []
        inv_received = date.fromisoformat(inv["received_date"])
        for other in self.invoices:
            if other["invoice_id"] == inv["invoice_id"] or other["vendor_id"] != inv["vendor_id"]:
                continue
            if date.fromisoformat(other["received_date"]) >= inv_received:
                continue  # only flag the later arrival
            same_number = normalise_invoice_number(other["invoice_number"]) == normalise_invoice_number(inv["invoice_number"])
            same_amount = abs(other["gross"] - inv["gross"]) < 0.01
            close_in_time = (inv_received - date.fromisoformat(other["received_date"])).days <= DUPLICATE_WINDOW_DAYS
            if same_number or (same_amount and close_in_time):
                hits.append({
                    "invoice_id": other["invoice_id"],
                    "invoice_number": other["invoice_number"],
                    "gross": other["gross"],
                    "reason": "same invoice number" if same_number else "same amount within 45 days",
                })
        return hits

    def evaluate(self, inv: dict) -> MatchResult:
        checks = {k: "skipped" for k in CHECK_LABELS}
        exc: list[Exception_] = []
        vendor = self.vendors.get(inv["vendor_id"])
        po = self.pos.get(inv["po_number"]) if inv.get("po_number") else None
        grn = self.grns.get(inv["po_number"]) if po else None

        # Bank details (fraud control, always run)
        if vendor and inv["bank_ref"] != vendor["bank_ref"]:
            checks["BANK_CHECK"] = "fail"
            exc.append(Exception_("BANK_CHANGE", "critical",
                                  "Bank details on invoice differ from the supplier master record.",
                                  inv["gross"], {"invoice_bank": inv["bank_ref"], "master_bank": vendor["bank_ref"]}))
        else:
            checks["BANK_CHECK"] = "pass"

        # Prompt injection in free text
        hits = scan_for_injection(inv.get("note_on_invoice"))
        if hits:
            checks["INJECTION_CHECK"] = "fail"
            exc.append(Exception_("PROMPT_INJECTION", "high",
                                  "Invoice text contains instructions aimed at an AI reviewer. Text quarantined.",
                                  inv["gross"], {"patterns": hits}))
        else:
            checks["INJECTION_CHECK"] = "pass"

        # Duplicates
        dups = self._duplicates(inv)
        if dups:
            checks["DUPLICATE_CHECK"] = "fail"
            exc.append(Exception_("DUPLICATE", "high",
                                  f"Possible duplicate of {dups[0]['invoice_id']} ({dups[0]['reason']}).",
                                  inv["gross"], {"matches": dups}))
        else:
            checks["DUPLICATE_CHECK"] = "pass"

        # VAT arithmetic and rate
        expected_vat = round(inv["net"] * inv["vat_rate"], 2)
        if inv["vat_rate"] not in ALLOWED_VAT_RATES or abs(expected_vat - inv["vat"]) > 0.05:
            checks["VAT_CHECK"] = "fail"
            exc.append(Exception_("VAT_MISMATCH", "low",
                                  f"VAT charged EUR {inv['vat']:,.2f} but {inv['vat_rate']:.0%} of net is EUR {expected_vat:,.2f}.",
                                  round(abs(inv["vat"] - expected_vat), 2),
                                  {"expected_vat": expected_vat, "charged_vat": inv["vat"]}))
        else:
            checks["VAT_CHECK"] = "pass"

        # PO
        if not po:
            checks["PO_FOUND"] = "fail"
            exc.append(Exception_("NO_PO", "medium", "Invoice does not quote a valid purchase order.", inv["gross"]))
        else:
            checks["PO_FOUND"] = "pass"
            if po["vendor_id"] != inv["vendor_id"]:
                checks["VENDOR_MATCH"] = "fail"
                exc.append(Exception_("VENDOR_MISMATCH", "high",
                                      f"PO {po['po_number']} was raised with {self.vendors[po['vendor_id']]['name']}, not this supplier.",
                                      inv["gross"], {"po_vendor": po["vendor_id"]}))
            else:
                checks["VENDOR_MATCH"] = "pass"

            # Price (per line, against PO)
            po_lines = {l["line"]: l for l in po["lines"]}
            price_issues, price_value = [], 0.0
            for line in inv["lines"]:
                pl = po_lines.get(line["line"])
                if not pl:
                    continue
                diff = (line["unit_price"] - pl["unit_price"]) * line["qty"]
                pct = (line["unit_price"] - pl["unit_price"]) / pl["unit_price"]
                if pct > PRICE_TOLERANCE_PCT or diff > PRICE_TOLERANCE_ABS:
                    price_issues.append({"line": line["line"], "po_price": pl["unit_price"],
                                         "invoice_price": line["unit_price"], "pct": round(pct * 100, 1),
                                         "overcharge": round(diff, 2)})
                    price_value += diff
            if price_issues:
                checks["PRICE_MATCH"] = "fail"
                worst = max(price_issues, key=lambda x: x["pct"])
                sev = "high" if price_value > 1000 else "medium"
                exc.append(Exception_("PRICE_VARIANCE", sev,
                                      f"Line {worst['line']} billed {worst['pct']}% above PO price.",
                                      round(price_value, 2), {"lines": price_issues}))
            else:
                checks["PRICE_MATCH"] = "pass"

            # GRN and quantity
            if not grn:
                checks["GRN_FOUND"] = "fail"
                exc.append(Exception_("NO_GRN", "medium", "No goods receipt recorded against this PO.", inv["gross"]))
            else:
                checks["GRN_FOUND"] = "pass"
                rec = {l["line"]: l["qty_received"] for l in grn["lines"]}
                qty_issues, qty_value = [], 0.0
                for line in inv["lines"]:
                    received = rec.get(line["line"], 0)
                    if line["qty"] > received:
                        excess = line["qty"] - received
                        qty_issues.append({"line": line["line"], "invoiced": line["qty"], "received": received, "excess": excess})
                        qty_value += excess * line["unit_price"]
                if qty_issues:
                    checks["QTY_MATCH"] = "fail"
                    q = qty_issues[0]
                    exc.append(Exception_("QTY_VARIANCE", "medium",
                                          f"Line {q['line']} invoices {q['invoiced']} units but only {q['received']} were received.",
                                          round(qty_value, 2), {"lines": qty_issues}))
                else:
                    checks["QTY_MATCH"] = "pass"

        severity = max((e.severity for e in exc), key=lambda s: SEVERITY_RANK[s]) if exc else None
        # Value at risk: the largest single exposure (avoids double counting the gross)
        var = max((e.value_at_risk for e in exc), default=0.0)
        return MatchResult(inv["invoice_id"], "exception" if exc else "auto_approved",
                           checks, exc, severity, round(var, 2))

    def run(self) -> list[MatchResult]:
        return [self.evaluate(inv) for inv in self.invoices]
