"""How the user's IaC names and tags things, so generated code looks like theirs.

The readers record raw samples (``inventory["conventions_raw"]``): the resolved name of each
resource with the ``var.`` and ``local.`` references that built it (Terraform) or the leading
``${Param}`` chain of its ``Fn::Sub`` / ``Fn::Join`` (CloudFormation), and the tags each resource
sets, plus whether the AWS provider has ``default_tags``. Nothing here parses HCL.

``detect`` turns the samples into conventions and ``naming`` into the concrete names and tag
blocks the generators use. Generated resources never carry the tool's name in a name or
identifier. They carry one tag, ``MadeUsing = gaugeloom``, next to the tags the user's resources
already set.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

MADE_USING_KEY = "MadeUsing"
MADE_USING_VALUE = "gaugeloom"

# Words used for the generated resources. None of them is the tool's name.
TOPIC_WORDS = ("alerts", "page"), ("alerts", "ticket")
DASHBOARD_WORDS = ("overview",)

_UNRESOLVED = "<unresolved"


def new_raw() -> dict:
    return {"names": [], "tags": [], "default_tags": False, "variables": [], "var_values": {}}


def merge_raw(into: dict, other: dict) -> None:
    into["names"].extend(other.get("names") or [])
    into["tags"].extend(other.get("tags") or [])
    into["default_tags"] = bool(into["default_tags"] or other.get("default_tags"))
    into["variables"] = sorted(set(into["variables"]) | set(other.get("variables") or []))
    into["var_values"].update(other.get("var_values") or {})


def norm_ref(ref: str) -> str | None:
    """`var.project` or `local.name_prefix` from a Terraform reference, else None (resource attributes are not names)."""
    parts = ref.split(".")
    if len(parts) >= 2 and parts[0] in ("var", "local"):
        return ".".join(parts[:2])
    return None


def refs_of(expr: Any) -> list[str]:
    found: set[str] = set()
    if isinstance(expr, dict):
        for ref in expr.get("references") or []:
            n = norm_ref(ref)
            if n:
                found.add(n)
    return sorted(found)


def cfn_lead(raw: Any) -> str | None:
    """The leading `${Param}-${Param}` chain of a CloudFormation name, e.g. `${Project}-${Environment}`."""
    if isinstance(raw, dict) and "Fn::Sub" in raw:
        s = raw["Fn::Sub"]
        s = s[0] if isinstance(s, list) and s else s
        if isinstance(s, str):
            m = re.match(r"^((?:\$\{[^}!]+\}[-_]?)+)", s)
            if m:
                return m.group(1).rstrip("-_") or None
    if isinstance(raw, dict) and "Fn::Join" in raw:
        try:
            sep, parts = raw["Fn::Join"]
        except (TypeError, ValueError):
            return None
        lead = []
        for p in parts:
            if isinstance(p, dict) and set(p) == {"Ref"}:
                lead.append("${" + str(p["Ref"]) + "}")
            else:
                break
        if lead:
            return str(sep).join(lead)
    return None


def _known(v: Any) -> bool:
    return isinstance(v, str) and bool(v) and not v.startswith(_UNRESOLVED) and "<" not in v[:1]


def _separator(names: list[str]) -> str:
    dash = sum(n.count("-") for n in names)
    under = sum(n.count("_") for n in names)
    return "_" if under > dash else "-"


def _common_prefix(names: list[str], sep: str) -> str | None:
    """The longest word-aligned prefix most names share and still leave a suffix, e.g. `gc-test-eu-west-1`."""
    toks = [n.split(sep) for n in names if n and "." not in n and "/" not in n and ":" not in n]
    if len(toks) < 2:
        return None
    for k in range(max(len(t) for t in toks) - 1, 0, -1):
        c = Counter(tuple(t[:k]) for t in toks if len(t) > k)
        if not c:
            continue
        best, n = c.most_common(1)[0]
        if n >= max(2, 0.6 * len(toks)) and len(sep.join(best)) >= 3:
            return sep.join(best)
    return None


def _tf_name_expr(raw: dict, prefix: str | None, sep: str) -> tuple[str | None, bool]:
    """The `var.x` / `local.x` chain that builds the prefix. Returns (expression, assumed)."""
    if not prefix:
        return None, False
    samples = [s for s in raw.get("names") or [] if s.get("refs") and _known(s.get("name")) and s["name"].startswith(prefix + sep)]
    if len(samples) < 2:
        return None, False
    groups = Counter(tuple(s["refs"]) for s in samples)
    refs, n = groups.most_common(1)[0]
    if n < 2 or n < 0.5 * len(samples):
        return None, False
    values = raw.get("var_values") or {}
    known = [values.get(r[4:]) if r.startswith("var.") else None for r in refs]
    if all(isinstance(v, str) for v in known):
        for order in (known, known[::-1]):
            if sep.join(order) == prefix:
                chain = refs if order is known else refs[::-1]
                return sep.join("${" + r + "}" for r in chain), False
    if len(refs) == 1 and refs[0].startswith("local."):
        # A local's value is not in the plan. If the names built from it share exactly the prefix, it is the prefix.
        group_names = [s["name"] for s in samples if tuple(s["refs"]) == refs]
        if len(group_names) >= 2 and _common_prefix(group_names, sep) == prefix:
            return "${" + refs[0] + "}", True
    return None, False


def _common_tags(samples: list[dict], resolved: bool) -> dict[str, Any]:
    """Tag keys most tagged resources set to the same value (never Name, which is per resource)."""
    tagged = [s for s in samples if s.get("tags")]
    if not tagged:
        return {}
    c: Counter = Counter()
    for s in tagged:
        for k, v in s["tags"].items():
            if k == "Name" or (resolved and not _known(str(v))):
                continue
            c[(k, repr(v))] += 1
    out = {}
    for (k, _v), n in c.most_common():
        if n >= max(2, 0.7 * len(tagged)) or (len(tagged) == 1 and n == 1):
            if k not in out:
                out[k] = next(s["tags"][k] for s in tagged if k in s["tags"] and repr(s["tags"][k]) == _v)
    return out


def detect(inv: dict) -> dict:
    raw = inv.get("conventions_raw") or new_raw()
    names = [r["name"] for r in inv["resources"] if _known(r.get("name"))]
    sep = _separator(names)
    prefix = _common_prefix(names, sep)
    fmt = (inv.get("source") or {}).get("format")
    evidence: list[str] = []
    if prefix:
        evidence.append(f"{sum(1 for n in names if n.startswith(prefix + sep))} of {len(names)} resource names start with `{prefix}{sep}`")
    elif len(names) < 2:
        evidence.append("fewer than two named resources, so no naming pattern could be read")
    else:
        evidence.append("resource names share no common prefix")

    tf_expr, assumed = _tf_name_expr(raw, prefix, sep)
    if tf_expr:
        evidence.append(
            f"names are built from `{tf_expr}`" + (" (the value of the local is assumed from the names built with it)" if assumed else "")
        )

    leads = Counter(s["lead"] for s in raw.get("names") or [] if s.get("lead"))
    lead = leads.most_common(1)[0][0] if leads and leads.most_common(1)[0][1] >= 2 else None
    if lead:
        evidence.append(f"CloudFormation names start with `{lead}`")

    tag_samples = raw.get("tags") or []
    tag_refs = Counter(tuple(s["refs"]) for s in tag_samples if s.get("refs"))
    tags_ref = None
    if tag_refs:
        refs, n = tag_refs.most_common(1)[0]
        if len(refs) == 1 and n >= max(2, 0.5 * len(tag_samples)):
            tags_ref = refs[0]
    resolved_common = (
        _common_tags([{"tags": s["tags"]} for s in tag_samples if not s.get("raw")], resolved=True) if fmt != "cloudformation" else {}
    )
    cfn_common = _common_tags([s for s in tag_samples if s.get("raw")], resolved=False)
    literal = {r_k: v for r_k, v in _inv_common_literal(inv).items()}
    if raw.get("default_tags"):
        mode = "default_tags"
        evidence.append("the AWS provider sets default_tags, so new resources inherit your standard tags")
    elif tags_ref:
        mode = "reference"
        evidence.append(f"resources take their tags from `{tags_ref}`")
    elif resolved_common or cfn_common or literal:
        mode = "literal"
        evidence.append("resources repeat the same literal tags: " + ", ".join(sorted(resolved_common or cfn_common or literal)))
    else:
        mode = "none"
        evidence.append("no common tags found on your resources")
    return {
        "separator": sep,
        "prefix": prefix,
        "tf": {
            "name_expr": tf_expr,
            "name_expr_assumed": assumed,
            "tags_mode": mode,
            "tags_ref": tags_ref,
            "variables": raw.get("variables") or [],
        },
        "cfn": {"name_lead": lead, "tags": cfn_common},
        "tags_literal": literal,
        "evidence": evidence,
    }


def _inv_common_literal(inv: dict) -> dict[str, str]:
    """Resolved tags most resources share, for the standalone stack and literal Terraform tags."""
    samples = [{"tags": r["tags"]} for r in inv["resources"] if r.get("tags")]
    return {k: str(v) for k, v in _common_tags(samples, resolved=True).items()}


def _pick(candidates: list[str], taken: set[str]) -> str:
    return next((c for c in candidates if c not in taken), candidates[-1])


def naming(inv: dict, fallback_prefix: str) -> dict:
    """Concrete names, labels and tag blocks for everything generated, in the user's own pattern."""
    conv = detect(inv)
    sep = conv["separator"]
    prefix = conv["prefix"] or fallback_prefix
    taken_names = {r["name"] for r in inv["resources"] if r.get("name")}
    taken_names |= {d.get("name") for d in (inv.get("observability") or {}).get("dashboards") or [] if d.get("name")}
    taken_ids = {r["id"] for r in inv["resources"]}
    taken_labels = {i.rsplit(".", 1)[-1] for i in taken_ids} | set(conv["tf"]["variables"])

    def physical(words: tuple[str, ...]) -> str:
        base = sep.join((prefix, *words))
        while base in taken_names:
            base += sep + "2"
        return base

    # Terraform labels and CloudFormation logical IDs: the first word that no existing resource already uses.
    tf_word = _pick(
        ["observability", "monitoring", "alerting"],
        {w for w in ("observability", "monitoring", "alerting") if any(lbl == w or lbl.startswith(w + "_") for lbl in taken_labels)},
    )
    cfn_word = _pick(
        ["Observability", "Monitoring", "Alerting"],
        {w for w in ("Observability", "Monitoring", "Alerting") if any(i.startswith(w) for i in taken_ids)},
    )
    return {
        "prefix": prefix,
        "separator": sep,
        "made_using": {MADE_USING_KEY: MADE_USING_VALUE},
        "names": {
            "page_topic": physical(TOPIC_WORDS[0]),
            "ticket_topic": physical(TOPIC_WORDS[1]),
            "dashboard": physical(DASHBOARD_WORDS),
            "rules": sep.join((prefix, "alerts")),
        },
        "tf_prefix": tf_word,
        "cfn_prefix": cfn_word,
        "conventions": conv,
    }


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------


def tf_name(nm: dict, words: tuple[str, ...], literal: str) -> str:
    """An HCL string for a physical name: built from the user's own local or variable when one was found."""
    conv = nm["conventions"]["tf"]
    if conv["name_expr"]:
        return '"' + nm["separator"].join((conv["name_expr"], *words)) + '"'
    return None if literal is None else _hcl(literal)


def _hcl(s: str) -> str:
    import json

    return json.dumps(str(s)).replace("${", "$${").replace("%{", "%%{")


def tf_tags(nm: dict, indent: str = "  ") -> str:
    """The `tags = ...` attribute, following how the user's resources set theirs."""
    mu = f'{MADE_USING_KEY} = "{MADE_USING_VALUE}"'
    conv = nm["conventions"]["tf"]
    mode = conv["tags_mode"]
    if mode == "reference" and conv["tags_ref"]:
        return f"{indent}tags = merge({conv['tags_ref']}, {{\n{indent}  {mu}\n{indent}}})\n"
    lines = []
    if mode == "literal":
        for k, v in sorted(nm["conventions"]["tags_literal"].items()):
            if k != MADE_USING_KEY:
                lines.append(f"{indent}  {k} = {_hcl(v)}")
    lines.append(f"{indent}  {mu}")
    width = max(len(ln.strip().split(" = ")[0]) for ln in lines)
    lines = [f"{indent}  {ln.strip().split(' = ', 1)[0]:<{width}} = {ln.strip().split(' = ', 1)[1]}" for ln in lines]
    return f"{indent}tags = {{\n" + "\n".join(lines) + f"\n{indent}}}\n"


def cfn_tags(nm: dict, patch: bool) -> list[dict]:
    """A CloudFormation `Tags` list. In a patch it repeats the user's own tags (parameters included); standalone, resolved values."""
    out: list[dict] = []
    if patch:
        out = [{"Key": k, "Value": v} for k, v in sorted(nm["conventions"]["cfn"]["tags"].items())]
    else:
        out = [{"Key": k, "Value": v} for k, v in sorted(nm["conventions"]["tags_literal"].items())]
    out = [t for t in out if t["Key"] != MADE_USING_KEY]
    out.append({"Key": MADE_USING_KEY, "Value": MADE_USING_VALUE})
    return out
