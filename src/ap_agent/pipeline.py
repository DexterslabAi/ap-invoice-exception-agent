"""End-to-end run: generate data, run the controls and the agent, write results for the web app.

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
from .engine import CHECK_LABELS, Engine, position, proposal
from .excel_io import export_template
from .tools import APTools

ROOT = Path(__file__).resolve().parents[2]


def run(live: bool = False) -> dict:
    data = write_dataset(ROOT / "data")
    engine = Engine(data)
    agent = make_agent(APTools(data, engine), live)
    rows = engine.run()
    for r in rows:
        r["agent"] = agent.triage(r) if r["findings"] else None
    result = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "agent_mode": agent.mode, "company": data["company"],
        "check_labels": CHECK_LABELS, "position": position(data, rows), "proposal": proposal(data, rows),
        "rows": [{k: r[k] for k in ("item_id", "kind", "checks", "findings", "severity", "impact", "agent")} for r in rows],
    }
    (ROOT / "data" / "results.json").write_text(json.dumps(result, indent=1))
    # The web app runs the same rules in the browser, so it ships the raw data set, not the results.
    (ROOT / "docs" / "sample-data.js").write_text("window.AP_SAMPLE = " + json.dumps(data) + ";\n")
    export_template(data, ROOT / "docs" / "ap-data-template.xlsx")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true", help="use Claude for the investigation (needs ANTHROPIC_API_KEY)")
    r = run(live=p.parse_args().live)
    pos, prop = r["position"], r["proposal"]
    print(f"[{r['agent_mode']}] {pos['flagged']} exceptions | open AP EUR {pos['open_gross']:,.2f} | DPO {pos['dpo']} | "
          f"run {prop['run_id']} EUR {prop['total']:,.2f} to {prop['payments']} suppliers, {len(prop['excluded'])} blocked")
