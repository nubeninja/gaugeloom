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


def test_every_command_is_documented_in_help():
    help_text = (ROOT / "commands" / "help.md").read_text()
    for cmd in (ROOT / "commands").glob("*.md"):
        assert f"/gaugeloom:{cmd.stem}" in help_text, cmd.name
