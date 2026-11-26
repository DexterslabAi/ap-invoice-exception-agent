"""End-to-end run: generate data, match, triage, write results for the UI.

    python -m ap_agent.pipeline            # offline agent, no API key needed
    python -m ap_agent.pipeline --live     # Claude agent (needs ANTHROPIC_API_KEY)
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from .agent import make_agent
from .data_gen import write_dataset
from .engine import CHECK_LABELS, MatchEngine
from .excel_io import export_template
from .tools import APTools

ROOT = Path(__file__).resolve().parents[2]

# Baseline assumptions for the business case, shown in the UI and README.
MANUAL_MINUTES_PER_EXCEPTION = 14
AGENT_MINUTES_PER_EXCEPTION = 3


def run(live: bool = False) -> dict:
    data = write_dataset(ROOT / "data")
    engine = MatchEngine(data)
    tools = APTools(data, engine)
    agent = make_agent(tools, live)

    rows = []
    for inv in data["invoices"]:
        res = engine.evaluate(inv)
        vendor = engine.vendors[inv["vendor_id"]]
        po = engine.pos.get(inv["po_number"]) if inv.get("po_number") else None
        grn = engine.grns.get(inv["po_number"]) if po else None
        row = {
            "invoice": inv, "vendor": vendor, "po": po, "grn": grn,
            "match": res.to_dict(),
            "agent": agent.triage(inv, res) if res.status == "exception" else None,
        }
        rows.append(row)

    exc_rows = [r for r in rows if r["match"]["status"] == "exception"]
    kpis = {
        "invoices": len(rows),
        "invoice_value": round(sum(r["invoice"]["gross"] for r in rows), 2),
        "auto_approved": len(rows) - len(exc_rows),
        "exceptions": len(exc_rows),
        "value_at_risk": round(sum(r["match"]["value_at_risk"] for r in exc_rows), 2),
        "blocked_fraud": sum(1 for r in exc_rows if r["agent"]["payment_decision"] == "Block"),
        "hours_saved": round(len(exc_rows) * (MANUAL_MINUTES_PER_EXCEPTION - AGENT_MINUTES_PER_EXCEPTION) / 60, 1),
        "touchless_rate": round((len(rows) - len(exc_rows)) / len(rows), 3),
    }
    result = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "agent_mode": agent.mode,
        "company": data["company"],
        "check_labels": CHECK_LABELS,
        "assumptions": {"manual_minutes": MANUAL_MINUTES_PER_EXCEPTION, "agent_minutes": AGENT_MINUTES_PER_EXCEPTION},
        "kpis": kpis,
        "rows": rows,
    }
    (ROOT / "data" / "results.json").write_text(json.dumps(result, indent=2))
    # The web app runs the same rules in the browser, so it ships the raw data set, not results.
    (ROOT / "docs" / "sample-data.js").write_text("window.AP_SAMPLE = " + json.dumps(data) + ";\n")
    export_template(data, ROOT / "docs" / "ap-data-template.xlsx")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true", help="use Claude for triage (needs ANTHROPIC_API_KEY)")
    r = run(live=p.parse_args().live)
    k = r["kpis"]
    print(f"[{r['agent_mode']}] {k['invoices']} invoices | {k['auto_approved']} auto-approved | "
          f"{k['exceptions']} exceptions | EUR {k['value_at_risk']:,.2f} at risk | {k['blocked_fraud']} blocked")
