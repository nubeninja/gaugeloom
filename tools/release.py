"""Release helper: keep the version in step across files, and turn CHANGELOG.md into release notes.

    python tools/release.py version              print the plugin version
    python tools/release.py bump 0.2.0           set it everywhere and open a CHANGELOG section
    python tools/release.py check v0.2.0         the tag matches every version and the CHANGELOG has it
    python tools/release.py notes v0.2.0         print that CHANGELOG section (release notes)

The version lives in three files: .claude-plugin/plugin.json (what Claude Code compares to decide
whether an installed plugin is out of date), the SKILL.md frontmatter and pyproject.toml (PEP 440
spelling, so 0.2.0-beta.1 is written 0.2.0b1). Standard library only.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_JSON = ROOT / ".claude-plugin" / "plugin.json"
SKILL_MD = ROOT / "skills" / "gaugeloom" / "SKILL.md"
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"

SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(alpha|beta|rc)\.(0|[1-9]\d*))?$")
PEP440_PRE = {"alpha": "a", "beta": "b", "rc": "rc"}


def parse(version: str) -> re.Match:
    m = SEMVER.match(version)
    if not m:
        raise ValueError(f"{version!r} is not X.Y.Z or X.Y.Z-(alpha|beta|rc).N")
    return m


def to_pep440(version: str) -> str:
    m = parse(version)
    base = ".".join(m.group(i) for i in (1, 2, 3))
    return base + (f"{PEP440_PRE[m.group(4)]}{m.group(5)}" if m.group(4) else "")


def is_prerelease(version: str) -> bool:
    return parse(version).group(4) is not None


def plugin_version() -> str:
    return json.loads(PLUGIN_JSON.read_text())["version"]


def skill_version() -> str | None:
    m = re.search(r"^version:\s*(\S+)\s*$", _frontmatter(SKILL_MD.read_text()), re.M)
    return m.group(1) if m else None


def pyproject_version() -> str | None:
    m = re.search(r'^version\s*=\s*"([^"]+)"', PYPROJECT.read_text(), re.M)
    return m.group(1) if m else None


def _frontmatter(text: str) -> str:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


def version_problems() -> list[str]:
    """Every way the three version fields disagree or are malformed."""
    problems = []
    v = plugin_version()
    try:
        parse(v)
    except ValueError as exc:
        return [f"plugin.json version: {exc}"]
    if skill_version() != v:
        problems.append(f"SKILL.md version is {skill_version()!r}, plugin.json has {v!r}")
    if pyproject_version() != to_pep440(v):
        problems.append(f"pyproject.toml version is {pyproject_version()!r}, expected {to_pep440(v)!r} (PEP 440 of {v})")
    return problems


def changelog_section(version: str) -> str | None:
    text = CHANGELOG.read_text()
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else None


def cmd_check(tag: str) -> int:
    if not tag.startswith("v"):
        print(f"error: tag {tag!r} must look like v1.2.3 or v1.2.3-beta.1", file=sys.stderr)
        return 1
    version = tag[1:]
    problems = []
    try:
        parse(version)
    except ValueError as exc:
        problems.append(f"tag: {exc}")
    if plugin_version() != version:
        problems.append(f"tag {tag} but plugin.json version is {plugin_version()!r}: run `python tools/release.py bump {version}`")
    problems += version_problems()
    if not changelog_section(version):
        problems.append(f"CHANGELOG.md has no '## [{version}]' section with content")
    for p in problems:
        print(f"error: {p}", file=sys.stderr)
    if not problems:
        print(
            f"ok: {tag} matches plugin.json, SKILL.md, pyproject.toml and CHANGELOG.md ({'pre-release' if is_prerelease(version) else 'release'})"
        )
    return 1 if problems else 0


def cmd_notes(tag: str) -> int:
    section = changelog_section(tag.lstrip("v"))
    if not section:
        print(f"error: no CHANGELOG.md section for {tag}", file=sys.stderr)
        return 1
    print(section)
    return 0


def cmd_bump(version: str) -> int:
    parse(version)
    data = json.loads(PLUGIN_JSON.read_text())
    data["version"] = version
    PLUGIN_JSON.write_text(json.dumps(data, indent=2) + "\n")
    skill = SKILL_MD.read_text()
    SKILL_MD.write_text(re.sub(r"^version:\s*\S+\s*$", f"version: {version}", skill, count=1, flags=re.M))
    py = PYPROJECT.read_text()
    PYPROJECT.write_text(re.sub(r'^version\s*=\s*"[^"]+"', f'version = "{to_pep440(version)}"', py, count=1, flags=re.M))
    log = CHANGELOG.read_text()
    if f"## [{version}]" not in log:
        today = _dt.date.today().isoformat()
        log = log.replace("## [Unreleased]\n", f"## [Unreleased]\n\n## [{version}] - {today}\n", 1)
        CHANGELOG.write_text(log)
    print(f"version set to {version} (pyproject {to_pep440(version)}); the Unreleased notes now sit under [{version}].")
    print("Review CHANGELOG.md, commit, then: git tag -s v" + version + " -m v" + version + " && git push origin v" + version)
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 1 and argv[0] == "version":
        print(plugin_version())
        return 0
    if len(argv) == 2 and argv[0] in {"bump", "check", "notes"}:
        try:
            return {"bump": cmd_bump, "check": cmd_check, "notes": cmd_notes}[argv[0]](argv[1])
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
