"""Repository-level rules: plugin metadata, versions, slash commands and the release helper."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import release  # noqa: E402
import validate_plugin  # noqa: E402


def test_plugin_validator_passes():
    assert validate_plugin.check() == []


@pytest.mark.parametrize(
    ("semver", "pep440"),
    [("0.1.0", "0.1.0"), ("0.1.0-alpha.1", "0.1.0a1"), ("1.2.3-beta.4", "1.2.3b4"), ("2.0.0-rc.1", "2.0.0rc1")],
)
def test_pep440(semver, pep440):
    assert release.to_pep440(semver) == pep440


@pytest.mark.parametrize("bad", ["0.1", "v0.1.0", "0.1.0-preview.1", "01.2.3", "0.1.0-beta"])
def test_rejects_non_semver(bad):
    with pytest.raises(ValueError):
        release.parse(bad)


def test_current_version_has_a_changelog_section():
    assert release.changelog_section(release.plugin_version())


def test_tag_check(capsys):
    assert release.cmd_check("v" + release.plugin_version()) == 0
    assert release.cmd_check("v99.0.0") == 1
    assert release.cmd_check("0.1.0") == 1


def test_marketplace_pins_the_release_tag():
    entry = release.marketplace_entry()
    assert entry["source"] == {"source": "github", "repo": "nubeninja/gaugeloom", "ref": "v" + release.plugin_version()}
    assert "version" not in entry, "plugin.json holds the version"


def _sandbox(tmp_path, monkeypatch):
    """Copy the versioned files to tmp_path and point release.py at the copies."""
    for attr in ("PLUGIN_JSON", "MARKETPLACE_JSON", "SKILL_MD", "PYPROJECT", "CHANGELOG"):
        src = getattr(release, attr)
        dst = tmp_path / src.name
        dst.write_text(src.read_text())
        monkeypatch.setattr(release, attr, dst)


def test_bump_pins_the_marketplace_to_the_new_tag(tmp_path, monkeypatch, capsys):
    _sandbox(tmp_path, monkeypatch)
    assert release.cmd_bump("9.8.7") == 0
    assert release.marketplace_entry()["source"]["ref"] == "v9.8.7"
    assert release.plugin_version() == "9.8.7"
    assert release.version_problems() == []


def test_a_stale_marketplace_ref_is_caught(tmp_path, monkeypatch, capsys):
    import json

    _sandbox(tmp_path, monkeypatch)
    market = json.loads(release.MARKETPLACE_JSON.read_text())
    market["plugins"][0]["source"]["ref"] = "v0.0.1"
    release.MARKETPLACE_JSON.write_text(json.dumps(market))
    assert any("marketplace.json source" in p for p in release.version_problems())
    assert release.cmd_check("v" + release.plugin_version()) == 1


def test_every_command_is_documented_in_help():
    help_text = (ROOT / "commands" / "help.md").read_text()
    for cmd in (ROOT / "commands").glob("*.md"):
        assert f"/gaugeloom:{cmd.stem}" in help_text, cmd.name


def test_every_diagram_has_light_and_dark_themes():
    images = ROOT / "docs" / "images"
    names = {p.name.rsplit("-", 1)[0] for p in images.glob("*.svg")}
    assert names, "docs/images has no diagrams"
    for name in names:
        assert (images / f"{name}-light.svg").is_file(), name
        assert (images / f"{name}-dark.svg").is_file(), name


def test_readme_diagrams_follow_the_system_theme():
    import re

    readme = (ROOT / "README.md").read_text()
    for name in set(re.findall(r"docs/images/([\w-]+)-(?:light|dark)\.svg", readme)):
        assert f'media="(prefers-color-scheme: dark)" srcset="docs/images/{name}-dark.svg"' in readme, name
        assert f'media="(prefers-color-scheme: light)" srcset="docs/images/{name}-light.svg"' in readme, name
    assert not re.search(r"!\[[^\]]*\]\([^)]*\.(png|jpe?g|webp)\)", readme), "use a <picture> with light and dark SVGs"
