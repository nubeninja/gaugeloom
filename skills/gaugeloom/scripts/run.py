#!/usr/bin/env python3
"""gaugeloom command line. Offline only: reads IaC files, never calls AWS.

run.py inventory IAC... [--format opentofu] [--layout terragrunt] [--param KEY=VALUE] -o inventory.json
                                                     (Terragrunt: one plan or state JSON per unit, or UNIT=path)
run.py units REPO_DIR                                (lists Terragrunt units by file existence; prints the plan commands)
run.py questions (inventory.json | --no-iac) [--hints openapi.yaml README.md] [--answers answers.yaml] -o OUT_DIR
run.py design inventory.json answers.yaml -o OUT_DIR [--budget 15] [--preview] [--force]
run.py learn OUT_DIR edits.json [--generalize]       (edits.json comes from the preview's Export edits button)
run.py check OUT_DIR
run.py all IAC... --answers answers.yaml -o OUT_DIR [--approved]
                                                     (inventory + design + check; preview only unless --approved)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402
from gaugeloom import check, design, facts, generate, hints, inventory, learn, questions  # noqa: E402


def _inv(args) -> dict:
    params = dict(p.split("=", 1) for p in (args.param or []))
    return inventory.build_inventory(args.iac, parameters=params or None, fmt=args.format, layout=getattr(args, "layout", None))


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


def cmd_units(args) -> int:
    root = Path(args.repo)
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 2
    skip = {".terragrunt-cache", ".terraform", ".git", "node_modules"}
    units = sorted({p.parent.relative_to(root) for p in root.rglob("terragrunt.hcl") if not skip & set(p.parts) and p.parent != root})
    if not units:
        print("no terragrunt.hcl found below this directory: not a Terragrunt repo, or pass the plan JSON directly")
        return 0
    print(f"{len(units)} Terragrunt units (found by file name only, no HCL is read):")
    for u in units:
        print(f"  {u}")
    print(
        "\nOne plan JSON per unit gives the engine real values. Ask the user before planning, as it needs credentials:\n"
        "  terragrunt run --all plan --out-dir ./tfplans --json-out-dir ./tfplans      (check the flags with `terragrunt run --help`)\n"
        "  or per unit: cd <unit> && terragrunt run -- plan -out=tf.plan && terragrunt run -- show -json tf.plan > plan.json\n"
        "Then: run.py inventory UNIT=plan.json UNIT2=plan2.json -o inventory.json"
    )
    return 0


def cmd_questions(args) -> int:
    if args.no_iac == (args.inventory is not None):
        print("error: pass an inventory.json or --no-iac (core questions before the IaC is read), not both", file=sys.stderr)
        return 2
    inv = inventory.empty() if args.no_iac else json.loads(Path(args.inventory).read_text())
    h = hints.read_hints(args.hints or [])
    fa = facts.compute(inv, h)
    fa["tier2_suggestion_count"] = len(design.tier2_candidates(inv, design.load_map()))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if args.answers:
        apath = Path(args.answers)
        answers = yaml.safe_load(apath.read_text()) or {}
        fus = questions.follow_ups(answers, facts=fa)
        # Questions the IaC made applicable after an early --no-iac round, within what is left of the cap of 10.
        settled = {k for k in answers if not k.startswith("_")}
        new = questions.select(fa, answered=settled, cap=max(0, questions.ROUND1_CAP - len(settled))) if not args.no_iac else None
        if new and (new["questions"] or new["assumed_defaults"]):
            added = questions.answers_template(new)
            answers.update(added)
            answers["_unanswered"] = sorted(set(answers.get("_unanswered") or []) | set(added))
            apath.write_text(generate.dump_yaml(answers))
        doc = {"round": 2, "questions": fus}
        if new:
            doc.update(
                {"from_iac": new["questions"], "assumed_defaults": new["assumed_defaults"], "inferred_from_iac": new["inferred_from_iac"]}
            )
        (out / "questions-round2.yaml").write_text(generate.dump_yaml(doc))
        n_new = len(new["questions"]) if new else 0
        print(f"round 2: {len(fus)} follow-up(s), {n_new} question(s) from the IaC -> {out / 'questions-round2.yaml'}")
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


def _edited_files(out: Path) -> list[str]:
    """Generated code files whose content no longer matches what the last run wrote."""
    p = out / "design.json"
    if not p.exists():
        return []
    import hashlib  # noqa: PLC0415

    old = json.loads(p.read_text()).get("file_hashes") or {}
    return [rel for rel, h in old.items() if (out / rel).exists() and hashlib.sha256((out / rel).read_bytes()).hexdigest() != h]


def _design(
    inv: dict, answers_path: str, out: Path, budget: int | None, region: str | None = None, preview: bool = False, force: bool = False
) -> int:
    edited = _edited_files(out)
    if edited and not force:
        print(
            f"error: you edited generated files ({', '.join(edited)}); a re-run would overwrite them. Move them aside or pass --force.",
            file=sys.stderr,
        )
        return 2
    if region and not inv.get("regions"):
        inv["regions"] = [region]
    answers = yaml.safe_load(Path(answers_path).read_text()) or {}
    unanswered = answers.pop("_unanswered", []) or []
    answers["_assumed"] = [f"{q}: {json.dumps(answers.get(q), default=str)}" for q in unanswered if q in answers]
    mmap = design.load_map()
    d = design.design(inv, answers, mmap, budget, overrides=learn.load_overrides(out))
    written = generate.write_all(
        d, out, mmap, inventory=inv, answers={k: v for k, v in answers.items() if k != "_assumed"}, preview_only=preview
    )
    sev = {}
    for a in d["alerts"]:
        sev[a["severity"]] = sev.get(a["severity"], 0) + 1
    print(
        f"design: {len(d['alerts'])} alerts {sev}, {len(d['dropped_for_budget'])} left on dashboards by the budget, "
        f"{len(d['journeys'])} journeys, {len(d['tier2'])} Tier 2 suggestions, {len(d['params'])} parameters to fill"
    )
    for f in written:
        print(f"  wrote {out / f}")
    rc = _check(out)
    if preview:
        dash = (out / "preview" / "dashboard.html").resolve()
        print(f"preview: {dash}")
        print("next: open the preview for the user and ask for approval; no code is written until they approve")
    return rc


def cmd_design(args) -> int:
    inv = json.loads(Path(args.inventory).read_text())
    return _design(inv, args.answers, Path(args.output), args.budget, args.region, args.preview, args.force)


def cmd_learn(args) -> int:
    out = Path(args.output)
    d = json.loads((out / "design.json").read_text())
    edits = json.loads(Path(args.edits).read_text())
    ov, changed, suggestions = learn.apply_edits(learn.load_overrides(out), edits, d, args.generalize)
    (out / "overrides.yaml").write_text("# Your edits from the preview. Re-run design to apply them.\n" + generate.dump_yaml(ov))
    print(f"recorded {len(changed)} change(s) -> {out / 'overrides.yaml'}")
    for c in changed:
        print(f"  {c}")
    for s in suggestions:
        print(f"worth a look: {s}")
    print("next: re-run design (add --preview to review again before code is written)")
    return 0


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
    # The preview is the approval gate: code is written only with --approved.
    return _design(inv, args.answers, Path(args.output), args.budget, args.region, preview=not args.approved, force=args.force)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="gaugeloom", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def iac_args(sp):
        sp.add_argument("iac", nargs="+", help="CloudFormation template, cdk.out directory, or Terraform/OpenTofu plan or state JSON")
        sp.add_argument("--format", choices=["opentofu"], help="label a plan JSON as OpenTofu")
        sp.add_argument("--param", action="append", help="CloudFormation parameter value KEY=VALUE (overrides defaults)")
        sp.add_argument(
            "--layout",
            choices=["terragrunt"],
            help="treat each plan or state JSON as one Terragrunt unit (detected from terragrunt.hcl too)",
        )

    sp = sub.add_parser("inventory")
    iac_args(sp)
    sp.add_argument("-o", "--output", default="inventory.json")
    sp.set_defaults(fn=cmd_inventory)

    sp = sub.add_parser("units")
    sp.add_argument("repo", help="repository root; lists Terragrunt units and prints the plan commands")
    sp.set_defaults(fn=cmd_units)

    sp = sub.add_parser("questions")
    sp.add_argument("inventory", nargs="?")
    sp.add_argument("--no-iac", action="store_true", help="ask the core questions now, before the IaC is read")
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
    sp.add_argument("--preview", action="store_true", help="write the review files only; generate code after approval")
    sp.add_argument("--force", action="store_true", help="overwrite generated files even if you edited them")
    sp.set_defaults(fn=cmd_design)

    sp = sub.add_parser("learn")
    sp.add_argument("output")
    sp.add_argument("edits")
    sp.add_argument("--generalize", action="store_true", help="apply each change to every alert on the same resource type and metric")
    sp.set_defaults(fn=cmd_learn)

    sp = sub.add_parser("check")
    sp.add_argument("output")
    sp.set_defaults(fn=cmd_check)

    sp = sub.add_parser("all")
    iac_args(sp)
    sp.add_argument("--answers", required=True)
    sp.add_argument("-o", "--output", default="gaugeloom-out")
    sp.add_argument("--budget", type=int)
    sp.add_argument("--region", help="AWS region when the IaC does not pin one (CloudFormation, CDK)")
    sp.add_argument("--approved", action="store_true", help="the user approved the preview: write the code too")
    sp.add_argument("--force", action="store_true", help="overwrite generated files even if you edited them")
    sp.set_defaults(fn=cmd_all)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except (ValueError, FileNotFoundError, yaml.YAMLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
