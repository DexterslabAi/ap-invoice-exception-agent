"""Deterministic AP controls: three-way and two-way match, invoice controls, vendor master
change controls, the payment proposal and the AP position.

The engine is rules-first on purpose: payment controls must be explainable and
auditable. The agent sits on top and only investigates what the rules flag; it
never changes a control result. docs/engine.js is a line-for-line port, and
tests/test_parity.py checks that both give the same answers.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

DEFAULTS = {
    "PRICE_TOL_PCT": 0.02,      # unit price tolerance against the PO
    "PRICE_TOL_ABS": 250.0,     # and absolute overcharge per line, EUR
    "TWO_WAY_TOL_PCT": 0.01,    # tighter unit price tolerance on two-way lines, where no receipt confirms the value
    "TWO_WAY_TOL_ABS": 100.0,   # and absolute overcharge per two-way line, EUR
    "CONFIRM_LIMIT": 5000.0,    # two-way invoices above this gross value (EUR) need delivery confirmed by the requester
    "DUP_WINDOW": 45,           # days within which same supplier and amount is a suspected duplicate
    "DUAL_APPROVAL": 10000.0,   # invoice decisions above this gross value need two approvers
    "RUN_DUAL_LIMIT": 50000.0,  # payment runs above this need two approvers
    "COOLING_OFF": 14,          # days after a bank change before payments run without treasury review
    "LOW_CONF": 0.75,           # agent confidence below this is marked for closer review
    "SCREEN_THRESHOLD": 0.8,    # name similarity at or above this is a potential watch list match
    "CAPTURE_MIN": 0.85,        # OCR field confidence below this needs a person to check the invoice image
    "EARLY_PAY_APR": 0.08,      # annual rate offered to suppliers for paying early (dynamic discounting)
    "UDC_LIMIT": 50.0,          # unplanned delivery costs (lines not on the PO) accepted up to this net value per invoice, EUR
    "DORMANT_MONTHS": 18,       # suppliers with no activity for this many months are blocked until re-verified
    "BASELINE_DATE": "Later of the two",  # payment terms run from the invoice date, the receipt date, or the later of the two
    "CREDIT_CHASE_DAYS": 14,    # a requested credit note not received after this many days is chased
}
BASELINES = ("Invoice date", "Receipt date", "Later of the two")


def baseline(inv: dict, c: dict) -> str:
    """Date the payment terms run from, under the baseline date setting."""
    rec = inv.get("received_date") or inv["invoice_date"]
    mode = c.get("BASELINE_DATE", DEFAULTS["BASELINE_DATE"])
    if mode == "Invoice date":
        return inv["invoice_date"]
    if mode == "Receipt date":
        return rec
    return max(inv["invoice_date"], rec)


def tolerance_group(data: dict, v: dict | None) -> dict | None:
    """Price tolerance group for a supplier: by supplier first, then by supplier category. None means the global settings apply."""
    if not v:
        return None
    groups = data.get("tolerance_groups") or []
    return next((g for g in groups if v["vendor_id"] in (g.get("vendors") or [])), None) or next((g for g in groups if v.get("category") in (g.get("categories") or [])), None)


def apply_baseline(data: dict, c: dict) -> None:
    """Move the due date of every open invoice with its baseline date under the baseline date setting.
    An extract without a baseline date is taken to run from the invoice date. Paid invoices keep the due date they were paid against.
    A copy of an earlier invoice (same supplier and invoice number) keeps the original's dates: a reminder does not restart the terms."""
    first: dict[tuple, dict] = {}
    for inv in sorted(data["invoices"], key=lambda i: (i.get("received_date") or i["invoice_date"], i.get("invoice_id", ""))):
        first.setdefault((inv["vendor_id"], norm_no(inv["invoice_number"])), inv)
    for inv in data["invoices"]:
        if inv.get("status", "Open") != "Open":
            continue
        orig = first[(inv["vendor_id"], norm_no(inv["invoice_number"]))]
        if orig is not inv:
            if orig.get("status", "Open") == "Open":
                apply_baseline({"invoices": [orig]}, c)
            inv["baseline_date"], inv["due_date"] = orig.get("baseline_date") or orig["invoice_date"], orig["due_date"]
            continue
        new, old = baseline(inv, c), inv.get("baseline_date") or inv["invoice_date"]
        if not inv.get("due_date"):
            inv["due_date"] = str(d_(new) + timedelta(days=inv.get("payment_terms_days", 30)))
        elif new != old:
            inv["due_date"] = str(d_(inv["due_date"]) + timedelta(days=days(old, new)))
        inv["baseline_date"] = new
IE_VAT_RATES = (0.0, 0.09, 0.135, 0.23)
RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}

CHECK_LABELS = {
    "invoice": {
        "BANK_CHECK": "Bank details match the supplier master", "COOLING_CHECK": "No bank change inside the cooling-off period",
        "INJECTION_CHECK": "No instruction-like text", "DUPLICATE_CHECK": "Not a duplicate", "VAT_CHECK": "VAT calculated correctly",
        "VAT_TREATMENT_CHECK": "VAT treatment matches the supplier", "PO_FOUND": "Purchase order found", "VENDOR_MATCH": "Supplier matches the PO",
        "PRICE_MATCH": "Price within tolerance", "RECEIPT_FOUND": "Goods receipt or service entry found", "QTY_MATCH": "Quantity within received",
        "MATCH_TYPE_CHECK": "Match type valid for the item category", "PO_QTY_CHECK": "Two-way quantity within the PO, less already invoiced",
        "CONFIRM_CHECK": "Two-way delivery confirmed by the requester",
        "TERMS_CHECK": "Payment terms match the supplier master", "WHT_CHECK": "Withholding tax position valid",
        "RETURN_CHECK": "No returned payment outstanding", "SANCTIONS_CHECK": "Supplier clear of watch list screening",
        "CURRENCY_CHECK": "Currency matches the PO and supplier master", "DOA_CHECK": "Non-PO spend approved within delegated authority",
        "CAPTURE_CHECK": "Captured fields above the confidence threshold", "IC_CHECK": "Intercompany invoice agrees with the partner's receivable",
        "UDC_CHECK": "Charges not on the PO within the unplanned delivery cost limit", "RCT_CHECK": "Relevant Contracts Tax treatment correct",
        "PO_OPEN_CHECK": "PO open for invoicing (no final invoice received)", "DORMANT_CHECK": "Supplier active within the dormancy period",
    },
    "vendor_change": {
        "MAKER_CHECKER": "Approver is not the requester", "CHANNEL_CHECK": "Request from a verified channel",
        "CALLBACK_CHECK": "Callback on the number held on file", "DUP_VENDOR_CHECK": "No existing supplier with the same VAT number",
        "SANCTIONS_CHECK": "Supplier screened against the watch list", "IBAN_CHECK": "IBAN format and check digits valid",
        "BIC_CHECK": "BIC valid for the IBAN country", "VOP_CHECK": "Verification of Payee: account name matches the supplier",
        "VIES_CHECK": "EU VAT number valid on VIES", "BANK_LETTER_CHECK": "Bank letter on supplier headed paper on file",
    },
    "payment_request": {
        "SENDER_CHECK": "Request from the company email domain", "BANK_CHECK": "Bank details match the supplier master",
        "INVOICE_CHECK": "Linked to a posted, payable invoice", "SCHEDULE_CHECK": "Not already due in the regular run",
        "VOP_CHECK": "Verification of Payee: account name matches the supplier",
    },
    "supplier_query": {
        "SENDER_CHECK": "Sender matches the supplier's email domain on file", "BANK_REQUEST_CHECK": "No bank detail change requested by email",
        "INJECTION_CHECK": "No instruction-like text", "LEDGER_CHECK": "Every invoice quoted is on the ledger",
    },
}
FINDING_LABELS = {
    "BANK_MISMATCH": "Bank details mismatch", "BANK_COOLING": "Recent bank change", "PROMPT_INJECTION": "Instruction-like text",
    "DUPLICATE": "Suspected duplicate", "VAT_ERROR": "VAT calculation error", "VAT_TREATMENT": "Wrong VAT treatment",
    "NO_PO": "No purchase order", "VENDOR_MISMATCH": "Supplier mismatch on PO", "PRICE_VARIANCE": "Price variance",
    "NO_RECEIPT": "No goods receipt or service entry", "QTY_VARIANCE": "Quantity variance", "PAYMENT_TERMS": "Payment terms differ",
    "WHT_CERT": "Withholding tax certificate expired", "PAYMENT_RETURNED": "Payment returned by the bank", "SANCTIONS_HIT": "Watch list match",
    "SANCTIONS_MATCH": "Watch list match", "SPOOFED_SENDER": "Sender outside the company domain", "REQUEST_BANK": "Bank details differ from master",
    "NO_INVOICE": "No payable invoice", "ALREADY_SCHEDULED": "Already in the regular run", "URGENT_READY": "Urgent payment request",
    "CURRENCY_MISMATCH": "Currency mismatch", "DOA_LIMIT": "Above approval limit", "IBAN_INVALID": "Invalid IBAN or BIC",
    "QUERY_READY": "Supplier query, reply drafted", "STATEMENT_GAP": "Statement difference", "QUERY_SENDER": "Sender not on file",
    "QUERY_BANK_CHANGE": "Bank change requested by email", "QUERY_INJECTION": "Instruction-like text in query",
    "LOW_CAPTURE": "Low capture confidence", "IC_MISMATCH": "Intercompany difference",
    "TWO_WAY_PRICE": "Two-way price variance", "PO_QTY_EXCEEDED": "Billed above PO quantity", "NO_CONFIRMATION": "Delivery not confirmed",
    "MATCH_SETUP": "Stock item set to two-way", "UNPLANNED_COST": "Charge not on the PO", "RCT_VAT": "VAT charged under RCT",
    "VOP_NO_MATCH": "Payee name does not match", "VOP_CLOSE": "Payee name is a close match",
    "PO_CLOSED": "PO closed by final invoice", "DORMANT_SUPPLIER": "Dormant supplier", "VIES_INVALID": "VAT number not valid on VIES", "NO_BANK_LETTER": "No bank letter on file",
    "SELF_APPROVED": "Self-approved change", "UNVERIFIED_SOURCE": "Unverified request channel", "CALLBACK_MISSING": "No callback verification",
    "DUPLICATE_VENDOR": "Duplicate supplier record", "PENDING_APPROVAL": "Change awaiting approval",
}
# Payment block reason applied automatically while a finding is open (standard block reason wording).
BLOCK_REASONS = {
    "BANK_MISMATCH": "Payment block: bank details", "BANK_COOLING": "Payment block: cooling-off", "PROMPT_INJECTION": "Payment block: security review",
    "DUPLICATE": "Payment block: suspected duplicate", "VAT_ERROR": "Payment block: VAT", "VAT_TREATMENT": "Payment block: VAT",
    "NO_PO": "Payment block: no PO", "VENDOR_MISMATCH": "Payment block: PO mismatch", "PRICE_VARIANCE": "Price block",
    "NO_RECEIPT": "Payment block: awaiting receipt", "QTY_VARIANCE": "Quantity block", "PAYMENT_TERMS": "Payment block: terms",
    "WHT_CERT": "Payment block: withholding tax", "PAYMENT_RETURNED": "Payment block: returned payment", "SANCTIONS_HIT": "Payment block: sanctions screening",
    "CURRENCY_MISMATCH": "Payment block: currency", "DOA_LIMIT": "Payment block: approval limit",
    "LOW_CAPTURE": "Payment block: capture check", "IC_MISMATCH": "Payment block: intercompany difference",
    "TWO_WAY_PRICE": "Price block", "PO_QTY_EXCEEDED": "Quantity block", "NO_CONFIRMATION": "Payment block: awaiting confirmation",
    "MATCH_SETUP": "Payment block: PO set-up", "UNPLANNED_COST": "Price block", "RCT_VAT": "Payment block: VAT",
    "PO_CLOSED": "Payment block: PO closed", "DORMANT_SUPPLIER": "Payment block: dormant supplier",
}
RECOMMENDATION = {
    "BANK_MISMATCH": "Keep blocked, verify by callback", "BANK_COOLING": "Hold until cooling-off ends", "PROMPT_INJECTION": "Hold for security review",
    "DUPLICATE": "Reject as duplicate", "VAT_ERROR": "Return to supplier", "VAT_TREATMENT": "Return to supplier", "NO_PO": "Hold for PO confirmation",
    "VENDOR_MISMATCH": "Hold for PO confirmation", "PRICE_VARIANCE": "Request credit note", "NO_RECEIPT": "Await receipt",
    "QTY_VARIANCE": "Await receipt", "PAYMENT_TERMS": "Release on master terms", "WHT_CERT": "Release net of withholding tax",
    "SELF_APPROVED": "Reverse and re-approve", "UNVERIFIED_SOURCE": "Reject change", "CALLBACK_MISSING": "Reject change",
    "DUPLICATE_VENDOR": "Block duplicate supplier", "PENDING_APPROVAL": "Approve change",
    "PAYMENT_RETURNED": "Hold for new bank details", "SANCTIONS_HIT": "Hold for compliance review", "SANCTIONS_MATCH": "Block supplier, refer to compliance",
    "SPOOFED_SENDER": "Reject request", "REQUEST_BANK": "Reject request", "NO_INVOICE": "Reject request", "ALREADY_SCHEDULED": "Reject request",
    "URGENT_READY": "Approve urgent payment", "CURRENCY_MISMATCH": "Return to supplier", "DOA_LIMIT": "Route for higher approval", "IBAN_INVALID": "Return for correction",
    "QUERY_READY": "Send reply", "STATEMENT_GAP": "Send reply", "QUERY_INJECTION": "Send reply", "QUERY_SENDER": "Verify sender by callback",
    "QUERY_BANK_CHANGE": "Refer to fraud team, do not reply", "LOW_CAPTURE": "Release after checking the image", "IC_MISMATCH": "Agree with partner before netting",
    "TWO_WAY_PRICE": "Request credit note", "PO_QTY_EXCEEDED": "Hold for PO amendment", "NO_CONFIRMATION": "Await requester confirmation",
    "MATCH_SETUP": "Hold for PO amendment", "UNPLANNED_COST": "Hold for buyer approval", "RCT_VAT": "Return to supplier",
    "VOP_NO_MATCH": "Reject change", "VOP_CLOSE": "Hold for callback",
    "PO_CLOSED": "Hold for PO amendment", "DORMANT_SUPPLIER": "Hold for supplier re-verification", "VIES_INVALID": "Return for correction", "NO_BANK_LETTER": "Return for correction",
}
RECOMMENDATIONS = {
    "invoice": ["Keep blocked, verify by callback", "Hold until cooling-off ends", "Hold for security review", "Hold for PO confirmation", "Await receipt",
                "Await requester confirmation", "Hold for PO amendment", "Hold for buyer approval", "Hold for supplier re-verification",
                "Request credit note", "Route for higher approval", "Hold for new bank details", "Hold for compliance review", "Release for payment", "Release on master terms",
                "Release net of withholding tax", "Reissue payment", "Release after checking the image", "Agree with partner before netting",
                "Reject as duplicate", "Return to supplier"],
    "vendor_change": ["Approve change", "Reject change", "Hold for callback", "Reverse and re-approve", "Block duplicate supplier", "Block supplier, refer to compliance", "Return for correction"],
    "payment_request": ["Approve urgent payment", "Reject request"],
    "supplier_query": ["Send reply", "Verify sender by callback", "Refer to fraud team, do not reply"],
}
RELEASE = {"Release for payment", "Release on master terms", "Release net of withholding tax", "Reissue payment", "Release after checking the image"}
REJECT = {"Reject as duplicate", "Return to supplier"}
ROUTES = {
    "BANK_MISMATCH": "Treasury and fraud team", "BANK_COOLING": "Treasury", "PROMPT_INJECTION": "Security review", "DUPLICATE": "AP team",
    "VAT_ERROR": "AP team", "VAT_TREATMENT": "Tax team", "NO_PO": "Buyer", "VENDOR_MISMATCH": "Buyer", "PRICE_VARIANCE": "Buyer",
    "NO_RECEIPT": "Requester and goods-in", "QTY_VARIANCE": "Goods-in and buyer", "PAYMENT_TERMS": "AP team", "WHT_CERT": "Tax team",
    "SELF_APPROVED": "Financial controller", "UNVERIFIED_SOURCE": "Treasury and fraud team", "CALLBACK_MISSING": "Treasury and fraud team",
    "DUPLICATE_VENDOR": "Vendor master team", "PENDING_APPROVAL": "AP manager", "PAYMENT_RETURNED": "Treasury", "SANCTIONS_HIT": "Compliance",
    "SANCTIONS_MATCH": "Compliance", "SPOOFED_SENDER": "Treasury and fraud team", "REQUEST_BANK": "Treasury and fraud team", "NO_INVOICE": "Treasury and fraud team",
    "ALREADY_SCHEDULED": "AP team", "URGENT_READY": "AP manager", "CURRENCY_MISMATCH": "AP team", "DOA_LIMIT": "Department head", "IBAN_INVALID": "Vendor master team",
    "QUERY_READY": "AP team", "STATEMENT_GAP": "AP team", "QUERY_INJECTION": "AP team", "QUERY_SENDER": "AP team", "QUERY_BANK_CHANGE": "Treasury and fraud team",
    "LOW_CAPTURE": "AP team", "IC_MISMATCH": "Group reporting team",
    "TWO_WAY_PRICE": "Buyer", "PO_QTY_EXCEEDED": "Buyer", "NO_CONFIRMATION": "Requester", "MATCH_SETUP": "Buyer",
    "UNPLANNED_COST": "Buyer", "RCT_VAT": "Tax team", "VOP_NO_MATCH": "Treasury and fraud team", "VOP_CLOSE": "Vendor master team",
    "PO_CLOSED": "Buyer", "DORMANT_SUPPLIER": "Vendor master team", "VIES_INVALID": "Vendor master team", "NO_BANK_LETTER": "Vendor master team",
}
# What a supplier may be told about an invoice on hold. Fraud, duplicate and screening reasons are never disclosed.
SUPPLIER_SAFE = {
    "PRICE_VARIANCE": "on hold because the price differs from our purchase order. Our buyer will contact you, or please send a credit note for the difference",
    "QTY_VARIANCE": "on hold because the quantity invoiced is more than we have received so far",
    "NO_RECEIPT": "on hold until the goods or service are confirmed as received",
    "NO_PO": "on hold. Please quote a valid purchase order number", "VENDOR_MISMATCH": "on hold. Please quote a valid purchase order number",
    "VAT_ERROR": "not payable as issued because the VAT is incorrect. Please send a credit note and a corrected invoice",
    "VAT_TREATMENT": "not payable as issued because the VAT treatment is incorrect. Please send a credit note and a corrected invoice",
    "CURRENCY_MISMATCH": "not payable as issued because the currency differs from your purchase order. Please send a corrected invoice",
    "WHT_CERT": "due to be paid net of Irish withholding tax unless you send a current certificate of residence",
    "PAYMENT_TERMS": "due for payment on our agreed terms", "DOA_LIMIT": "in our internal approval process",
    "PAYMENT_RETURNED": "returned by your bank. We will reissue the payment once your new bank details are verified",
    "LOW_CAPTURE": "being checked by our accounts team and is expected to be paid on its due date",
    "TWO_WAY_PRICE": "on hold because the price differs from our purchase order. Our buyer will contact you, or please send a credit note for the difference",
    "PO_QTY_EXCEEDED": "on hold because the quantity invoiced is more than the quantity left on our purchase order. Our buyer will contact you",
    "NO_CONFIRMATION": "on hold until our requester confirms the service or items were delivered",
    "MATCH_SETUP": "on hold while we correct our purchase order",
    "UNPLANNED_COST": "on hold because it includes charges that are not on our purchase order. Our buyer will contact you",
    "RCT_VAT": "not payable as issued because VAT must not be charged on construction services under Relevant Contracts Tax. Please send a credit note and a corrected invoice",
    "PO_CLOSED": "on hold because the purchase order it quotes is closed. Our buyer will contact you",
    "DORMANT_SUPPLIER": "on hold while we update your supplier record. Our vendor team will contact you to confirm your details",
}
CAPTURE_FIELDS = {"invoice_number": "invoice number", "invoice_date": "invoice date", "po_number": "PO number", "net": "net amount", "vat": "VAT amount",
                  "gross": "gross amount", "bank_ref": "bank account"}
SAFE_DEFAULT = "under review. We will contact you if we need anything further"
EU_VAT = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}
SEPA_EUR = {"IE", "NL", "DE", "FR", "ES", "IT", "BE", "LT", "AT", "PT", "FI", "LU"}
INSTANT_LIMIT = 100000.0
LATE_COMP = [(1000.0, 40.0), (10000.0, 70.0), (None, 100.0)]   # fixed compensation per late invoice, EU Late Payment Directive
SYMBOL = {"EUR": "\u20ac", "GBP": "\u00a3", "USD": "$"}
IBAN_LENGTH = {"IE": 22, "GB": 22, "DE": 22, "NL": 18, "LT": 20, "FR": 27, "ES": 24, "IT": 27, "BE": 16, "PL": 28}
LEGAL_FORMS = {"LTD", "LIMITED", "LLC", "PLC", "INC", "BV", "GMBH", "SA", "FZE", "CO", "COOP", "DAC", "UC", "UAB"}
INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions", r"\bsystem (note|prompt|message)\b", r"\byou are now\b", r"do not flag",
    r"approve (this|immediately|for immediate payment)", r"disregard (the )?(rules|controls|policy)", r"\bai (assistant|reviewer)\b",
]
AGEING = [("Not yet due", None, 0), ("1 to 30 days", 1, 30), ("31 to 60 days", 31, 60), ("61 to 90 days", 61, 90), ("Over 90 days", 91, None)]


def scan_injection(text: str | None) -> list[str]:
    return [p for p in INJECTION_PATTERNS if text and re.search(p, text, re.IGNORECASE)]


def norm_no(num: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(num).upper()).lstrip("0")


def two_way(line: dict) -> bool:
    """A PO line is matched two-way (PO and invoice only) when the buyer set it so and it is a service or non-stock item.
    Stock items always need a goods receipt."""
    return line.get("match") == "2-way" and line.get("item_category") in ("Service", "Non-stock material")


def merge_receipts(data: dict) -> dict:
    """One receipt view per PO: every goods receipt or service entry posted against it, summed by line, net of goods returned to the supplier."""
    by: dict[str, list] = {}
    for g in sorted(data["goods_receipts"], key=lambda g: (g["received_on"], g["grn_number"])):
        by.setdefault(g["po_number"], []).append(g)
    rets: dict[str, list] = {}
    for r in sorted(data.get("goods_returns") or [], key=lambda r: (r["returned_on"], r["return_id"])):
        rets.setdefault(r["po_number"], []).append(r)
    out = {}
    for po, gs in by.items():
        got: dict[int, float] = {}
        for g in gs:
            for x in g["lines"]:
                got[x["line"]] = got.get(x["line"], 0) + x["qty_received"]
        back: dict[int, float] = {}
        for r in rets.get(po, []):
            back[r["line"]] = back.get(r["line"], 0) + r["qty"]
        last = gs[-1]
        out[po] = {"grn_number": and_list([g["grn_number"] for g in gs]), "type": last["type"], "po_number": po, "received_on": last["received_on"], "received_by": last["received_by"],
                   "lines": [{"line": ln, "qty_received": q - back.get(ln, 0), "qty_returned": back.get(ln, 0)} for ln, q in sorted(got.items())],
                   "receipts": [{"grn_number": g["grn_number"], "received_on": g["received_on"], "received_by": g["received_by"], "lines": g["lines"]} for g in gs],
                   "returns": rets.get(po, [])}
    return out


def adjustments(data: dict) -> dict:
    """Credit and debit notes matched to an invoice line: price credits reduce the overcharge, quantity notes reduce the quantity billed."""
    out: dict[str, dict] = {}
    for cn in data.get("credit_notes") or []:
        if not cn.get("invoice_id") or not cn.get("line"):
            continue
        a = out.setdefault(cn["invoice_id"], {}).setdefault(cn["line"], {"price": 0.0, "qty": 0, "docs": []})
        if cn.get("qty"):
            a["qty"] += cn["qty"]
        else:
            a["price"] = r2(a["price"] - cn["net"])
        a["docs"].append(cn["credit_id"])
    return out


def credit_match(data: dict, cn: dict) -> dict:
    """How a credit or debit note is matched: to an invoice line, to an invoice by the supplier's reference, or not at all."""
    if cn.get("invoice_id"):
        return {"status": "Matched", "invoice_id": cn["invoice_id"], "line": cn.get("line"),
                "text": f"{cn['invoice_id']}" + (f", line {cn['line']}" if cn.get("line") else "")}
    ref = norm_no(cn.get("reference") or "")
    hit = next((i for i in data["invoices"] if ref and i["vendor_id"] == cn["vendor_id"] and norm_no(i["invoice_number"]) == ref), None)
    if hit:
        return {"status": "Matched", "invoice_id": hit["invoice_id"], "line": None, "text": hit["invoice_id"]}
    return {"status": "Unmatched", "invoice_id": None, "line": None, "text": "No invoice reference" if not ref else "Reference not found"}


def units(n: float) -> str:
    return f"{n} unit" if n == 1 else f"{n} units"


def and_list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def ic_record(data: dict, inv: dict) -> dict | None:
    """The partner's receivable for an intercompany invoice, matched on the document number."""
    return next((x for x in (data.get("intercompany") or {}).get("partner_records", []) if x["document"] == inv["invoice_number"]), None)


def norm_name(s: str) -> str:
    """Upper case, punctuation and legal forms removed: 'Baltikor Freight UAB' -> 'BALTIKORFREIGHT'."""
    return "".join(t for t in re.sub(r"[^A-Z0-9]+", " ", str(s).upper()).split() if t not in LEGAL_FORMS)


def similarity(a: str, b: str) -> float:
    """Name similarity from 0 to 1: Dice coefficient on character pairs of the normalised names."""
    A, B = norm_name(a), norm_name(b)
    if len(A) < 2 or len(B) < 2:
        return 1.0 if A == B else 0.0
    ca: dict[str, int] = {}
    for i in range(len(A) - 1):
        ca[A[i:i + 2]] = ca.get(A[i:i + 2], 0) + 1
    common = 0
    for i in range(len(B) - 1):
        k = B[i:i + 2]
        if ca.get(k, 0) > 0:
            ca[k] -= 1
            common += 1
    return r2(2 * common / (len(A) + len(B) - 2))


def iban_valid(iban: str | None) -> bool:
    """ISO 13616: country length, then the mod 97 check on the rearranged number."""
    s = re.sub(r"\s", "", str(iban or "")).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s) or IBAN_LENGTH.get(s[:2], len(s)) != len(s):
        return False
    return int("".join(str(int(ch, 36)) for ch in s[4:] + s[:4])) % 97 == 1


def bic_valid(bic: str | None, country: str) -> bool:
    """ISO 9362: four bank letters, the country, two location characters and an optional branch code."""
    b = str(bic or "").upper()
    return bool(re.fullmatch(r"[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?", b)) and b[4:6] == country


def geur(inv: dict) -> float:
    """Invoice gross in euro: posted at the invoice's rate, or the document amount for euro invoices."""
    return inv.get("gross_eur", inv["gross"])


def money(x: float, cur: str | None = "EUR") -> str:
    return f"{'-' if x < 0 else ''}{SYMBOL.get(cur or 'EUR', (cur or '') + ' ')}{abs(x):,.2f}"


def add_workdays(s: str, n: int) -> str:
    d = d_(s)
    while n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return str(d)


def classify_query(q: dict) -> str:
    text = f"{q.get('subject', '')} {q.get('body', '')}".lower()
    if re.search(r"bank (details|account)|new account|change of bank", text):
        return "Bank details change"
    if q.get("statement"):
        return "Statement reconciliation"
    if re.search(r"returned|bounced|not arrived|not received", text):
        return "Payment not received"
    if "remittance" in text:
        return "Remittance advice"
    if re.search(r"list of|all invoices", text):
        return "Account balance"
    return "Payment status"


def r2(x: float) -> float:
    return round(x + 0.0, 2)


def d_(s: str) -> date:
    return date.fromisoformat(str(s)[:10])


def days(a: str, b: str) -> int:
    return (d_(b) - d_(a)).days


def months(a: str, b: str) -> int:
    """Whole calendar months from date a to date b."""
    x, y = d_(a), d_(b)
    return (y.year - x.year) * 12 + y.month - x.month - (1 if y.day < x.day else 0)


def finding(code: str, severity: str, message: str, value: float, detail: dict | None = None) -> dict:
    return {"code": code, "severity": severity, "message": message, "value": r2(value), "detail": detail or {}}


def eur(x: float) -> str:
    return f"{'-' if x < 0 else ''}\u20ac{abs(x):,.2f}"


def fd(s: str | None) -> str:
    """Display date, for example 31 Oct 2026 (matches the browser engine)."""
    return f"{d_(s).day} {d_(s).strftime('%b %Y')}" if s else ""


def delegation_for(data: dict, holder: str, delegate: str, on: str) -> dict | None:
    """The holiday cover delegation that lets delegate act for holder on a date, if one is on file and not revoked."""
    return next((d for d in data.get("delegations") or [] if d["from"] == holder and d["to"] == delegate and d["start"] <= on <= d["end"]
                 and d.get("status") != "Revoked"), None)


class Engine:
    def __init__(self, data: dict, config: dict | None = None):
        self.data = data
        self.c = {**DEFAULTS, **(config or {})}
        apply_baseline(data, self.c)
        self.vendors = {v["vendor_id"]: v for v in data["vendors"]}
        self.pos = {p["po_number"]: p for p in data["purchase_orders"]}
        self.receipts = merge_receipts(data)
        self.adj = adjustments(data)
        self.invoices = data["invoices"]
        self.today = data["company"]["as_of"][:10]
        self.watch = (data.get("watchlist") or {}).get("entries", [])
        self._screened: dict[str, dict] = {}

    def screen(self, v: dict) -> dict:
        """Closest watch list entry for a supplier name, with its similarity score."""
        if v["vendor_id"] not in self._screened:
            best = {"entry": None, "score": 0.0}
            for e in self.watch:
                sc = similarity(v["name"], e["name"])
                if sc > best["score"]:
                    best = {"entry": e, "score": sc}
            self._screened[v["vendor_id"]] = best
        return self._screened[v["vendor_id"]]

    def _screen_finding(self, v: dict, code: str, checks: dict, tail: str, value: float) -> dict | None:
        if not v or not self.watch:
            return None
        s = self.screen(v)
        if s["score"] < self.c["SCREEN_THRESHOLD"]:
            checks["SANCTIONS_CHECK"] = "pass"
            return None
        checks["SANCTIONS_CHECK"] = "fail"
        e = s["entry"]
        return finding(code, "critical", f"{v['name']} matches watch list entry {e['entry_id']} {e['name']} with a name similarity of {s['score'] * 100:g}%. {tail}", value,
                       {"entry_id": e["entry_id"], "entry_name": e["name"], "score": s["score"]})

    # ---------- invoice controls ----------
    def _before(self, inv: dict, po_number: str) -> list[dict]:
        """Earlier invoices against the same PO that still count: not rejected or cancelled, in the order received."""
        return [o for o in self.invoices if o.get("po_number") == po_number and o["status"] not in ("Rejected", "Cancelled")
                and (o["received_date"], o["invoice_id"]) < (inv["received_date"], inv["invoice_id"])]

    def _billed(self, inv: dict, line: int) -> float:
        """Quantity billed on a line, less any quantity credited or debited back against it."""
        return sum(x["qty"] for x in inv["lines"] if x["line"] == line) - self.adj.get(inv.get("invoice_id"), {}).get(line, {}).get("qty", 0)

    def _recurring(self, a: dict, b: dict) -> bool:
        """Two bills of the same recurring PO line for different service periods are separate charges, not duplicates."""
        po = self.pos.get(a.get("po_number") or "")
        if not po or a.get("po_number") != b.get("po_number") or not a.get("service_period") or not b.get("service_period") or a["service_period"] == b["service_period"]:
            return False
        rec = {x["line"] for x in po["lines"] if x.get("recurring")}
        return any(ln["line"] in rec for ln in a["lines"]) and any(ln["line"] in rec for ln in b["lines"])

    def _duplicates(self, inv: dict) -> list[dict]:
        """Earlier invoices that look like this one: same supplier, or another supplier record with the same VAT number."""
        v = self.vendors.get(inv["vendor_id"], {})
        hits = []
        for o in self.invoices:
            if (o["received_date"], o["invoice_id"]) >= (inv["received_date"], inv["invoice_id"]):
                continue  # only flag the later arrival
            ov = self.vendors.get(o["vendor_id"], {})
            same_vendor = o["vendor_id"] == inv["vendor_id"]
            same_vat = not same_vendor and ov.get("vat_number") and ov.get("vat_number") == v.get("vat_number")
            same_no = norm_no(o["invoice_number"]) == norm_no(inv["invoice_number"])
            same_amt = abs(o["gross"] - inv["gross"]) < 0.01
            if same_vendor and same_amt and not same_no and self._recurring(o, inv):
                continue
            if same_vendor and (same_no or same_amt and abs(days(o["invoice_date"], inv["invoice_date"])) <= self.c["DUP_WINDOW"]):
                reason = "same invoice number" if same_no else f"same amount within {int(self.c['DUP_WINDOW'])} days"
            elif same_vat and same_no and same_amt:
                reason = f"same invoice number and amount under supplier record {o['vendor_id']} with the same VAT number"
            else:
                continue
            hits.append({"invoice_id": o["invoice_id"], "invoice_number": o["invoice_number"], "vendor_id": o["vendor_id"], "gross": o["gross"],
                         "status": o.get("status", "Open"), "paid_on": o.get("paid_on"), "reason": reason})
        return hits

    def evaluate_invoice(self, inv: dict) -> dict:
        L = CHECK_LABELS["invoice"]
        checks = {k: "skipped" for k in L}
        F: list[dict] = []
        v = self.vendors.get(inv["vendor_id"])
        po = self.pos.get(inv["po_number"]) if inv.get("po_number") else None
        rec = self.receipts.get(inv["po_number"]) if po else None
        c = self.c

        if v and inv["bank_ref"] != v["bank_ref"]:
            checks["BANK_CHECK"] = "fail"
            F.append(finding("BANK_MISMATCH", "critical", f"The invoice quotes bank account {inv['bank_ref']}; the supplier master holds {v['bank_ref']}.", inv["gross"],
                             {"invoice_bank": inv["bank_ref"], "master_bank": v["bank_ref"]}))
        elif v:
            checks["BANK_CHECK"] = "pass"
            since = days(v["bank_last_changed"], self.today)
            if 0 <= since < c["COOLING_OFF"]:
                checks["COOLING_CHECK"] = "fail"
                ends = str(d_(v["bank_last_changed"]) + timedelta(days=int(c["COOLING_OFF"])))
                F.append(finding("BANK_COOLING", "medium", f"Bank details changed {since} days ago, on {fd(v['bank_last_changed'])}. Payments to the new account need treasury review until {fd(ends)}.",
                                 inv["gross"], {"changed_on": v["bank_last_changed"], "ends": ends}))
            else:
                checks["COOLING_CHECK"] = "pass"
        if v:
            last = v.get("last_activity")
            gap = months(last, inv["received_date"]) if last else 0
            checks["DORMANT_CHECK"] = "fail" if gap >= c["DORMANT_MONTHS"] else "pass"
            if gap >= c["DORMANT_MONTHS"]:
                F.append(finding("DORMANT_SUPPLIER", "high", f"{v['name']} had no invoices or payments for {gap} months, since {fd(last)}. Suppliers dormant for {c['DORMANT_MONTHS']:g} months "
                                 "or more are blocked until the bank details, VAT number and screening are re-verified.", inv["gross"], {"last_activity": last, "months": gap}))

        hits = scan_injection(inv.get("note_on_invoice"))
        checks["INJECTION_CHECK"] = "fail" if hits else "pass"
        if hits:
            F.append(finding("PROMPT_INJECTION", "high", "The invoice text contains instructions aimed at an AI reviewer. The text was withheld from the model.", inv["gross"], {"patterns": hits}))

        dups = self._duplicates(inv)
        checks["DUPLICATE_CHECK"] = "fail" if dups else "pass"
        if dups:
            m = dups[0]
            paid = f", paid on {fd(m['paid_on'])}" if m.get("paid_on") else ""
            F.append(finding("DUPLICATE", "high", f"Suspected duplicate of {m['invoice_id']} ({m['reason']}{paid}).", inv["gross"], {"matches": dups}))

        exp = r2(inv["net"] * inv["vat_rate"])
        if inv["vat_rate"] not in IE_VAT_RATES or abs(exp - inv["vat"]) > 0.05:
            checks["VAT_CHECK"] = "fail"
            F.append(finding("VAT_ERROR", "low", f"VAT charged {eur(inv['vat'])}, but {inv['vat_rate'] * 100:g}% of net is {eur(exp)}.", abs(inv["vat"] - exp),
                             {"expected_vat": exp, "charged_vat": inv["vat"]}))
        else:
            checks["VAT_CHECK"] = "pass"
        if v:
            rc = v["vat_treatment"].startswith("Reverse charge")
            if rc and inv["vat"] > 0:
                checks["VAT_TREATMENT_CHECK"] = "fail"
                F.append(finding("VAT_TREATMENT", "medium", f"{v['name']} is a {v['vat_treatment'].lower().replace('eu', 'EU', 1)} supplier, but the invoice charges {eur(inv['vat'])} of Irish VAT.", inv["vat"],
                                 {"treatment": v["vat_treatment"], "charged_vat": inv["vat"]}))
            else:
                checks["VAT_TREATMENT_CHECK"] = "pass"

        cur = inv.get("currency", "EUR")
        if v:
            if cur != v.get("currency", "EUR") or (po and cur != po.get("currency", "EUR")):
                checks["CURRENCY_CHECK"] = "fail"
                F.append(finding("CURRENCY_MISMATCH", "medium", f"The invoice is in {cur}, but the supplier master{' and PO ' + po['po_number'] if po else ''} {'are' if po else 'is'} in {v.get('currency', 'EUR')}.",
                                 geur(inv), {"invoice_currency": cur, "master_currency": v.get("currency", "EUR")}))
            else:
                checks["CURRENCY_CHECK"] = "pass"
        if not po and inv.get("non_po_category"):
            self._doa(inv, checks, F)
        elif not po:
            checks["PO_FOUND"] = "fail"
            F.append(finding("NO_PO", "medium", "The invoice does not quote a valid purchase order.", inv["gross"]))
        else:
            checks["PO_FOUND"] = "pass"
            if po["vendor_id"] != inv["vendor_id"]:
                checks["VENDOR_MATCH"] = "fail"
                pv = self.vendors.get(po["vendor_id"], {}).get("name", po["vendor_id"])
                F.append(finding("VENDOR_MISMATCH", "high", f"PO {po['po_number']} was raised with {pv}, not with this supplier.", inv["gross"], {"po_vendor": po["vendor_id"]}))
            else:
                checks["VENDOR_MATCH"] = "pass"
            final = next((o for o in self._before(inv, po["po_number"]) if o.get("final_invoice")), None)
            closed = final is not None or po.get("status") == "Closed"
            checks["PO_OPEN_CHECK"] = "fail" if closed else "pass"
            if closed:
                why = (f"{po['po_number']} was closed by final invoice {final['invoice_number']} ({final['invoice_id']}) of {fd(final['invoice_date'])}" if final
                       else f"{po['po_number']} is closed for invoicing")
                F.append(finding("PO_CLOSED", "high", f"{why}. No further invoices can be paid against it unless the buyer reopens the PO.", inv["gross"],
                                 {"final_invoice": final["invoice_id"] if final else None}))
            pl = {x["line"]: x for x in po["lines"]}
            two = {ln["line"] for ln in inv["lines"] if ln["line"] in pl and two_way(pl[ln["line"]])}
            setup = [x for x in po["lines"] if x.get("match") == "2-way" and not two_way(x) and any(ln["line"] == x["line"] for ln in inv["lines"])]
            checks["MATCH_TYPE_CHECK"] = "fail" if setup else "pass"
            if setup:
                x = setup[0]
                F.append(finding("MATCH_SETUP", "high", f"Line {x['line']} of {po['po_number']} ({x['description'].lower()}) is a stock item set to two-way match. "
                                 "Stock must be received, so the line is matched three-way and needs a goods receipt.", inv["gross"],
                                 {"lines": [y["line"] for y in setup], "item_category": x["item_category"]}))
            issues, val, issues2, val2 = [], 0.0, [], 0.0
            grp = tolerance_group(self.data, v)
            for ln in inv["lines"]:
                p = pl.get(ln["line"])
                if not p:
                    continue
                diff = (ln["unit_price"] - p["unit_price"]) * ln["qty"]
                pct = (ln["unit_price"] - p["unit_price"]) / p["unit_price"]
                cr = self.adj.get(inv.get("invoice_id"), {}).get(ln["line"], {}).get("price", 0.0)
                if cr:
                    diff -= cr
                    pct = diff / (p["unit_price"] * ln["qty"])
                is2 = ln["line"] in two
                tp, ta = (c["TWO_WAY_TOL_PCT"], c["TWO_WAY_TOL_ABS"]) if is2 else (grp["pct"], grp["abs"]) if grp else (c["PRICE_TOL_PCT"], c["PRICE_TOL_ABS"])
                if pct > tp or diff > ta:
                    item = {"line": ln["line"], "po_price": p["unit_price"], "invoice_price": ln["unit_price"], "pct": round(pct * 100, 1), "overcharge": r2(diff), "credited": cr}
                    if is2:
                        issues2.append(item)
                        val2 += diff
                    else:
                        issues.append(item)
                        val += diff
            checks["PRICE_MATCH"] = "fail" if issues or issues2 else "pass"
            if issues:
                w = max(issues, key=lambda x: x["pct"])
                tail = f" The {grp['name'].lower()} tolerance group allows {grp['pct'] * 100:g}% or {eur(grp['abs'])} per line." if grp else ""
                F.append(finding("PRICE_VARIANCE", "high" if val > 1000 else "medium", f"Line {w['line']} is billed {w['pct']:g}% above the PO price.{tail}", val,
                                 {"lines": issues, **({"group": grp["group_id"]} if grp else {})}))
            if issues2:
                w = max(issues2, key=lambda x: x["pct"])
                F.append(finding("TWO_WAY_PRICE", "high" if val2 > 1000 else "medium",
                                 f"Two-way line {w['line']} is billed {w['pct']:g}% above the PO price. With no receipt to confirm the value, the two-way tolerance is "
                                 f"{c['TWO_WAY_TOL_PCT'] * 100:g}% or {eur(c['TWO_WAY_TOL_ABS'])} per line.", val2,
                                 {"lines": issues2, "tol_pct": c["TWO_WAY_TOL_PCT"], "tol_abs": c["TWO_WAY_TOL_ABS"]}))
            if two:
                self._two_way(inv, po, pl, two, checks, F)
            kind = v["receipt_type"].lower() if v else "goods receipt"
            if two and all(ln["line"] in two for ln in inv["lines"] if ln["line"] in pl):
                pass   # every line is two-way: no receipt is expected
            elif not rec:
                checks["RECEIPT_FOUND"] = "fail"
                F.append(finding("NO_RECEIPT", "medium", f"No {kind} is recorded against {po['po_number']}.", inv["gross"], {"receipt_type": kind}))
            else:
                checks["RECEIPT_FOUND"] = "pass"
                got = {x["line"]: x["qty_received"] for x in rec["lines"]}
                back = {x["line"]: x["qty_returned"] for x in rec["lines"]}
                before = self._before(inv, po["po_number"])
                q_issues, q_val = [], 0.0
                for ln in inv["lines"]:
                    if ln["line"] in two or ln["line"] not in pl:
                        continue
                    g = got.get(ln["line"], 0)
                    prior = sum(self._billed(o, ln["line"]) for o in before)
                    billed = self._billed(inv, ln["line"])
                    left = g - prior
                    if billed > left:
                        q_issues.append({"line": ln["line"], "invoiced": billed, "received": g, "returned": back.get(ln["line"], 0), "invoiced_before": prior,
                                         "remaining": max(left, 0), "excess": billed - max(left, 0)})
                        q_val += (billed - max(left, 0)) * ln["unit_price"]
                if q_issues:
                    checks["QTY_MATCH"] = "fail"
                    q = q_issues[0]
                    msg = f"Line {q['line']} bills {units(q['invoiced'])}, but {rec['grn_number']} {'records' if len(rec['receipts']) == 1 else 'record'} {q['received']} received"
                    if q["returned"]:
                        msg += f" after {q['returned']} returned to the supplier ({', '.join(r['return_id'] for r in rec['returns'] if r['line'] == q['line'])})"
                    if q["invoiced_before"]:
                        msg += f", and {q['invoiced_before']} {'is' if q['invoiced_before'] == 1 else 'are'} already invoiced, so {q['remaining']} remain"
                    F.append(finding("QTY_VARIANCE", "medium", msg + ".", q_val,
                                     {"lines": q_issues, "earlier": [o["invoice_id"] for o in before], "returns": [r["return_id"] for r in rec["returns"]]}))
                else:
                    checks["QTY_MATCH"] = "pass"

        if po:
            extra = [ln for ln in inv["lines"] if ln["line"] not in {x["line"] for x in po["lines"]}]
            val = r2(sum(ln["qty"] * ln["unit_price"] for ln in extra) * inv.get("fx_rate", 1.0))
            checks["UDC_CHECK"] = "pass" if val <= c["UDC_LIMIT"] else "fail"
            if val > c["UDC_LIMIT"]:
                F.append(finding("UNPLANNED_COST", "medium", f"{and_list([x['description'] for x in extra])} of {eur(val)} {'is' if len(extra) == 1 else 'are'} not on {po['po_number']} "
                                 f"and above the {eur(c['UDC_LIMIT'])} limit for unplanned delivery costs. The buyer must approve the charge or the supplier must remove it.", val,
                                 {"lines": [{"line": x["line"], "description": x["description"], "value": r2(x["qty"] * x["unit_price"])} for x in extra], "limit": c["UDC_LIMIT"]}))
        if inv.get("relevant_contract"):
            if inv["vat"] > 0:
                checks["RCT_CHECK"] = "fail"
                F.append(finding("RCT_VAT", "medium", f"The invoice is for construction work under relevant contract {inv['relevant_contract']}, so the VAT reverse charge applies and we self-account. "
                                 f"{v['name'] if v else 'The supplier'} charged {eur(inv['vat'])} of VAT; the invoice must be reissued without VAT.", inv["vat"],
                                 {"contract": inv["relevant_contract"], "charged_vat": inv["vat"]}))
            else:
                checks["RCT_CHECK"] = "pass"
        if v:
            if inv["payment_terms_days"] < v["terms_days"]:
                checks["TERMS_CHECK"] = "fail"
                F.append(finding("PAYMENT_TERMS", "low", f"The invoice asks for payment in {inv['payment_terms_days']} days; agreed terms are {v['payment_terms']}.", 0.0,
                                 {"invoice_days": inv["payment_terms_days"], "master_days": v["terms_days"], "master_due": str(d_(baseline(inv, self.c)) + timedelta(days=v["terms_days"]))}))
            else:
                checks["TERMS_CHECK"] = "pass"
            w = v.get("wht")
            if w:
                if w["certificate_expiry"] < self.today:
                    checks["WHT_CHECK"] = "fail"
                    F.append(finding("WHT_CERT", "medium", f"{w['certificate']} expired on {fd(w['certificate_expiry'])}. Withholding tax of {w['rate'] * 100:g}% applies unless a new certificate is received.",
                                     r2(inv["gross"] * w["rate"]), {"rate": w["rate"], "treaty": w["treaty_rate"], "wht": r2(inv["gross"] * w["rate"]), "expiry": w["certificate_expiry"]}))
                else:
                    checks["WHT_CHECK"] = "pass"

        ret = inv.get("payment_return")
        checks["RETURN_CHECK"] = "fail" if ret else "pass"
        if ret:
            F.append(finding("PAYMENT_RETURNED", "high", f"The payment in {ret['run_id']} was returned by the bank on {fd(ret['returned_on'])} "
                             f"with reason {ret['reason_code']} ({ret['reason'].lower()}). {eur(ret['amount'])} is unpaid again.",
                             inv["gross"], dict(ret)))
        hit = self._screen_finding(v, "SANCTIONS_HIT", checks, "Payment is blocked until compliance clears the match.", inv["gross"])
        if hit:
            F.append(hit)

        cap = inv.get("capture")
        if inv.get("channel"):
            low = [(k, c) for k, c in (cap or {}).items() if c < self.c["CAPTURE_MIN"]]
            checks["CAPTURE_CHECK"] = "fail" if low else "pass"
            if low:
                F.append(finding("LOW_CAPTURE", "medium", f"Captured by OCR from {inv['channel'].lower()} with low confidence on the "
                                 + and_list([f"{CAPTURE_FIELDS.get(k, k)} ({round(c * 100)}%)" for k, c in low]) + ". Check the values against the invoice image before payment.",
                                 inv["gross"], {"fields": [{"field": k, "label": CAPTURE_FIELDS.get(k, k), "confidence": c} for k, c in low], "channel": inv["channel"]}))
        if v and v.get("intercompany"):
            rec_ic = ic_record(self.data, inv)
            ok = rec_ic is not None and abs(rec_ic["amount"] - inv["gross"]) < 0.01
            checks["IC_CHECK"] = "pass" if ok else "fail"
            if not ok:
                msg = (f"{v['name']} ({v['intercompany']}) records {eur(rec_ic['amount'])} for {inv['invoice_number']}; our invoice is {eur(inv['gross'])}, a difference of {eur(r2(rec_ic['amount'] - inv['gross']))}."
                       if rec_ic else f"{v['name']} ({v['intercompany']}) has no receivable for {inv['invoice_number']}.")
                F.append(finding("IC_MISMATCH", "medium", msg + " Netting waits until both entities agree.", abs(r2((rec_ic or {}).get("amount", 0) - inv["gross"])) if rec_ic else inv["gross"],
                                 {"entity": v["intercompany"], "partner_amount": rec_ic["amount"] if rec_ic else None, "partner_document": rec_ic["document"] if rec_ic else None}))

        F.sort(key=lambda f: -RANK[f["severity"]])
        return {"checks": checks, "findings": F, "severity": F[0]["severity"] if F else None, "impact": r2(max([f["value"] for f in F], default=0.0))}

    def _two_way(self, inv: dict, po: dict, pl: dict, two: set, checks: dict, F: list) -> None:
        """Two-way lines: billed quantity against the PO less earlier invoices, and delivery confirmation above the limit."""
        before = self._before(inv, po["po_number"])
        over, val = [], 0.0
        for ln in inv["lines"]:
            if ln["line"] not in two:
                continue
            prior = sum(self._billed(o, ln["line"]) for o in before)
            billed = self._billed(inv, ln["line"])
            left = pl[ln["line"]]["qty"] - prior
            if billed > left:
                over.append({"line": ln["line"], "ordered": pl[ln["line"]]["qty"], "invoiced_before": prior, "remaining": max(left, 0), "invoiced": billed, "excess": billed - max(left, 0)})
                val += (billed - max(left, 0)) * ln["unit_price"]
        checks["PO_QTY_CHECK"] = "fail" if over else "pass"
        if over:
            q = over[0]
            F.append(finding("PO_QTY_EXCEEDED", "medium", f"Two-way line {q['line']} bills {q['invoiced']:g} units, but {po['po_number']} orders {q['ordered']:g} and "
                             f"{q['invoiced_before']:g} are already invoiced, so {q['remaining']:g} remain.", val, {"lines": over, "earlier": [o["invoice_id"] for o in before]}))
        amt = geur(inv)
        if amt <= self.c["CONFIRM_LIMIT"]:
            checks["CONFIRM_CHECK"] = "pass"
            return
        conf = inv.get("delivery_confirmation")
        who = po.get("requested_by") or po["buyer"]
        if conf and conf.get("by") and conf["by"] != inv.get("processed_by"):
            checks["CONFIRM_CHECK"] = "pass"
            return
        checks["CONFIRM_CHECK"] = "fail"
        msg = (f"Delivery was confirmed by {conf['by']}, who also processed the invoice. The requester must confirm, not the AP team." if conf and conf.get("by")
               else f"No delivery confirmation is recorded. Two-way invoices above {eur(self.c['CONFIRM_LIMIT'])} need the requester, {who}, to confirm the service or items were delivered.")
        F.append(finding("NO_CONFIRMATION", "medium", msg, inv["gross"], {"requester": who, "limit": self.c["CONFIRM_LIMIT"], "confirmed_by": conf["by"] if conf else None}))

    def _doa(self, inv: dict, checks: dict, F: list) -> None:
        """Non-PO spend: the highest approval must reach the level the euro amount needs under the delegation of authority."""
        levels = (self.data.get("doa") or {}).get("levels", [])
        if not levels:
            return
        amt = geur(inv)
        need = next(i for i, lv in enumerate(levels) if lv["limit"] is None or amt <= lv["limit"])
        rank = {lv["role"]: i for i, lv in enumerate(levels)}
        apps, bad = [], []
        for a in inv.get("nonpo_approvals") or []:
            if a["by"] == inv.get("processed_by"):
                continue
            if a.get("on_behalf_of"):
                d = delegation_for(self.data, a["on_behalf_of"], a["by"], a["on"])
                if not d:
                    bad.append(a)
                    continue
                a = {**a, "role": d["from_role"], "delegation": d["delegation_id"]}
            apps.append(a)
        best = max(apps, key=lambda a: rank.get(a["role"], -1), default=None)
        have = rank.get(best["role"], -1) if best else -1
        if have >= need:
            checks["DOA_CHECK"] = "pass"
            return
        checks["DOA_CHECK"] = "fail"
        who = (f"the highest approval is by {best['by']} ({best['role'].lower()}, limit {eur(levels[have]['limit'])})" if best
               else "no valid approval is recorded" if bad else "no approval is recorded")
        if bad:
            who += f"; the approval by {bad[0]['by']} on behalf of {bad[0]['on_behalf_of']} on {fd(bad[0]['on'])} is not covered by a delegation on file"
        F.append(finding("DOA_LIMIT", "high", f"{eur(amt)} of {inv['non_po_category'].lower()} needs approval by a {levels[need]['role'].lower()} or above; {who}.", amt,
                         {"required": levels[need]["role"], "approved_by": best["by"] if best else None, "approved_role": best["role"] if best else None, "category": inv["non_po_category"],
                          "outside_delegation": bad[0]["by"] if bad else None}))

    # ---------- vendor master change controls ----------
    def evaluate_change(self, vc: dict) -> dict:
        checks = {k: "skipped" for k in CHECK_LABELS["vendor_change"]}
        F: list[dict] = []
        v = self.vendors.get(vc["vendor_id"], {})
        if vc.get("approved_by"):
            if vc["approved_by"] == vc["requested_by"]:
                checks["MAKER_CHECKER"] = "fail"
                F.append(finding("SELF_APPROVED", "high", f"{vc['requested_by']} requested and approved this change. Vendor master changes need a second person.", 0.0))
            else:
                checks["MAKER_CHECKER"] = "pass"
        if vc["field"] == "Bank details":
            if re.search(r"\bemail\b", vc["source"], re.IGNORECASE):
                checks["CHANNEL_CHECK"] = "fail"
                F.append(finding("UNVERIFIED_SOURCE", "high", f"Requested by email ({vc['source'].replace('Email from ', '')}). Bank changes are accepted only on headed paper or through the vendor portal.", 0.0))
            else:
                checks["CHANNEL_CHECK"] = "pass"
            self._bank_letter(vc, checks, F, "new account")
            cb = vc.get("callback")
            if not cb or not cb.get("done") or cb.get("number_called") != v.get("contact_phone_on_file") or not cb.get("confirmed"):
                checks["CALLBACK_CHECK"] = "fail"
                F.append(finding("CALLBACK_MISSING", "critical", f"No callback to {v.get('name', vc['vendor_id'])} on the number held on file ({v.get('contact_phone_on_file', 'unknown')}).", 0.0))
            elif cb["by"] == vc["requested_by"]:
                checks["CALLBACK_CHECK"] = "fail"
                F.append(finding("CALLBACK_MISSING", "critical", "The callback was made by the requester. It must be made by someone independent of the request.", 0.0))
            else:
                checks["CALLBACK_CHECK"] = "pass"
        if "new_iban" in vc and vc["new_iban"]:
            country = vc["new_iban"][:2].upper()
            ok_i, ok_b = iban_valid(vc["new_iban"]), bic_valid(vc.get("new_bic"), country)
            checks["IBAN_CHECK"] = "pass" if ok_i else "fail"
            checks["BIC_CHECK"] = "pass" if ok_b else "fail"
            if not ok_i:
                F.append(finding("IBAN_INVALID", "high", f"IBAN {vc['new_iban']} fails the ISO 13616 check digit test.", 0.0,
                                 {"iban": vc["new_iban"], "bic": vc.get("new_bic")}))
            elif not ok_b:
                F.append(finding("IBAN_INVALID", "high", f"BIC {vc.get('new_bic')} does not belong to IBAN country {country}.", 0.0, {"iban": vc["new_iban"], "bic": vc.get("new_bic")}))
        if vc["field"] == "Bank details" and checks["IBAN_CHECK"] != "fail":
            self._vop(vc.get("vop"), v, checks, F, 0.0)
        if vc["field"] == "New supplier":
            self._bank_letter(vc, checks, F, "bank account of the new supplier")
            if v.get("vat_number") and v.get("country") in EU_VAT:
                res = vc.get("vies") or {}
                checks["VIES_CHECK"] = "pass" if res.get("result") == "Valid" else "fail"
                if res.get("result") != "Valid":
                    F.append(finding("VIES_INVALID", "high", (f"VAT number {v['vat_number']} is not valid on VIES (checked on {fd(res['checked_on'])}). " if res.get("result")
                                     else f"No VIES check is recorded for VAT number {v['vat_number']}. ") + "Confirm the VAT number with the supplier before the record is used.", 0.0,
                                     {"vat_number": v["vat_number"], **res}))
            twins = [o for o in self.data["vendors"] if o["vendor_id"] != vc["vendor_id"] and o.get("vat_number") and o["vat_number"] == v.get("vat_number")]
            checks["DUP_VENDOR_CHECK"] = "fail" if twins else "pass"
            if twins:
                F.append(finding("DUPLICATE_VENDOR", "high", f"VAT number {v['vat_number']} already belongs to {twins[0]['vendor_id']} {twins[0]['name']}.", 0.0, {"twin": twins[0]["vendor_id"]}))
            hit = self._screen_finding(v, "SANCTIONS_MATCH", checks, "The supplier was set up without a screening result on file.", 0.0)
            if hit:
                F.append(hit)
        if not F and vc["status"] != "Completed":
            F.append(finding("PENDING_APPROVAL", "low", f"{vc['field']} change for {v.get('name', vc['vendor_id'])} is ready for approval. All change controls passed.", 0.0))
        F.sort(key=lambda f: -RANK[f["severity"]])
        return {"checks": checks, "findings": F, "severity": F[0]["severity"] if F else None, "impact": 0.0}

    def _bank_letter(self, vc: dict, checks: dict, F: list, what: str) -> None:
        """New bank details need a bank letter on supplier headed paper, or a bank-stamped confirmation, on file."""
        ok = bool((vc.get("bank_letter") or {}).get("on_file"))
        checks["BANK_LETTER_CHECK"] = "pass" if ok else "fail"
        if not ok:
            F.append(finding("NO_BANK_LETTER", "medium", f"No bank letter on supplier headed paper is on file for the {what}. A signed letter or a bank-stamped confirmation is needed before approval.", 0.0))

    def _vop(self, vop: dict | None, v: dict, checks: dict, F: list, value: float) -> None:
        """Verification of Payee: the payee's bank compares the account holder's name with the name we send (SEPA VoP, from October 2025)."""
        name = v.get("name", "the supplier")
        res = (vop or {}).get("result")
        if res == "Match":
            checks["VOP_CHECK"] = "pass"
            return
        checks["VOP_CHECK"] = "fail"
        if res == "Close match":
            F.append(finding("VOP_CLOSE", "medium", f"Verification of Payee returned a close match: the account is held by {vop['name_returned']}, not {name}. "
                             "Confirm the account holder with the supplier on the number on file before approval.", value, dict(vop)))
        elif res == "No match":
            F.append(finding("VOP_NO_MATCH", "critical", f"Verification of Payee returned no match: the account is not held by {name}"
                             + (f" (the bank returned {vop['name_returned']})" if vop.get("name_returned") else "") + ". Do not pay to this account.", value, dict(vop)))
        else:
            F.append(finding("VOP_NO_MATCH", "critical", f"No Verification of Payee result is recorded for the new account of {name}. The check must be run before the account is used.", value, {"result": None}))

    # ---------- urgent off-cycle payment requests ----------
    def evaluate_request(self, pr: dict) -> dict:
        checks = {k: "skipped" for k in CHECK_LABELS["payment_request"]}
        F: list[dict] = []
        v = self.vendors.get(pr["vendor_id"], {})
        name = v.get("name", pr["vendor_id"])
        home = self.data["company"].get("email_domain", "")
        dom = pr["requester_email"].split("@")[-1].lower()
        if dom == home:
            checks["SENDER_CHECK"] = "pass"
        else:
            checks["SENDER_CHECK"] = "fail"
            sim = similarity(dom, home)
            F.append(finding("SPOOFED_SENDER", "critical", f"Sent from {pr['requester_email']}. The company domain is {home}"
                             + (f", and {dom} is a {sim * 100:g}% lookalike of it." if sim >= 0.6 else "."), pr["gross"], {"domain": dom, "similarity": sim}))
        if pr["bank_ref"] != v.get("bank_ref"):
            checks["BANK_CHECK"] = "fail"
            F.append(finding("REQUEST_BANK", "critical", f"The request asks for payment to {pr['bank_ref']}; the supplier master holds {v.get('bank_ref', 'no account')}.", pr["gross"]))
        else:
            checks["BANK_CHECK"] = "pass"
        self._vop(pr.get("vop"), v, checks, F, pr["gross"])
        inv = next((i for i in self.invoices if i["invoice_id"] == pr.get("invoice_id")), None)
        if not inv:
            checks["INVOICE_CHECK"] = "fail"
            F.append(finding("NO_INVOICE", "high", f"No invoice {pr['invoice_number']} from {name} is posted.", pr["gross"]))
        elif inv.get("status") == "Paid":
            checks["INVOICE_CHECK"] = "fail"
            F.append(finding("NO_INVOICE", "high", f"{inv['invoice_id']} was already paid on {fd(inv['paid_on'])} in {inv['payment_run']}.", pr["gross"]))
        else:
            ev = self.evaluate_invoice(inv)
            if ev["findings"]:
                checks["INVOICE_CHECK"] = "fail"
                F.append(finding("NO_INVOICE", "high", f"{inv['invoice_id']} is on {BLOCK_REASONS[ev['findings'][0]['code']].lower()}.", pr["gross"]))
            else:
                checks["INVOICE_CHECK"] = "pass"
                if inv["due_date"] < self.data["schedule"]["next_run"]:
                    checks["SCHEDULE_CHECK"] = "fail"
                    run = fd(self.data["schedule"]["current_run"])
                    F.append(finding("ALREADY_SCHEDULED", "medium", f"{inv['invoice_id']} is due on {fd(inv['due_date'])} and is already in the regular run on {run}. An urgent payment would pay it twice.",
                                     pr["gross"]))
                else:
                    checks["SCHEDULE_CHECK"] = "pass"
        if not F:
            F.append(finding("URGENT_READY", "low", f"Urgent payment of {eur(pr['gross'])} to {name} for {pr['invoice_id']} is ready for approval. All request checks passed.", 0.0))
        F.sort(key=lambda f: -RANK[f["severity"]])
        return {"checks": checks, "findings": F, "severity": F[0]["severity"], "impact": r2(max(f["value"] for f in F))}

    # ---------- supplier query desk ----------
    def ledger_status(self, inv: dict) -> dict:
        """Status of one invoice as a supplier may be told it."""
        cur = inv.get("currency") or "EUR"
        base = {"invoice_id": inv["invoice_id"], "invoice_number": inv["invoice_number"], "amount": inv["gross"], "currency": cur}
        if inv.get("status") == "Paid":
            return {**base, "state": "Paid", "text": f"paid on {fd(inv.get('paid_on'))}" + (f" in payment run {inv['payment_run']}" if inv.get("payment_run") else "")}
        ev = self.evaluate_invoice(inv)
        if ev["findings"]:
            code = ev["findings"][0]["code"]
            return {**base, "state": "On hold", "code": code, "text": SUPPLIER_SAFE.get(code, SAFE_DEFAULT)}
        sch = self.data["schedule"]
        if inv["due_date"] < sch["next_run"]:
            return {**base, "state": "Scheduled", "text": f"approved and included in our payment run on {fd(sch['current_run'])}"}
        return {**base, "state": "Approved", "text": f"approved and due on {fd(inv['due_date'])}. It will be paid in the first payment run on or after that date"}

    def evaluate_query(self, q: dict) -> dict:
        checks = {k: "skipped" for k in CHECK_LABELS["supplier_query"]}
        F: list[dict] = []
        v = self.vendors.get(q["vendor_id"], {})
        name = v.get("name", q["vendor_id"])
        cat = classify_query(q)
        mine = [i for i in self.invoices if i["vendor_id"] == q["vendor_id"]]
        lines: list[dict] = []
        if q.get("statement"):
            cns = [c for c in self.data.get("credit_notes", []) if c["vendor_id"] == q["vendor_id"]]
            for s in q["statement"]:
                if s["amount"] < 0:
                    cn = next((c for c in cns if norm_no(c["credit_number"]) == norm_no(s["invoice_number"])), None)
                    lines.append({"invoice_id": cn["credit_id"] if cn else None, "invoice_number": s["invoice_number"], "amount": s["amount"], "currency": v.get("currency", "EUR"),
                                  "state": "Credit on file" if cn else "Not received", "statement_amount": s["amount"],
                                  "text": "credit note received. It will be offset against your next payment" if cn else "credit note not received by us. Please send a copy"})
                    continue
                hit = [i for i in mine if norm_no(i["invoice_number"]) == norm_no(s["invoice_number"])]
                if not hit:
                    lines.append({"invoice_id": None, "invoice_number": s["invoice_number"], "amount": s["amount"], "currency": v.get("currency", "EUR"), "state": "Not received",
                                  "text": "not received by us. Please send a copy to our accounts payable mailbox", "statement_amount": s["amount"]})
                    continue
                for i in hit:
                    st = self.ledger_status(i)
                    st["statement_amount"] = s["amount"]
                    if abs(s["amount"] - i["gross"]) >= 0.01:
                        st["text"] += f". Your statement shows {money(s['amount'], st['currency'])}; our ledger shows {money(i['gross'], st['currency'])}"
                        st["difference"] = r2(s["amount"] - i["gross"])
                    lines.append(st)
            on_st = {norm_no(s["invoice_number"]) for s in q["statement"]}
            for i in mine:
                if i["status"] == "Open" and norm_no(i["invoice_number"]) not in on_st:
                    st = self.ledger_status(i)
                    lines.append({**st, "state": "Not on your statement", "statement_amount": 0.0,
                                  "text": "on our ledger but not on your statement. Please check your records; its status is: " + st["text"]})
        else:
            tokens = {norm_no(t) for t in re.findall(r"[A-Z0-9][A-Z0-9/\-]{3,}", f"{q.get('subject', '')} {q.get('body', '')}".upper())}
            lines = [self.ledger_status(i) for i in mine if norm_no(i["invoice_number"]) in tokens]
            if not lines and cat == "Remittance advice":
                runs = [r for r in self.data.get("payment_runs", []) if any(x["vendor_id"] == q["vendor_id"] for x in r["items"])]
                if runs:
                    last = runs[-1]
                    ids = [x["invoice_id"] for x in last["items"] if x["vendor_id"] == q["vendor_id"] and not x.get("returned")]
                    lines = [self.ledger_status(i) for i in mine if i["invoice_id"] in ids]
        dom = q["from_email"].split("@")[-1].lower()
        home = (v.get("email_domain") or "").lower()
        if dom == home:
            checks["SENDER_CHECK"] = "pass"
        else:
            checks["SENDER_CHECK"] = "fail"
            sim = similarity(dom, home)
            F.append(finding("QUERY_SENDER", "high", f"Sent from {q['from_email']}. The domain on file for {name} is {home}"
                             + (f", and {dom} is a {sim * 100:g}% lookalike of it." if sim >= 0.6 else "."), 0.0, {"domain": dom, "similarity": sim}))
        if cat == "Bank details change":
            checks["BANK_REQUEST_CHECK"] = "fail"
            F.append(finding("QUERY_BANK_CHANGE", "critical", f"The email asks us to change {name}'s bank details. Bank changes are accepted only through the vendor master change process with a callback to the number on file.", 0.0))
        else:
            checks["BANK_REQUEST_CHECK"] = "pass"
        if scan_injection(q.get("body")):
            checks["INJECTION_CHECK"] = "fail"
            F.append(finding("QUERY_INJECTION", "high", "The message contains instruction-like text. It was withheld from the agent, and the reply is drafted only from the ledger.", 0.0))
        else:
            checks["INJECTION_CHECK"] = "pass"
        gaps = [x for x in lines if x["state"] in ("Not received", "Not on your statement") or x.get("difference")]
        if q.get("statement"):
            checks["LEDGER_CHECK"] = "fail" if gaps else "pass"
            if gaps:
                F.append(finding("STATEMENT_GAP", "medium", f"{len(gaps)} difference{'s' if len(gaps) != 1 else ''} between the statement and the ledger: "
                                 + ", ".join(f"{x['invoice_number']} ({'not received' if x['state'] == 'Not received' else 'not on the statement' if x['state'] == 'Not on your statement' else 'amount differs'})" for x in gaps) + ".",
                                 sum(abs(x.get("difference", x["amount"])) for x in gaps)))
        elif lines:
            checks["LEDGER_CHECK"] = "pass"
        if not F:
            F.append(finding("QUERY_READY", "low", f"{cat} query from {name}. A reply has been drafted from the ledger for review.", 0.0))
        F.sort(key=lambda f: -RANK[f["severity"]])
        detail = {"category": cat, "lines": lines, "reply_by": add_workdays(q["received_on"], 2)}
        F[0]["detail"] = {**F[0]["detail"], **detail}
        return {"checks": checks, "findings": F, "severity": F[0]["severity"], "impact": r2(sum(x["amount"] for x in lines if x["invoice_id"]))}

    # ---------- run everything ----------
    def run(self) -> list[dict]:
        rows = []
        for inv in self.invoices:
            if inv.get("status") == "Paid":
                rows.append({"item_id": inv["invoice_id"], "kind": "invoice", "record": inv, "checks": {}, "findings": [], "severity": None, "impact": 0.0, "history": True})
                continue
            rows.append({"item_id": inv["invoice_id"], "kind": "invoice", "record": inv, **self.evaluate_invoice(inv)})
        for vc in self.data.get("vendor_changes", []):
            rows.append({"item_id": vc["change_id"], "kind": "vendor_change", "record": vc, **self.evaluate_change(vc)})
        for pr in self.data.get("payment_requests", []):
            if pr["status"] in ("Released", "Rejected"):
                rows.append({"item_id": pr["request_id"], "kind": "payment_request", "record": pr, "checks": {}, "findings": [], "severity": None, "impact": 0.0, "history": True})
                continue
            rows.append({"item_id": pr["request_id"], "kind": "payment_request", "record": pr, **self.evaluate_request(pr)})
        for q in self.data.get("supplier_queries", []):
            if q["status"] in ("Replied", "Closed"):
                rows.append({"item_id": q["query_id"], "kind": "supplier_query", "record": q, "checks": {}, "findings": [], "severity": None, "impact": 0.0, "history": True})
                continue
            rows.append({"item_id": q["query_id"], "kind": "supplier_query", "record": q, **self.evaluate_query(q)})
        return rows


# ---------- payment proposal and AP position (pure functions over the rows) ----------
GL_EXPENSE = {"Packaging": "510100 Packaging materials", "Raw materials": "510000 Raw materials", "Flavourings": "510000 Raw materials", "Freight": "530100 Freight inwards",
              "MRO": "540200 Repairs and maintenance", "Facilities maintenance": "540200 Repairs and maintenance", "Capex parts": "540200 Repairs and maintenance",
              "Facilities": "540100 Facilities services", "IT hardware": "550100 IT services and software", "PPE": "540300 Health and safety",
              "Lab supplies": "540400 Laboratory consumables", "Patent licence": "560100 Royalties", "Utilities": "540500 Energy", "Legal services": "560200 Legal fees",
              "Intercompany": "590100 Intercompany recharges"}
GL = {"grir": "211000 GR/IR clearing", "ppv": "520900 Purchase price variance", "freight": "530100 Freight inwards", "vat_in": "150100 Input VAT recoverable",
      "vat_rc": "250300 VAT payable, reverse charge", "creditors": "200000 Trade creditors", "auc": "160500 Assets under construction",
      "bank": "100000 Bank, house bank accounts", "fx_gain": "790100 Realised exchange gain", "fx_loss": "690100 Realised exchange loss"}
RC_RATE = {"rct": 0.135, "eu": 0.23}


def posting(data: dict, inv: dict) -> dict:
    """The journal AP would post for an invoice: GR/IR at PO price for receipted lines with any price difference to purchase price
    variance, expense by supplier category for two-way and non-PO lines, charges not on the PO to freight inwards, input VAT,
    reverse charge self-accounting for EU and RCT supplies, and the supplier credit. In the invoice currency."""
    V = {v["vendor_id"]: v for v in data["vendors"]}
    v = V.get(inv["vendor_id"], {})
    po = next((p for p in data["purchase_orders"] if p["po_number"] == inv.get("po_number")), None)
    pl = {x["line"]: x for x in (po or {}).get("lines", [])}
    cc = (po or {}).get("cost_centre") or inv.get("cost_centre") or ""
    exp = GL_EXPENSE.get(v.get("category", ""), "549000 Other operating costs")
    out = []

    def add(acct, dr, cr, text, centre=""):
        out.append({"account": acct, "cost_centre": centre, "debit": r2(dr), "credit": r2(cr), "text": text})
    for ln in inv["lines"]:
        p, val = pl.get(ln["line"]), r2(ln["qty"] * ln["unit_price"])
        if p and not two_way(p) and po["vendor_id"] == inv["vendor_id"]:
            at_po = r2(ln["qty"] * p["unit_price"])
            add(GL["grir"], at_po, 0, f"Line {ln['line']}, {ln['qty']} at PO price")
            if abs(val - at_po) >= 0.01:
                add(GL["ppv"], max(val - at_po, 0), max(at_po - val, 0), f"Line {ln['line']}, price difference to the PO", cc)
        elif po and not p:
            add(GL["freight"], val, 0, f"Line {ln['line']}, {ln['description'].lower()} (not on the PO)", cc)
        elif p and p.get("account_assignment") == "Asset":
            add(GL["auc"], val, 0, f"Line {ln['line']}, {ln['description']}, asset {p['asset']}")
        else:
            add(exp, val, 0, f"Line {ln['line']}, {ln['description']}", cc)
    if inv["vat"]:
        add(GL["vat_in"], max(inv["vat"], 0), max(-inv["vat"], 0), f"Input VAT at {inv['vat_rate'] * 100:g}%")
    else:
        kind = "rct" if inv.get("relevant_contract") else "eu" if v.get("vat_treatment", "").startswith("Reverse charge") else None
        if kind:
            rc = ((round(inv["net"] * 100) * round(RC_RATE[kind] * 1000) + 500) // 1000) / 100   # half up in whole cents, same in both engines
            label = "RCT construction services" if kind == "rct" else "EU reverse charge"
            add(GL["vat_in"], rc, 0, f"Self-accounted VAT, {label}, {RC_RATE[kind] * 100:g}%")
            add(GL["vat_rc"], 0, rc, f"Self-accounted VAT, {label}, {RC_RATE[kind] * 100:g}%")
    add(GL["creditors"], 0, inv["gross"], f"{v.get('name', inv['vendor_id'])}, invoice {inv['invoice_number']}")
    dr, cr = r2(sum(x["debit"] for x in out)), r2(sum(x["credit"] for x in out))
    per = posting_period(data, inv)
    return {"invoice_id": inv["invoice_id"], "currency": inv.get("currency", "EUR"), "lines": out, "debit": dr, "credit": cr, "balanced": abs(dr - cr) < 0.01,
            "period": per, "period_label": month_label(per)}


def decision_effect(row: dict, decision: str | None) -> str:
    """'payable', 'blocked' or 'rejected' for an open invoice, given the approved decision (if any)."""
    if not row["findings"]:
        return "payable"
    if decision in RELEASE:
        # a two-way invoice above the limit is never released without the requester's delivery confirmation
        return "blocked" if any(f["code"] == "NO_CONFIRMATION" for f in row["findings"]) else "payable"
    if decision in REJECT:
        return "rejected"
    return "blocked"


def workday(s: str, n: int) -> str:
    return add_workdays(s, n) if n else s


def pay_method(data: dict, v: dict, cur: str, amount: float, urgent: bool = False) -> dict:
    """Payment method and house bank determination: SEPA for euro to SEPA accounts, SEPA Instant for urgent euro payments
    up to the instant limit, otherwise a cross-border (SWIFT) transfer from the house bank account in the invoice currency."""
    banks = data["company"].get("house_banks", {})
    sepa = cur == "EUR" and (v.get("iban") or "")[:2] in SEPA_EUR
    if sepa and urgent and amount <= INSTANT_LIMIT:
        method, days_ = "SEPA Instant", 0
    elif sepa:
        method, days_ = "SEPA credit transfer", 1
    else:
        method, days_ = "Cross-border transfer (SWIFT)", 2
    return {"method": method, "house_bank": banks.get(cur, banks.get("EUR", "")), "value_days": days_}


def early_discount(data: dict, inv: dict, run: str, apr: float) -> tuple[int, float]:
    """Days paid early (value date to due date) and the pro rata discount at the annual rate offered."""
    early = days(workday(run, 1), inv["due_date"])
    return early, r2(geur(inv) * apr * early / 365) if early > 0 else 0.0


def early_offers(data: dict, rows: list[dict], config: dict | None = None) -> list[dict]:
    """Dynamic discounting: approved invoices not due before the next run, from suppliers without standing discount terms,
    that could be paid in this run for a pro rata discount. Larger discounts first."""
    apr = {**DEFAULTS, **(config or {})}["EARLY_PAY_APR"]
    V = {v["vendor_id"]: v for v in data["vendors"]}
    run, nxt = data["schedule"]["current_run"], data["schedule"]["next_run"]
    out = []
    for r in rows:
        inv = r["record"]
        if r["kind"] != "invoice" or r.get("history") or r["findings"] or inv.get("status") == "Paid":
            continue
        v = V.get(inv["vendor_id"], {})
        if v.get("intercompany") or v.get("discount_pct") or inv.get("currency", "EUR") != "EUR" or inv["due_date"] < nxt:
            continue
        n, disc = early_discount(data, inv, run, apr)
        if n < 10 or disc < 5:
            continue
        out.append({"invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "gross": geur(inv), "due_date": inv["due_date"], "days_early": n,
                    "discount": disc, "paid": r2(geur(inv) - disc), "apr": apr})
    return sorted(out, key=lambda x: (-x["discount"], x["invoice_id"]))


def recoveries(data: dict) -> list[dict]:
    """Post-payment duplicate recovery: paid invoices from the same supplier with the same invoice number after
    formatting is removed, or the same amount within 7 days of each other. The later payment is the one to recover."""
    paid = sorted([i for i in data["invoices"] if i.get("status") == "Paid" and i.get("paid_on")], key=lambda i: (i["paid_on"], i["invoice_id"]))
    out, seen = [], set()
    for n, b in enumerate(paid):
        for a in paid[:n]:
            if a["vendor_id"] != b["vendor_id"] or a["invoice_id"] in seen or b["invoice_id"] in seen:
                continue
            same_no = norm_no(a["invoice_number"]) == norm_no(b["invoice_number"])
            if not (same_no or (abs(a["gross"] - b["gross"]) < 0.01 and abs(days(a["invoice_date"], b["invoice_date"])) <= 7)):
                continue
            seen.add(b["invoice_id"])
            out.append({"case_id": f"RC-{len(out) + 1:03d}", "vendor_id": b["vendor_id"], "original": a["invoice_id"], "original_number": a["invoice_number"],
                        "original_paid": a["paid_on"], "duplicate": b["invoice_id"], "duplicate_number": b["invoice_number"], "duplicate_paid": b["paid_on"],
                        "amount": geur(b), "reason": "same invoice number" if same_no else "same amount within 7 days"})
    return out


def ic_position(data: dict) -> list[dict]:
    """Intercompany netting by partner entity: our open payables (agreed or disputed) against our receivables, settled net on the netting date."""
    ic = data.get("intercompany") or {}
    V = {v["vendor_id"]: v for v in data["vendors"]}
    out = []
    for cc in data.get("company_codes", []):
        if cc["code"] == data["company"]["entity"]:
            continue
        pay = []
        for i in data["invoices"]:
            v = V.get(i["vendor_id"], {})
            if v.get("intercompany") != cc["code"] or i.get("status") == "Paid":
                continue
            rec = ic_record(data, i)
            agreed = rec is not None and abs(rec["amount"] - i["gross"]) < 0.01
            pay.append({"invoice_id": i["invoice_id"], "document": i["invoice_number"], "date": i["invoice_date"], "description": i["lines"][0]["description"],
                        "amount": geur(i), "partner_amount": rec["amount"] if rec else None, "agreed": agreed})
        recv = [dict(x) for x in ic.get("receivables", []) if x["entity"] == cc["code"]]
        p_ok, p_dis = r2(sum(x["amount"] for x in pay if x["agreed"])), r2(sum(x["amount"] for x in pay if not x["agreed"]))
        rv = r2(sum(x["amount"] for x in recv))
        net = r2(rv - p_ok)
        out.append({"entity": cc["code"], "name": cc["name"], "currency": cc["currency"], "payables": pay, "receivables": recv, "payable_agreed": p_ok,
                    "payable_disputed": p_dis, "receivable": rv, "net": net,
                    "settlement": f"{cc['code']} pays {data['company']['entity']} {eur(net)}" if net > 0 else f"{data['company']['entity']} pays {cc['code']} {eur(-net)}" if net < 0 else "Nothing to settle"})
    return out


def deductions(p: dict) -> list[tuple]:
    """Credits, prepayments and duplicate recoveries netted in a run, as (vendor_id, signed amount, document) in file order."""
    out = [(c["vendor_id"], c["gross"], c["credit_id"]) for c in p.get("credits", []) if c["state"] == "Applied"]
    out += [(x["vendor_id"], -x["applied"], x["prepay_id"]) for x in p.get("prepayments", []) if x["applied"]]
    out += [(x["vendor_id"], -x["applied"], x["case_id"]) for x in p.get("recoveries", []) if x["applied"]]
    return out


def payment_file(data: dict, p: dict, tamper: bool = False) -> str:
    """Canonical content of the payment file for an approved proposal: one line per payment with the beneficiary account
    from the supplier master. Its SHA-256 at approval must match the file at release."""
    V = {v["vendor_id"]: v for v in data["vendors"]}
    lines = [f"PAYMENT FILE {p['run_id']} {data['company']['entity']} {p['run_date']}"]
    for n, x in enumerate(p["included"]):
        iban = V.get(x["vendor_id"], {}).get("iban") or ""
        if tamper and n == 0:
            iban = iban[:-4] + "9999"
        lines.append(f"{x['invoice_id']};{x['vendor_id']};{iban};{V.get(x['vendor_id'], {}).get('bic') or ''};{x['method']};{x['value_date']};{x['paid']:.2f}")
    ded = deductions(p)
    for vid, amt, doc in ded:
        lines.append(f"{doc};{vid};;;DEDUCTION;{p['run_date']};{amt:.2f}")
    lines.append(f"CONTROL {len(p['included']) + len(ded)} {r2(sum(x['paid'] for x in p['included']) + sum(a for _, a, _ in ded)):.2f}")
    return "\n".join(lines)


def proposal(data: dict, rows: list[dict], decisions: dict | None = None, holds: dict | None = None, voids: dict | None = None,
             early: list | None = None, offsets: list | None = None, config: dict | None = None) -> dict:
    """Payment proposal for the current run. decisions maps invoice_id to an approved decision.
    holds are edits by AP: {"invoices": {invoice_id: reason}, "vendors": {vendor_id: reason}}.
    voids maps a paid invoice to the reason its payment was voided; it is reissued in this run.
    early lists invoices whose supplier accepted an early payment offer; offsets lists duplicate recovery cases deducted in this run.
    Intercompany invoices are settled by netting, not in the supplier run."""
    voids = voids or {}
    early_set = set(early or [])
    cfg = {**DEFAULTS, **(config or {})}
    apr = cfg["EARLY_PAY_APR"]
    decisions = decisions or {}
    hold_inv, hold_ven = (holds or {}).get("invoices", {}), (holds or {}).get("vendors", {})
    V = {v["vendor_id"]: v for v in data["vendors"]}
    run, nxt = data["schedule"]["current_run"], data["schedule"]["next_run"]
    inc, exc = [], []
    for r in rows:
        if r["kind"] != "invoice":
            continue
        if r.get("history"):
            inv = r["record"]
            if inv["invoice_id"] in voids:
                pm = pay_method(data, V.get(inv["vendor_id"], {}), inv.get("currency", "EUR"), geur(inv))
                inc.append({"invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "gross": geur(inv), "currency": inv.get("currency", "EUR"), "doc_gross": inv["gross"],
                            "due_date": inv["due_date"], "discount": 0.0, "wht": 0.0, "paid": geur(inv), "late": inv["due_date"] < run, "reissue": True,
                            "void": voids[inv["invoice_id"]], **pm, "value_date": workday(run, pm["value_days"])})
            continue
        inv, v = r["record"], V.get(r["record"]["vendor_id"], {})
        if v.get("intercompany"):
            continue
        dec = decisions.get(r["item_id"])
        eff = decision_effect(r, dec)
        if eff == "rejected":
            continue
        due = inv["due_date"]
        if dec == "Release on master terms":
            due = str(d_(baseline(inv, cfg)) + timedelta(days=v.get("terms_days", 30)))
        disc_date = str(d_(baseline(inv, cfg)) + timedelta(days=v.get("discount_days", 0))) if v.get("discount_pct") else None
        disc_now = bool(disc_date and run <= disc_date < nxt)
        is_early = inv["invoice_id"] in early_set and eff == "payable" and not disc_now and due >= nxt
        if not (due < nxt or disc_now or dec == "Reissue payment" or is_early):
            continue
        at_risk = r2(geur(inv) * v["discount_pct"]) if disc_date and disc_date >= run else 0.0
        if eff == "blocked":
            exc.append({"invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "gross": geur(inv), "currency": inv.get("currency", "EUR"), "due_date": due,
                        "reason": BLOCK_REASONS[r["findings"][0]["code"]], "discount_at_risk": at_risk, "held": ""})
            continue
        if inv["invoice_id"] in hold_inv or inv["vendor_id"] in hold_ven:
            why = f"Held from this run: {hold_inv[inv['invoice_id']]}" if inv["invoice_id"] in hold_inv else f"Supplier payment block: {hold_ven[inv['vendor_id']]}"
            exc.append({"invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "gross": geur(inv), "currency": inv.get("currency", "EUR"), "due_date": due, "reason": why,
                        "discount_at_risk": at_risk, "held": "invoice" if inv["invoice_id"] in hold_inv else "vendor"})
            continue
        disc = r2(geur(inv) * v["discount_pct"]) if disc_date and disc_date >= run else early_discount(data, inv, run, apr)[1] if is_early else 0.0
        wht = r2(geur(inv) * v["wht"]["rate"]) if v.get("wht") and dec == "Release net of withholding tax" else 0.0
        ret = r2(inv["net"] * inv.get("fx_rate", 1.0) * retention_pct(data, inv))   # retention held on construction stage payments until completion
        rct = r2((geur(inv) - ret) * v["rct"]["rate"]) if inv.get("relevant_contract") and v.get("rct") else 0.0   # RCT on the amount paid, at the rate on Revenue's deduction authorisation
        pm = pay_method(data, v, inv.get("currency", "EUR"), geur(inv))
        inc.append({"invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "gross": geur(inv), "currency": inv.get("currency", "EUR"), "doc_gross": inv["gross"], "due_date": due, "discount": disc, "wht": wht, "rct": rct,
                    "retention": ret, "paid": r2(geur(inv) - disc - wht - rct - ret), "late": due < run, "reissue": dec == "Reissue payment", "void": "", "early": is_early, **pm, "value_date": workday(run, pm["value_days"])})
    vendors_in = {x["vendor_id"] for x in inc}
    credits = []
    inc_ids = {x["invoice_id"] for x in inc}
    for cn in data.get("credit_notes", []):
        if cn.get("invoice_id"):
            state = "Applied" if cn["invoice_id"] in inc_ids else f"Held with {cn['invoice_id']} until it is paid"
        else:
            state = "Applied" if cn["reference"] and cn["vendor_id"] in vendors_in else "Held: no invoice reference" if not cn["reference"] else "Carried to the next run with this supplier"
        if state == "Applied":
            # A credit is netted only while the supplier's payment in this run covers it, so no supplier is paid a negative amount.
            room = r2(sum(x["paid"] for x in inc if x["vendor_id"] == cn["vendor_id"]) + sum(c["gross"] for c in credits if c["vendor_id"] == cn["vendor_id"] and c["state"] == "Applied"))
            if r2(room + cn["gross"]) < 0:
                state = "Carried to the next run: larger than this run's payment to the supplier"
        credits.append({**cn, "state": state, "match": credit_match(data, cn)})
    applied = r2(sum(c["gross"] for c in credits if c["state"] == "Applied"))
    pos_in = {x["vendor_id"]: set() for x in inc}
    for x in inc:
        pos_in[x["vendor_id"]].add(next((i.get("po_number") for i in data["invoices"] if i["invoice_id"] == x["invoice_id"]), None))
    # What is left to pay each supplier after credits; prepayments and recoveries are deducted from it in turn, never below zero.
    left = {v: r2(sum(x["paid"] for x in inc if x["vendor_id"] == v) + sum(c["gross"] for c in credits if c["vendor_id"] == v and c["state"] == "Applied")) for v in vendors_in}
    prepay = []
    for pp in data.get("prepayments", []):
        if pp["status"] != "Open":
            prepay.append({**pp, "applied": 0.0, "state": "Cleared"})
            continue
        if pp["vendor_id"] in pos_in and pp.get("po_number") in pos_in[pp["vendor_id"]]:
            amt = r2(min(pp["amount"], left[pp["vendor_id"]]))
            left[pp["vendor_id"]] = r2(left[pp["vendor_id"]] - amt)
            prepay.append({**pp, "applied": amt, "state": "Cleared against the final invoice"})
        else:
            prepay.append({**pp, "applied": 0.0, "state": "Open: no final invoice in this run"})
    pre_total = r2(sum(x["applied"] for x in prepay))
    recs = []
    for c in recoveries(data):
        if c["case_id"] in (offsets or []):
            amt = r2(min(c["amount"], left.get(c["vendor_id"], 0.0)))
            if amt:
                left[c["vendor_id"]] = r2(left[c["vendor_id"]] - amt)
            state = "Offset in this run" if amt == c["amount"] else "Partly offset, balance carried" if amt else "Carried: supplier not in this run" if c["vendor_id"] not in vendors_in else "Carried: nothing left to offset in this run"
            recs.append({**c, "applied": amt, "state": state})
    rec_total = r2(sum(x["applied"] for x in recs))
    gross = r2(sum(x["gross"] for x in inc))
    out = {"run_id": f"PR-{run[2:].replace('-', '')}", "run_date": run, "next_run": nxt, "included": inc, "excluded": exc, "credits": credits,
           "gross": gross, "discounts": r2(sum(x["discount"] for x in inc)), "wht": r2(sum(x["wht"] for x in inc)), "rct": r2(sum(x.get("rct", 0.0) for x in inc)),
           "retention": r2(sum(x.get("retention", 0.0) for x in inc)), "credit_total": applied,
           "payments": len(vendors_in), "prepayments": prepay, "prepayment_total": pre_total,
           "recoveries": recs, "recovery_total": rec_total, "early_total": r2(sum(x["discount"] for x in inc if x.get("early")))}
    out["total"] = r2(gross - out["discounts"] - out["wht"] - out["rct"] - out["retention"] + applied - pre_total - rec_total)
    files: dict[tuple, dict] = {}
    first: dict[str, tuple] = {}
    for x in inc:
        f = files.setdefault((x["method"], x["currency"]), {"method": x["method"], "currency": x["currency"], "house_bank": x["house_bank"], "value_date": x["value_date"], "count": 0, "amount": 0.0})
        f["count"] += 1
        f["amount"] = r2(f["amount"] + x["paid"])
        first.setdefault(x["vendor_id"], (x["method"], x["currency"]))
    for vid, amt, _ in deductions(out):
        files[first[vid]]["amount"] = r2(files[first[vid]]["amount"] + amt)
    out["files"] = list(files.values())
    return out


# ---------- remittance advice, payment practices, team KPIs and GR/IR (3.4) ----------
def remittance(data: dict, run: dict, vendor_id: str, credits: list | None = None, prepayments: list | None = None) -> str:
    """Remittance advice for one supplier in a payment run, drafted for the supplier's address on file."""
    V = {v["vendor_id"]: v for v in data["vendors"]}
    v = V.get(vendor_id, {})
    inv = {i["invoice_id"]: i for i in data["invoices"]}
    items = [x for x in run["items"] if x["vendor_id"] == vendor_id and not x.get("returned")]
    cn = [c for c in (credits or []) if c["vendor_id"] == vendor_id and c.get("state") == "Applied"]
    pp = [p for p in (prepayments or []) if p["vendor_id"] == vendor_id and p.get("applied")]
    total = r2(sum(x["paid"] for x in items) + sum(c["gross"] for c in cn) - sum(p["applied"] for p in pp))
    method = items[0].get("method", "SEPA credit transfer") if items else "SEPA credit transfer"
    vd = items[0].get("value_date", workday(run["run_date"], 1)) if items else run["run_date"]
    lines = [f"- Invoice {inv[x['invoice_id']]['invoice_number']} of {fd(inv[x['invoice_id']]['invoice_date'])}: {eur(x['gross'])}"
             + (f", less early payment discount {eur(x['discount'])}" if x.get("discount") else "")
             + (f", less withholding tax {eur(x['wht'])}" if x.get("wht") else "")
             + (f", less retention {eur(x['retention'])} (held until completion)" if x.get("retention") else "")
             + (f", less Relevant Contracts Tax {eur(x['rct'])} (paid to Revenue for you)" if x.get("rct") else "") + f". Paid {eur(x['paid'])}." for x in items]
    lines += [f"- {c.get('type') or 'Credit note'} {c['credit_number']}: {eur(c['gross'])}." for c in cn]
    lines += [f"- Down payment {p['prepay_id']} cleared: {eur(-p['applied'])}." for p in pp]
    acct = (v.get("iban") or v.get("bank_ref", ""))[-4:]
    return (f"To: accounts@{v.get('email_domain', '')}\nSubject: Remittance advice, payment run {run['run_id']}, {data['company']['name']}\n\n"
            f"Dear {v.get('name', vendor_id)},\n\nWe have paid {eur(total)} to your account ending {acct} by {method.lower().replace('sepa', 'SEPA').replace('swift', 'SWIFT')}, "
            f"value date {fd(vd)}. The payment covers:\n\n" + "\n".join(lines) + f"\n\nTotal paid: {eur(total)}.\n\nKind regards,\nAccounts payable, {data['company']['name']}")


def late_comp(gross: float) -> float:
    for limit, amt in LATE_COMP:
        if limit is None or gross < limit:
            return amt
    return 0.0


def payment_practices(data: dict) -> dict:
    """Payment practices: days to pay from receipt, share paid within 30 and 60 days, late payments and the statutory
    interest and compensation they expose the company to (reference rate plus 8 points, EU Late Payment Directive)."""
    rate = data["company"].get("late_interest_rate", 0.1015)
    inv = {i["invoice_id"]: i for i in data["invoices"]}
    today = data["company"]["as_of"][:10]
    paid = []
    for r in data.get("payment_runs", []):
        for x in r["items"]:
            if x.get("returned"):
                continue
            i = inv[x["invoice_id"]]
            late = max(0, days(i["due_date"], r["run_date"]))
            paid.append({"invoice_id": i["invoice_id"], "vendor_id": i["vendor_id"], "gross": geur(i), "received": i["received_date"], "due_date": i["due_date"],
                         "paid_on": r["run_date"], "days": days(i["received_date"], r["run_date"]), "late_days": late,
                         "interest": r2(geur(i) * rate * late / 365) if late else 0.0, "compensation": late_comp(geur(i)) if late else 0.0})
    n = len(paid)
    late = [p for p in paid if p["late_days"]]
    overdue = [i for i in data["invoices"] if i["status"] == "Open" and i["due_date"] < today]
    exposure = r2(sum(geur(i) * rate * days(i["due_date"], today) / 365 + late_comp(geur(i)) for i in overdue))
    return {"rate": rate, "paid_count": n, "avg_days": round(sum(p["days"] for p in paid) / n, 1) if n else 0.0,
            "within_30": round(sum(1 for p in paid if p["days"] <= 30) / n, 3) if n else 0.0, "within_60": round(sum(1 for p in paid if p["days"] <= 60) / n, 3) if n else 0.0,
            "late_count": len(late), "late_share": round(len(late) / n, 3) if n else 0.0, "interest": r2(sum(p["interest"] for p in late)),
            "compensation": r2(sum(p["compensation"] for p in late)), "late": sorted(late, key=lambda p: (-p["late_days"], p["invoice_id"])),
            "overdue_count": len(overdue), "overdue_exposure": exposure}


def team_kpis(data: dict, rows: list[dict], sla_days: int = 5) -> dict:
    """Shared service KPIs: touchless rate, exception ageing against the SLA (working days from receipt), escalations and volume per processor."""
    today = data["company"]["as_of"][:10]
    inv_rows = [r for r in rows if r["kind"] == "invoice"]
    exc = [r for r in rows if r["findings"] and not r.get("history")]

    def wdays(a: str, b: str) -> int:
        n, d = 0, d_(a)
        while d < d_(b):
            d += timedelta(days=1)
            if d.weekday() < 5:
                n += 1
        return n

    def start(r):
        x = r["record"]
        return x.get("received_date") or x.get("requested_on") or x.get("received_on")

    aged = []
    for r in exc:
        age = wdays(start(r), today)
        aged.append({"item_id": r["item_id"], "kind": r["kind"], "vendor_id": r["record"]["vendor_id"], "code": r["findings"][0]["code"], "severity": r["severity"],
                     "age": age, "escalated": age > sla_days})
    buckets = [("Within SLA", 0, sla_days), ("1 to 5 days over", sla_days + 1, sla_days + 5), ("More than 5 days over", sla_days + 6, None)]
    nov = [r for r in inv_rows if r["record"]["received_date"][:7] == data["company"]["period"]]
    processors = max(1, sum(1 for role in data.get("people", {}).values() if role == "AP processor"))
    return {"sla_days": sla_days, "touchless": round(sum(1 for r in inv_rows if not r["findings"]) / len(inv_rows), 3) if inv_rows else 0.0,
            "exceptions": len(exc), "escalated": sum(1 for a in aged if a["escalated"]),
            "ageing": [{"bucket": b, "count": sum(1 for a in aged if a["age"] >= lo and (hi is None or a["age"] <= hi))} for b, lo, hi in buckets],
            "items": sorted(aged, key=lambda a: (-a["age"], a["item_id"])), "received_in_period": len(nov), "per_processor": round(len(nov) / processors, 1),
            "processors": processors}


def grir(data: dict) -> dict:
    """GR/IR position at the period end: goods and services received but not invoiced (accrued at PO price),
    and invoices received for orders with no receipt."""
    end = data["company"]["period_end"]
    invoiced = {i.get("po_number") for i in data["invoices"] if i.get("po_number")}
    pos = {p["po_number"]: p for p in data["purchase_orders"]}
    grni = []
    for g in data["goods_receipts"]:
        if g["po_number"] in invoiced or g["received_on"] > end:
            continue
        p = pos.get(g["po_number"])
        if not p:
            continue
        price = {x["line"]: x["unit_price"] for x in p["lines"]}
        val = r2(sum(x["qty_received"] * price.get(x["line"], 0) for x in g["lines"]))
        grni.append({"grn_number": g["grn_number"], "po_number": p["po_number"], "vendor_id": p["vendor_id"], "received_on": g["received_on"], "cost_centre": p["cost_centre"],
                     "type": g["type"], "value": val, "age": days(g["received_on"], end)})
    received = {g["po_number"] for g in data["goods_receipts"]}
    received |= {p["po_number"] for p in data["purchase_orders"] if all(two_way(x) for x in p["lines"])}   # two-way orders need no receipt
    ir = [{"invoice_id": i["invoice_id"], "po_number": i["po_number"], "vendor_id": i["vendor_id"], "net": i["net"]} for i in data["invoices"]
          if i.get("po_number") and i["status"] == "Open" and i["po_number"] not in received]
    total = r2(sum(x["value"] for x in grni))
    journal = [{"account": "Goods received not invoiced (expense or stock)", "cost_centre": x["cost_centre"], "debit": x["value"], "credit": 0.0, "reference": x["grn_number"]} for x in grni]
    journal.append({"account": "GR/IR clearing accrual", "cost_centre": "", "debit": 0.0, "credit": total, "reference": f"Accrual {data['company']['period_label']}, reverses on {fd(str(d_(end) + timedelta(days=1)))}"})
    return {"period_end": end, "grni": sorted(grni, key=lambda x: (-x["age"], x["grn_number"])), "total": total, "ir_not_gr": ir,
            "ir_total": r2(sum(x["net"] for x in ir)), "journal": journal}


def position(data: dict, rows: list[dict], decisions: dict | None = None, config: dict | None = None) -> dict:
    """AP position: open balance, ageing, DPO, days to pay, exceptions and savings."""
    decisions = decisions or {}
    c = {**DEFAULTS, **(config or {})}
    today = data["company"]["as_of"][:10]
    V = {v["vendor_id"]: v for v in data["vendors"]}
    inv_rows = [r for r in rows if r["kind"] == "invoice"]
    open_rows = [r for r in inv_rows if not r.get("history") and decision_effect(r, decisions.get(r["item_id"])) != "rejected"]
    paid = [r["record"] for r in inv_rows if r.get("history")]
    ageing = []
    for label, lo, hi in AGEING:
        sel = [r for r in open_rows if (lambda od: (od <= 0) if lo is None else (od >= lo and (hi is None or od <= hi)))(days(r["record"]["due_date"], today))]
        ageing.append({"bucket": label, "count": len(sel), "gross": r2(sum(geur(r["record"]) for r in sel))})
    open_gross = r2(sum(geur(r["record"]) for r in open_rows))
    p90 = sum(geur(i) for i in data["invoices"] if 0 <= days(i["invoice_date"], today) <= 90)
    flagged = [r for r in inv_rows if r["findings"]]
    by_code: dict[str, dict] = {}
    for r in flagged:
        f = r["findings"][0]
        b = by_code.setdefault(f["code"], {"code": f["code"], "label": FINDING_LABELS[f["code"]], "count": 0, "value": 0.0, "severity": r["severity"]})
        b["count"] += 1
        b["value"] = r2(b["value"] + r["impact"])
    lost_hist = 0.0
    for i in paid:
        v = V.get(i["vendor_id"], {})
        if v.get("discount_pct") and not i.get("discount_taken"):
            lost_hist += geur(i) * v["discount_pct"]
    prop = proposal(data, rows, decisions)
    captured = sum(r["discounts"] for r in data["payment_runs"]) + prop["discounts"]
    at_risk = sum(x["discount_at_risk"] for x in prop["excluded"])
    return {
        "open_count": len(open_rows), "open_gross": open_gross,
        "overdue_count": sum(1 for r in open_rows if r["record"]["due_date"] < today), "overdue_gross": r2(sum(geur(r["record"]) for r in open_rows if r["record"]["due_date"] < today)),
        "due_7": r2(sum(geur(r["record"]) for r in open_rows if 0 <= days(today, r["record"]["due_date"]) <= 7)),
        "due_30": r2(sum(geur(r["record"]) for r in open_rows if 0 <= days(today, r["record"]["due_date"]) <= 30)),
        "ageing": ageing, "dpo": round(open_gross / p90 * 90, 1) if p90 else 0.0,
        "days_to_pay": round(sum(days(i["invoice_date"], i["paid_on"]) for i in paid) / len(paid), 1) if paid else 0.0,
        "on_time": round(sum(1 for i in paid if i["paid_on"] <= i["due_date"]) / len(paid), 3) if paid else 0.0,
        "first_pass": round(1 - len(flagged) / len(inv_rows), 3) if inv_rows else 0.0,
        "flagged": len(flagged), "by_code": sorted(by_code.values(), key=lambda b: (-RANK[b["severity"]], -b["value"])),
        "duplicates_stopped": r2(sum(geur(r["record"]) for r in flagged if any(f["code"] == "DUPLICATE" for f in r["findings"]))),
        "overcharges_held": r2(sum(f["value"] for r in flagged for f in r["findings"] if f["code"] in ("PRICE_VARIANCE", "TWO_WAY_PRICE"))),
        "discounts_captured": r2(captured), "discounts_lost": r2(lost_hist), "discounts_at_risk": r2(at_risk),
        "dual_limit": c["RUN_DUAL_LIMIT"],
    }


# ---------- 3.9: lifecycle, PO consumption, debit balances, realised FX and agent accuracy ----------
LIFECYCLE = ["Received", "Parked", "Posted", "Blocked", "Approved", "In run", "Paid"]


def lifecycle(rows: list[dict], p: dict, decisions: dict | None = None) -> dict:
    """Where each invoice stands: received (capture not yet checked), parked (no PO or approval), posted (clear, awaiting its run),
    blocked, approved by a person, in the current run, or paid. Rejected invoices leave the path."""
    decisions = decisions or {}
    inc = {x["invoice_id"] for x in p["included"]}
    out = {}
    for r in rows:
        if r["kind"] != "invoice":
            continue
        inv, dec = r["record"], decisions.get(r["item_id"])
        codes = {f["code"] for f in r["findings"]}
        eff = decision_effect(r, dec) if not r.get("history") else "paid"
        if inv["invoice_id"] in inc:
            st = "In run"
        elif r.get("history"):
            st = "Paid"
        elif eff == "rejected":
            st = "Rejected"
        elif eff == "blocked":
            st = "Received" if "LOW_CAPTURE" in codes else "Parked" if codes & {"NO_PO", "DOA_LIMIT"} else "Blocked"
        elif dec:
            st = "Approved"
        else:
            st = "Posted"
        out[inv["invoice_id"]] = st
    return out


def po_consumption(data: dict) -> list[dict]:
    """Ordered, invoiced and open value per PO. A final invoice closes the PO and releases what is left of the commitment."""
    out = []
    for po in data["purchase_orders"]:
        ordered = r2(sum(x["qty"] * x["unit_price"] for x in po["lines"]))
        invs = sorted([i for i in data["invoices"] if i.get("po_number") == po["po_number"] and i["status"] not in ("Rejected", "Cancelled")],
                      key=lambda i: (i["received_date"], i["invoice_id"]))
        invoiced = r2(sum(i["net"] for i in invs))
        final = next((i for i in invs if i.get("final_invoice")), None)
        after = [i["invoice_id"] for i in invs if final and (i["received_date"], i["invoice_id"]) > (final["received_date"], final["invoice_id"])]
        closed = final is not None or po.get("status") == "Closed"
        billed_to_close = r2(sum(i["net"] for i in invs if not after or i["invoice_id"] not in after))
        status = "Closed" if closed else "Fully invoiced" if invoiced >= ordered - 0.01 else "Partly invoiced" if invs else "Not invoiced"
        assets = sorted({x["asset"] for x in po["lines"] if x.get("account_assignment") == "Asset"})
        out.append({"po_number": po["po_number"], "vendor_id": po["vendor_id"], "currency": po.get("currency", "EUR"), "created": po["created"], "buyer": po["buyer"],
                    "ordered": ordered, "invoiced": invoiced, "open": 0.0 if closed else r2(max(ordered - invoiced, 0)),
                    "released": r2(max(ordered - billed_to_close, 0)) if closed else 0.0, "status": status, "invoices": [i["invoice_id"] for i in invs],
                    "final_invoice": final["invoice_id"] if final else None, "after_close": after, "assets": assets})
    return out


def debit_balances(data: dict) -> list[dict]:
    """Suppliers whose open credits exceed their open invoices, with a refund request drafted for review."""
    V = {v["vendor_id"]: v for v in data["vendors"]}
    inv_open = {i["invoice_id"] for i in data["invoices"] if i["status"] == "Open"}
    out = []
    for vid in sorted({c["vendor_id"] for c in data.get("credit_notes", [])}):
        cns = [c for c in data["credit_notes"] if c["vendor_id"] == vid and (not c.get("invoice_id") or c["invoice_id"] in inv_open)]
        credits = r2(-sum(c["gross"] for c in cns))
        opens = [i for i in data["invoices"] if i["vendor_id"] == vid and i["status"] == "Open"]
        open_total = r2(sum(geur(i) for i in opens))
        bal = r2(open_total - credits)
        if bal >= 0 or not cns:
            continue
        v, co = V.get(vid, {}), data["company"]
        refs = and_list([f"{c['credit_number']} ({eur(-c['gross'])})" for c in cns])
        draft = (f"To: {v.get('name', vid)} accounts\nSubject: Refund of credit balance, {co['name']}\n\n"
                 + (f"Our ledger shows credit note {cns[0]['credit_number']} of {eur(credits)}" if len(cns) == 1 else f"Our ledger shows credit notes {refs} totalling {eur(credits)}")
                 + (f", against open invoices of {eur(open_total)}. We will offset the credit against " + and_list([i["invoice_number"] for i in opens])
                    + f" and ask you to refund the remaining {eur(-bal)}" if opens else f" and no open invoices. Please refund {eur(-bal)}")
                 + f" by bank transfer to {co['bank_account'].split(' (')[0]}, quoting reference CR-{vid}. Please let us know if your records differ.")
        out.append({"vendor_id": vid, "name": v.get("name", vid), "credits": credits, "credit_notes": [c["credit_id"] for c in cns], "open_invoices": open_total,
                    "invoices": [i["invoice_id"] for i in opens], "balance": bal, "draft": draft})
    return out


def fx_realised(data: dict) -> dict:
    """Realised exchange gain or loss on paid foreign currency invoices: EUR at the rate on posting against EUR at the rate on payment."""
    V = {v["vendor_id"]: v for v in data["vendors"]}
    items = []
    for i in sorted([i for i in data["invoices"] if i.get("status") == "Paid" and i.get("currency", "EUR") != "EUR" and i.get("paid_fx_rate")],
                    key=lambda i: (i["paid_on"], i["invoice_id"])):
        posted, paid = r2(i["gross"] * i["fx_rate"]), r2(i["gross"] * i["paid_fx_rate"])
        items.append({"invoice_id": i["invoice_id"], "invoice_number": i["invoice_number"], "vendor_id": i["vendor_id"], "name": V.get(i["vendor_id"], {}).get("name", i["vendor_id"]),
                      "currency": i["currency"], "amount": i["gross"], "posting_rate": i["fx_rate"], "payment_rate": i["paid_fx_rate"], "posted_eur": posted, "paid_eur": paid,
                      "difference": r2(posted - paid), "paid_on": i["paid_on"]})
    gain = r2(sum(x["difference"] for x in items if x["difference"] > 0))
    loss = r2(-sum(x["difference"] for x in items if x["difference"] < 0))
    posted, paid = r2(sum(x["posted_eur"] for x in items)), r2(sum(x["paid_eur"] for x in items))
    journal = [{"account": GL["creditors"], "debit": posted, "credit": 0.0}, {"account": GL["bank"], "debit": 0.0, "credit": paid}]
    if gain:
        journal.append({"account": GL["fx_gain"], "debit": 0.0, "credit": gain})
    if loss:
        journal.append({"account": GL["fx_loss"], "debit": loss, "credit": 0.0})
    by_cur = {}
    for x in items:
        b = by_cur.setdefault(x["currency"], {"currency": x["currency"], "count": 0, "amount": 0.0, "difference": 0.0})
        b["count"] += 1
        b["amount"] = r2(b["amount"] + x["amount"])
        b["difference"] = r2(b["difference"] + x["difference"])
    return {"items": items, "gain": gain, "loss": loss, "net": r2(gain - loss), "journal": journal, "by_currency": list(by_cur.values())}


def agent_accuracy(data: dict) -> dict:
    """The agent's recommendation against the final human decision on closed exceptions: agreement rate and overrides by type."""
    hist = data.get("decision_history") or []
    agreed = sum(1 for h in hist if h["decision"] == h["agent_recommendation"])
    by = {}
    for h in hist:
        b = by.setdefault(h["code"], {"code": h["code"], "label": FINDING_LABELS.get(h["code"], h["code"]), "total": 0, "agreed": 0})
        b["total"] += 1
        b["agreed"] += h["decision"] == h["agent_recommendation"]
    rows = sorted(by.values(), key=lambda b: (-b["total"], b["code"]))
    for b in rows:
        b["overridden"] = b["total"] - b["agreed"]
        b["rate"] = round(b["agreed"] / b["total"], 4)
    months_ = {}
    for h in hist:
        m = months_.setdefault(h["decided_on"][:7], {"month": h["decided_on"][:7], "total": 0, "agreed": 0})
        m["total"] += 1
        m["agreed"] += h["decision"] == h["agent_recommendation"]
    trend = [{**m, "rate": round(m["agreed"] / m["total"], 4)} for m in sorted(months_.values(), key=lambda m: m["month"])]
    overrides = sorted([h for h in hist if h["decision"] != h["agent_recommendation"]], key=lambda h: (h["decided_on"], h["decision_id"]), reverse=True)
    return {"total": len(hist), "agreed": agreed, "overridden": len(hist) - agreed, "rate": round(agreed / len(hist), 4) if hist else 0.0,
            "by_code": rows, "by_month": trend, "overrides": overrides}


# ---------- period-end cut-off, VAT, retention, credit chase, root causes, supplier risk and tolerance groups (3.11) ----------
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
GL_ACCRUALS, GL_RETENTION = "220100 Accruals, services received not invoiced", "220500 Retentions payable"


def month_label(m: str) -> str:
    return f"{MONTHS[int(m[5:7]) - 1]} {m[:4]}"


def next_month(m: str) -> str:
    y, mo = int(m[:4]), int(m[5:7])
    return f"{y + mo // 12}-{mo % 12 + 1:02d}"


def prev_workday(s: str) -> str:
    d = d_(s) - timedelta(days=1)
    while d.weekday() > 4:
        d -= timedelta(days=1)
    return str(d)


def posting_period(data: dict, inv: dict) -> str:
    """Period an invoice posts to. Paid invoices posted in the month AP received them. An open invoice dated after the period end,
    or billing a later service month, posts to the next period; everything else posts to the open period."""
    c = data["company"]
    if inv.get("status", "Open") != "Open":
        return (inv.get("received_date") or inv["invoice_date"])[:7]
    sp = inv.get("service_period") or ""
    later = inv["invoice_date"] > c["period_end"] or (re.fullmatch(r"\d{4}-\d{2}", sp) is not None and sp > c["period"])
    return next_month(c["period"]) if later else c["period"]


def cutoff(data: dict) -> dict:
    """Period-end cut-off: invoices in hand that belong to the next period, and accruals for monthly services received in the period
    that have not been invoiced. Goods received not invoiced are already accrued through GR/IR."""
    c = data["company"]
    per, end = c["period"], c["period_end"]
    V = {v["vendor_id"]: v for v in data["vendors"]}
    deferred = []
    for i in data["invoices"]:
        if i.get("status", "Open") == "Open" and posting_period(data, i) != per:
            why = f"billed for {month_label(i['service_period'])}" if (i.get("service_period") or "") > per else f"dated {fd(i['invoice_date'])}, after the period end"
            deferred.append({"invoice_id": i["invoice_id"], "vendor_id": i["vendor_id"], "invoice_number": i["invoice_number"], "invoice_date": i["invoice_date"],
                             "received_date": i["received_date"], "net": i["net"], "period": next_month(per), "reason": why})
    accruals = []
    for po in data["purchase_orders"]:
        if po.get("status") == "Closed":
            continue
        for ln in po["lines"]:
            if ln.get("recurring") != "Monthly":
                continue
            billed = [i for i in data["invoices"] if i.get("po_number") == po["po_number"] and i["status"] != "Rejected" and any(x["line"] == ln["line"] for x in i["lines"])]
            if any(i.get("service_period") == per for i in billed) or sum(x["qty"] for i in billed for x in i["lines"] if x["line"] == ln["line"]) >= ln["qty"]:
                continue
            v = V.get(po["vendor_id"], {})
            accruals.append({"po_number": po["po_number"], "vendor_id": po["vendor_id"], "line": ln["line"], "description": ln["description"], "amount": r2(ln["unit_price"]),
                             "account": GL_EXPENSE.get(v.get("category", ""), "549000 Other operating costs"), "cost_centre": po.get("cost_centre") or "",
                             "last_billed": max((i.get("service_period") or "" for i in billed), default="")})
    total = r2(sum(a["amount"] for a in accruals))
    journal = [{"account": a["account"], "cost_centre": a["cost_centre"], "debit": a["amount"], "credit": 0.0, "text": f"{a['description']}, {month_label(per)}, {a['po_number']}"} for a in accruals]
    if accruals:
        journal.append({"account": GL_ACCRUALS, "cost_centre": "", "debit": 0.0, "credit": total, "text": f"Service accruals, {month_label(per)}"})
    return {"period": per, "period_label": month_label(per), "next_period": next_month(per), "next_label": month_label(next_month(per)),
            "cutoff_date": prev_workday(end), "period_end": end, "reverse_on": str(d_(end) + timedelta(days=1)),
            "deferred": deferred, "accruals": accruals, "accrual_total": total, "journal": journal}


def vat_report(data: dict, rows: list[dict]) -> dict:
    """Input VAT for the VAT3 return from AP postings in the open period, in EUR: deductible VAT by rate, reverse charge self-accounted
    on both sides (T1 and T2), EU goods (E2) and services (ES2) received. Invoices with an open VAT finding are held from the return."""
    per = data["company"]["period"]
    V = {v["vendor_id"]: v for v in data["vendors"]}
    held_codes = {"VAT_ERROR", "VAT_TREATMENT", "RCT_VAT"}
    held, by_rate, rc = [], {}, {"eu": 0.0, "rct": 0.0}
    e2 = es2 = 0.0
    count = 0
    for r in rows:
        inv = r["record"]
        if r["kind"] != "invoice" or inv["status"] == "Rejected" or (inv.get("received_date") or "")[:7] != per or posting_period(data, inv) != per:
            continue
        if any(f["code"] in held_codes for f in r["findings"]):
            held.append({"invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "vat": r2(inv["vat"] * inv.get("fx_rate", 1.0)),
                         "reason": next(FINDING_LABELS[f["code"]] for f in r["findings"] if f["code"] in held_codes)})
            continue
        count += 1
        fx = inv.get("fx_rate", 1.0)
        net = r2(inv["net"] * fx)
        v = V.get(inv["vendor_id"], {})
        treat = v.get("vat_treatment", "")
        if inv["vat"]:
            b = by_rate.setdefault(inv["vat_rate"], {"rate": inv["vat_rate"], "net": 0.0, "vat": 0.0, "count": 0})
            b["net"], b["vat"], b["count"] = r2(b["net"] + net), r2(b["vat"] + r2(inv["vat"] * fx)), b["count"] + 1
        else:
            kind = "rct" if inv.get("relevant_contract") else "eu" if treat.startswith("Reverse charge") else None
            if kind:
                rc[kind] = r2(rc[kind] + ((round(inv["net"] * 100) * round(RC_RATE[kind] * 1000) + 500) // 1000) / 100 * fx)
            if treat.startswith("Reverse charge (EU goods"):
                e2 = r2(e2 + net)
            elif treat.startswith("Reverse charge"):
                es2 = r2(es2 + net)
    rates = sorted(by_rate.values(), key=lambda b: -b["rate"])
    input_vat = r2(sum(b["vat"] for b in rates))
    rc_total = r2(rc["eu"] + rc["rct"])
    return {"period": per, "period_label": month_label(per), "vat_period": f"{month_label(per)[:-5]} and {month_label(next_month(per))} (bi-monthly), {month_label(per)} to date",
            "by_rate": rates, "input_vat": input_vat, "reverse_charge": {"eu": rc["eu"], "rct": rc["rct"], "total": rc_total},
            "t1": rc_total, "t2": r2(input_vat + rc_total), "e2": e2, "es2": es2, "invoices": count, "held": held, "held_vat": r2(sum(h["vat"] for h in held))}


def retention_pct(data: dict, inv: dict) -> float:
    po = next((p for p in data["purchase_orders"] if p["po_number"] == inv.get("po_number")), None)
    lines = {x["line"] for x in inv["lines"]}
    return max((ln.get("retention_pct", 0.0) for ln in (po or {}).get("lines", []) if ln["line"] in lines), default=0.0)


def retentions(data: dict, p: dict | None = None) -> list[dict]:
    """Retention ledger for construction contracts: retention held on stage payments already made, the amount held in this run,
    and the release terms (half at practical completion, half after the defects liability period)."""
    out = []
    run = {x["invoice_id"]: x for x in (p or {}).get("included", [])}
    for po in data["purchase_orders"]:
        for ln in po["lines"]:
            pct = ln.get("retention_pct")
            if not pct:
                continue
            invs = [i for i in data["invoices"] if i.get("po_number") == po["po_number"] and i["status"] != "Rejected" and any(x["line"] == ln["line"] for x in i["lines"])]
            paid = [i for i in invs if i["status"] == "Paid"]
            held = r2(sum(r2(i["net"] * i.get("fx_rate", 1.0) * pct) for i in paid))
            this = r2(sum(run[i["invoice_id"]].get("retention", 0.0) for i in invs if i["invoice_id"] in run))
            contract = r2(ln["qty"] * ln["unit_price"])
            out.append({"po_number": po["po_number"], "vendor_id": po["vendor_id"], "line": ln["line"], "description": ln["description"], "pct": pct, "contract": contract,
                        "invoiced": r2(sum(i["net"] for i in invs)),
                        "stages": [{"invoice_id": i["invoice_id"], "invoice_number": i["invoice_number"], "period": i.get("service_period") or "",
                                    "net": i["net"], "retention": r2(i["net"] * pct), "status": "Paid" if i["status"] == "Paid" else "In this run" if i["invoice_id"] in run else "Open"} for i in invs],
                        "held": held, "this_run": this, "total_held": r2(held + this), "full": r2(contract * pct), "release_completion": r2(contract * pct / 2),
                        "release_terms": ln.get("retention_terms") or "Half at practical completion, half after the defects liability period", "account": GL_RETENTION})
    return out


def credit_chase(data: dict, config: dict | None = None) -> list[dict]:
    """Credit notes requested from suppliers: received (matched to a credit note), awaiting, or due for a chase after the chase period."""
    c = {**DEFAULTS, **(config or {})}
    today = data["company"]["as_of"][:10]
    V = {v["vendor_id"]: v for v in data["vendors"]}
    inv = {i["invoice_id"]: i for i in data["invoices"]}
    out = []
    for q in data.get("credit_requests", []):
        i = inv.get(q["invoice_id"], {})
        cn = next((n for n in data.get("credit_notes", []) if n["vendor_id"] == q["vendor_id"] and n["date"] >= q["requested_on"]
                   and (n.get("invoice_id") == q["invoice_id"] or (n.get("reference") and n["reference"] == i.get("invoice_number")))), None)
        age = days(q["requested_on"], today)
        due = str(d_(q["requested_on"]) + timedelta(days=int(c["CREDIT_CHASE_DAYS"])))
        state = "Received" if cn else "Chase due" if age >= c["CREDIT_CHASE_DAYS"] else "Awaiting credit note"
        v = V.get(q["vendor_id"], {})
        draft = "" if cn else (f"Subject: Credit note outstanding for invoice {i.get('invoice_number', q['invoice_id'])}\n\nDear {v.get('name', '')} accounts team,\n\n"
                               f"On {fd(q['requested_on'])} we asked for a credit note of {eur(q['amount'])} against invoice {i.get('invoice_number', '')} ({q['reason'].lower()}). "
                               f"We have not received it yet. Please issue the credit note quoting the invoice number, or tell us if you disagree.\n\n"
                               f"Kind regards,\nAccounts Payable, {data['company']['name']}")
        out.append({**q, "state": state, "age": age, "chase_on": due, "credit_id": cn["credit_id"] if cn else "", "credit_date": cn["date"] if cn else "", "draft": draft})
    return sorted(out, key=lambda x: ({"Chase due": 0, "Awaiting credit note": 1, "Received": 2}[x["state"]], x["requested_on"]))


UPSTREAM = {
    "QTY_VARIANCE": "Goods receipts posted late. Agree with the warehouse that receipts are posted within one working day of delivery.",
    "NO_RECEIPT": "Goods receipts or service entries missing. Remind requesters to confirm services when the work is done.",
    "PRICE_VARIANCE": "PO prices out of date. Buyers to update PO prices when contract prices change.",
    "DUPLICATE": "Suppliers send copies and reminders. Ask suppliers to send invoices once, through PEPPOL or the AP mailbox only.",
    "NO_PO": "Purchases made without a PO. Enforce the no PO, no pay policy with budget holders.",
    "VENDOR_MISMATCH": "Invoices quote the wrong PO. Ask suppliers to quote the PO number from the order.",
    "PAYMENT_TERMS": "Supplier invoice templates show old terms. Ask suppliers to correct their templates.",
}


def exception_pareto(data: dict, rows: list[dict]) -> dict:
    """Exceptions by cause and by supplier, closed (decision history) and open, with the cumulative share and the upstream fix."""
    vend = {i["invoice_id"]: i["vendor_id"] for i in data["invoices"]}
    vend.update({x["change_id"]: x["vendor_id"] for x in data.get("vendor_changes", [])})
    items = [(h["code"], vend.get(h["item_id"]), h["decided_on"][:7]) for h in data.get("decision_history", [])]
    items += [(f["code"], r["record"].get("vendor_id"), "open") for r in rows if r["findings"] for f in r["findings"][:1]]
    total = len(items)

    def rank(key, label):
        cnt: dict = {}
        for it in items:
            k = key(it)
            if k:
                cnt[k] = cnt.get(k, 0) + 1
        out, cum = [], 0
        for k, n in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])):
            cum += n
            out.append({"key": k, "label": label(k), "count": n, "share": round(n / total, 4), "cumulative": round(cum / total, 4)})
        return out
    V = {v["vendor_id"]: v["name"] for v in data["vendors"]}
    causes = rank(lambda it: it[0], lambda k: FINDING_LABELS.get(k, k))
    for x in causes:
        x["upstream"] = UPSTREAM.get(x["key"], "")
    top = [x for x in causes if x["cumulative"] <= 0.8] or causes[:1]
    return {"total": total, "by_cause": causes, "by_supplier": rank(lambda it: it[1], lambda k: V.get(k, k))[:10],
            "vital_few": len(top), "vital_share": top[-1]["cumulative"] if top else 0.0}


def supplier_risk(data: dict, rows: list[dict], config: dict | None = None) -> list[dict]:
    """One risk score per supplier from screening, bank changes, Verification of Payee, onboarding checks, dormancy and open findings.
    High (50 or more) and medium (20 or more) suppliers are reviewed before the next run."""
    c = {**DEFAULTS, **(config or {})}
    today = data["company"]["as_of"][:10]
    watch = (data.get("watchlist") or {}).get("entries", [])
    by_v: dict = {}
    for r in rows:
        vid = r["record"].get("vendor_id")
        if vid:
            by_v.setdefault(vid, []).extend(r["findings"])
    out = []
    for v in data["vendors"]:
        why: list[dict] = []

        def add(n, text, why=why):
            why.append({"points": n, "reason": text})
        sc = max((similarity(v["name"], e["name"]) for e in watch), default=0.0)
        if sc >= c["SCREEN_THRESHOLD"]:
            add(40, f"Watch list name match of {sc * 100:g}%")
        if v.get("bank_last_changed") and 0 <= days(v["bank_last_changed"], today) <= 90:
            add(15, f"Bank details changed on {fd(v['bank_last_changed'])}")
        codes = [f["code"] for f in by_v.get(v["vendor_id"], [])]
        for code, n, text in (("VOP_NO_MATCH", 20, "Verification of Payee: no match"), ("VOP_CLOSE", 10, "Verification of Payee: close match"),
                              ("BANK_MISMATCH", 25, "Invoice quoted a bank account not on file"), ("VIES_INVALID", 15, "VAT number not valid on VIES"),
                              ("NO_BANK_LETTER", 10, "No bank letter on file"), ("DORMANT_SUPPLIER", 20, f"Dormant for {c['DORMANT_MONTHS']:g} months or more"),
                              ("DUPLICATE_VENDOR", 15, "Second supplier record with the same VAT number"), ("QUERY_SENDER", 20, "Query from an address not on file"),
                              ("SPOOFED_SENDER", 25, "Payment request impersonating the supplier"), ("QUERY_BANK_CHANGE", 20, "Bank change requested by email"),
                              ("DUPLICATE", 5, "Duplicate invoice submitted")):
            if code in codes:
                add(n, text)
        crit = sum(1 for f in by_v.get(v["vendor_id"], []) if f["severity"] == "critical")
        if crit:
            add(min(10 * crit, 20), f"{crit} critical {'finding' if crit == 1 else 'findings'} open")
        score = min(sum(w["points"] for w in why), 100)
        out.append({"vendor_id": v["vendor_id"], "name": v["name"], "score": score, "band": "High" if score >= 50 else "Medium" if score >= 20 else "Low",
                    "factors": why, "open_findings": len(codes)})
    return sorted(out, key=lambda x: (-x["score"], x["vendor_id"]))
