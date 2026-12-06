"""Turn the edits a user made in the preview into overrides.yaml, and flag only the edits that matter.

Edits are limited to threshold, severity and on/off, so an edit can never introduce a metric name the
metric map has not verified. Impact checks are deterministic and few; everything else is accepted silently.
"""

from __future__ import annotations

from pathlib import Path

import yaml

MAX_SUGGESTIONS = 3
PERCENT_WORDS = ("Utilization", "Percent", "Percentage")


def load_overrides(out: Path) -> dict:
    p = out / "overrides.yaml"
    return (yaml.safe_load(p.read_text()) or {}) if p.exists() else {}


def _impact(a: dict, edit: dict, oncall: str) -> list[str]:
    """Why this edit deserves a word, if it does. Cosmetic or harmless edits return nothing."""
    out = []
    thr = edit.get("threshold")
    if thr is not None and a["type"] == "metric":
        pct = any(w in a["metric"] for w in PERCENT_WORDS)
        if thr < 0 or (pct and thr > 100):
            out.append(f"{a['title']}: threshold {thr:g} can never be reached for {a['metric']}, so it will never fire.")
        elif a["severity"] == "page" and not a["comparison"].startswith("Less") and a["threshold"] and thr > 3 * a["threshold"]:
            out.append(
                f"{a['title']}: threshold raised from {a['threshold']:g} to {thr:g} (over 3x). A page that rarely fires may miss "
                "a real problem; consider keeping a ticket alert at the old value."
            )
    if edit.get("disabled") and (a["class"] == "symptom" or a["type"] == "slo_burn"):
        out.append(
            f"{a['title']}: this alert watches what users feel. Turning it off leaves that journey unwatched; Digest keeps it on the dashboard without notifying."
        )
    if edit.get("severity") == "page" and oncall == "nobody":
        out.append(f"{a['title']}: set to Page, but you said nobody is on call. Nobody will see it; Ticket is more honest.")
    return out


def apply_edits(overrides: dict, edits: dict, design: dict, generalize: bool = False) -> tuple[dict, list[str], list[str]]:
    """Merge exported edits into overrides. Returns (overrides, what changed, impact suggestions)."""
    by_id = {a["id"]: a for a in design["alerts"]}
    ov = {"alerts": dict(overrides.get("alerts") or {}), "rules": list(overrides.get("rules") or [])}
    changed, suggestions = [], []
    oncall = str(design.get("oncall", ""))
    for aid, edit in (edits.get("alerts") or {}).items():
        a = by_id.get(aid)
        if not a:
            changed.append(f"{aid}: not in this design, ignored")
            continue
        clean = {k: v for k, v in edit.items() if k in ("threshold", "severity", "disabled")}
        if clean.get("severity") not in (None, "page", "ticket", "digest"):
            clean.pop("severity")
        if "threshold" in clean and a["type"] != "metric":
            clean.pop("threshold")
        if not clean:
            continue
        ov["alerts"].setdefault(aid, {}).update(clean)
        changed.append(f"{a['title']}: " + ", ".join(f"{k} -> {v}" for k, v in clean.items()))
        suggestions += _impact(a, clean, oncall)
        if generalize and a["type"] == "metric" and not clean.get("disabled"):
            rule = {"kind": a["kind"], "metric": a["metric"]}
            if "threshold" in clean and a["threshold"]:
                rule["threshold_scale"] = round(clean["threshold"] / a["threshold"], 3)
            if "severity" in clean:
                rule["severity"] = clean["severity"]
            if len(rule) > 2:
                ov["rules"] = [r for r in ov["rules"] if (r["kind"], r["metric"]) != (rule["kind"], rule["metric"])] + [rule]
                changed.append(f"  learned: every {a['kind'].replace('_', ' ')} {a['metric']} alert follows this change")
    return {k: v for k, v in ov.items() if v}, changed, suggestions[:MAX_SUGGESTIONS]
