#!/usr/bin/env python3
"""gaugeloom command line. Offline only: reads IaC files, never calls AWS.

run.py inventory IAC... [--format opentofu] [--param KEY=VALUE] -o inventory.json
run.py questions inventory.json [--hints openapi.yaml README.md] [--answers answers.yaml] -o OUT_DIR
run.py design inventory.json answers.yaml -o OUT_DIR [--budget 15]
run.py check OUT_DIR
run.py all IAC... --answers answers.yaml -o OUT_DIR      (inventory + design + check)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402
from gaugeloom import check, design, facts, generate, hints, inventory, questions  # noqa: E402


def _inv(args) -> dict:
    params = dict(p.split("=", 1) for p in (args.param or []))
    return inventory.build_inventory(args.iac, parameters=params or None, fmt=args.format)


def cmd_inventory(args) -> int:
    inv = _inv(args)
    Path(args.output).write_text(json.dumps(inv, indent=1, default=str) + "\n")
    print(
        f"inventory: {len(inv['resources'])} resources, {len(inv['relations'])} relations, {len(inv['routes'])} routes "
        f"({inv['source']['format']}); unresolved: {len(inv['unresolved'])}; unsupported: {len(inv['unsupported'])}"
    )
    for w in inv["warnings"]:
        print(f"warning: {w}")
    return 0


def cmd_questions(args) -> int:
    inv = json.loads(Path(args.inventory).read_text())
    h = hints.read_hints(args.hints or [])
    fa = facts.compute(inv, h)
    fa["tier2_suggestion_count"] = len(design.tier2_candidates(inv, design.load_map()))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if args.answers:
        answers = yaml.safe_load(Path(args.answers).read_text()) or {}
        fus = questions.follow_ups(answers, facts=fa)
        (out / "questions-round2.yaml").write_text(generate.dump_yaml({"round": 2, "questions": fus}))
        print(f"round 2: {len(fus)} follow-up question(s) -> {out / 'questions-round2.yaml'}")
        return 0
    sel = questions.select(fa)
    (out / "questions.yaml").write_text(generate.dump_yaml(sel))
    tmpl = questions.answers_template(sel)
    tmpl["_unanswered"] = sorted(tmpl)
    (out / "answers.yaml").write_text(
        "# gaugeloom answers. Replace defaults with the user's answers and remove each answered id\n"
        "# from _unanswered; anything left there is reported as an assumption.\n" + generate.dump_yaml(tmpl)
    )
    print(f"round 1: {len(sel['questions'])} question(s), {len(sel['assumed_defaults'])} more on defaults -> {out / 'questions.yaml'}")
    print(f"answers template -> {out / 'answers.yaml'}")
    return 0


def _design(inv: dict, answers_path: str, out: Path, budget: int | None, region: str | None = None) -> int:
    if region and not inv.get("regions"):
        inv["regions"] = [region]
    answers = yaml.safe_load(Path(answers_path).read_text()) or {}
    unanswered = answers.pop("_unanswered", []) or []
    answers["_assumed"] = [f"{q}: {json.dumps(answers.get(q), default=str)}" for q in unanswered if q in answers]
    mmap = design.load_map()
    d = design.design(inv, answers, mmap, budget)
    written = generate.write_all(d, out, mmap, inventory=inv, answers={k: v for k, v in answers.items() if k != "_assumed"})
    sev = {}
    for a in d["alerts"]:
        sev[a["severity"]] = sev.get(a["severity"], 0) + 1
    print(
        f"design: {len(d['alerts'])} alerts {sev}, {len(d['dropped_for_budget'])} left on dashboards by the budget, "
        f"{len(d['journeys'])} journeys, {len(d['tier2'])} Tier 2 suggestions, {len(d['params'])} parameters to fill"
    )
    for f in written:
        print(f"  wrote {out / f}")
    return _check(out)


def cmd_design(args) -> int:
    inv = json.loads(Path(args.inventory).read_text())
    return _design(inv, args.answers, Path(args.output), args.budget, args.region)


def _check(out: Path) -> int:
    d = json.loads((out / "design.json").read_text())
    mmap = design.load_map()
    e1, w1 = check.check_design(d, mmap)
    e2, w2 = check.check_files(out, d)
    for w in w1 + w2:
        print(f"check warning: {w}")
    for e in e1 + e2:
        print(f"check ERROR: {e}")
    print("checks: " + ("PASS" if not (e1 + e2) else f"FAIL ({len(e1 + e2)} errors)"))
    return 1 if (e1 + e2) else 0


def cmd_check(args) -> int:
    return _check(Path(args.output))


def cmd_all(args) -> int:
    inv = _inv(args)
    return _design(inv, args.answers, Path(args.output), args.budget, args.region)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="gaugeloom", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def iac_args(sp):
        sp.add_argument("iac", nargs="+", help="CloudFormation template, cdk.out directory, or Terraform/OpenTofu plan JSON")
        sp.add_argument("--format", choices=["opentofu"], help="label a plan JSON as OpenTofu")
        sp.add_argument("--param", action="append", help="CloudFormation parameter value KEY=VALUE (overrides defaults)")

    sp = sub.add_parser("inventory")
    iac_args(sp)
    sp.add_argument("-o", "--output", default="inventory.json")
    sp.set_defaults(fn=cmd_inventory)

    sp = sub.add_parser("questions")
    sp.add_argument("inventory")
    sp.add_argument("--hints", nargs="*")
    sp.add_argument("--answers", help="answers.yaml from round 1, to compute follow-ups")
    sp.add_argument("-o", "--output", default="gaugeloom-out")
    sp.set_defaults(fn=cmd_questions)

    sp = sub.add_parser("design")
    sp.add_argument("inventory")
    sp.add_argument("answers")
    sp.add_argument("-o", "--output", default="gaugeloom-out")
    sp.add_argument("--budget", type=int)
    sp.add_argument("--region", help="AWS region when the IaC does not pin one (CloudFormation, CDK)")
    sp.set_defaults(fn=cmd_design)

    sp = sub.add_parser("check")
    sp.add_argument("output")
    sp.set_defaults(fn=cmd_check)

    sp = sub.add_parser("all")
    iac_args(sp)
    sp.add_argument("--answers", required=True)
    sp.add_argument("-o", "--output", default="gaugeloom-out")
    sp.add_argument("--budget", type=int)
    sp.add_argument("--region", help="AWS region when the IaC does not pin one (CloudFormation, CDK)")
    sp.set_defaults(fn=cmd_all)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except (ValueError, FileNotFoundError, yaml.YAMLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
