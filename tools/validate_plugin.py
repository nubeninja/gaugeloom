"""Repository rules that `claude plugin validate` does not check.

Run from anywhere: python tools/validate_plugin.py. Exit 1 on any problem. Needs PyYAML.

- plugin.json, marketplace.json and the SKILL.md frontmatter parse, and their names agree
- the version is the same in plugin.json, SKILL.md and pyproject.toml, and marketplace.json pins
  the plugin source to this repo at tag v<version> (see tools/release.py)
- every slash command in commands/ has a description, points only at engine files that exist,
  and is listed in the README
- what the plugin ships stays inside the plugin directory's limits: no symlinks, no OS junk
  files, text files under 256 KiB
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release  # noqa: E402

ROOT = release.ROOT
MAX_TEXT_BYTES = 256 * 1024
JUNK = {".DS_Store", "Thumbs.db", "desktop.ini"}
BINARY_OK = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".woff", ".woff2"}
PLUGIN_ROOT_REF = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)")


def frontmatter(path: Path) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(), re.S)
    if not m:
        raise ValueError(f"{path.relative_to(ROOT)}: no YAML frontmatter")
    data = yaml.safe_load(m.group(1))
    if not isinstance(data, dict):
        raise ValueError(f"{path.relative_to(ROOT)}: frontmatter is not a mapping")
    return data


def shipped_files() -> list[Path]:
    """Files git tracks (or would), so local caches and node_modules do not count."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return [ROOT / line for line in out.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", "node_modules", ".pytest_cache", ".ruff_cache", "__pycache__", ".venv"}
        return [p for p in ROOT.rglob("*") if p.is_file() and not skip.intersection(p.relative_to(ROOT).parts)]


def check() -> list[str]:
    problems: list[str] = []
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())

    entries = {p["name"]: p for p in market.get("plugins", [])}
    if plugin["name"] not in entries:
        problems.append(f"marketplace.json does not list the plugin {plugin['name']!r}")
    else:
        entry = entries[plugin["name"]]
        if "version" in entry:
            problems.append("marketplace.json: drop the plugin entry's 'version'; plugin.json holds it and wins anyway")
        src = entry.get("source")
        if not isinstance(src, dict) or src.get("source") != "github" or src.get("repo") != release.REPO:
            problems.append(f"marketplace.json: the plugin source should be the github repo {release.REPO} pinned to a release tag")
        elif set(src) - {"source", "repo", "ref"}:
            problems.append(
                f"marketplace.json: the plugin source pins by 'ref' (the tag) only, found {sorted(set(src) - {'source', 'repo', 'ref'})}"
            )
        # the ref itself is checked against the version in release.version_problems()
    if re.search(r"npm|pip|uv|cargo|github|\bgh\b", market["name"]):
        problems.append(f"marketplace name {market['name']!r} uses a reserved word (npm, pip, uv, cargo, github, gh)")
    icon = plugin.get("icon")
    if icon and not (ROOT / icon).is_file():
        problems.append(f"plugin.json icon {icon!r} does not exist")

    problems += release.version_problems()

    skill = frontmatter(release.SKILL_MD)
    if skill.get("name") != "gaugeloom":
        problems.append("SKILL.md frontmatter name should be 'gaugeloom'")
    desc = skill.get("description") or ""
    if not desc or len(desc) > 1024:
        problems.append(f"SKILL.md description must be 1 to 1024 characters (has {len(desc)})")

    readme = (ROOT / "README.md").read_text()
    commands = sorted((ROOT / "commands").glob("*.md"))
    if not commands:
        problems.append("commands/ has no slash commands")
    for cmd in commands:
        rel = cmd.relative_to(ROOT)
        try:
            meta = frontmatter(cmd)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if not str(meta.get("description") or "").strip():
            problems.append(f"{rel}: missing description")
        for ref in PLUGIN_ROOT_REF.findall(cmd.read_text()):
            if not (ROOT / ref.rstrip(".")).exists():
                problems.append(f"{rel}: ${{CLAUDE_PLUGIN_ROOT}}/{ref} does not exist")
        if f"/gaugeloom:{cmd.stem}" not in readme:
            problems.append(f"README.md does not document /gaugeloom:{cmd.stem}")

    for path in shipped_files():
        if not path.exists() and not path.is_symlink():
            continue  # deleted in the working tree, not yet staged
        rel = path.relative_to(ROOT)
        if path.is_symlink():
            problems.append(f"{rel}: symlinks are not allowed in a plugin")
        elif path.name in JUNK or "__MACOSX" in rel.parts:
            problems.append(f"{rel}: OS junk file")
        elif path.suffix.lower() not in BINARY_OK and path.stat().st_size > MAX_TEXT_BYTES:
            problems.append(f"{rel}: {path.stat().st_size // 1024} KiB, text files must stay under 256 KiB")
    return problems


def main() -> int:
    problems = check()
    for p in problems:
        print(f"error: {p}", file=sys.stderr)
    if not problems:
        print("ok: plugin, marketplace, skill, commands, versions and file limits")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
