# Release plan

gaugeloom ships as a Claude Code plugin from this repository. A release is a git tag; GitHub
Actions does the rest. This page is the plan for how versions are numbered, what each release
line is for, and the steps to cut one.

## How users get a release

Users install from the repo's marketplace (`gaugeloom-solo`). Claude Code compares the
`version` in `.claude-plugin/plugin.json` to decide whether an installed plugin is out of date,
so **a release must change that version**. Pushing commits without a version change does not
reach users who run an update. The tag, plugin.json, the SKILL.md frontmatter and
pyproject.toml always carry the same version; CI and the release workflow refuse a mismatch.

Third-party marketplaces do not auto-update by default, so release notes always repeat the
update commands (`/plugin marketplace update gaugeloom-solo`, then `/reload-plugins`).

## Version numbers

[Semantic Versioning](https://semver.org/), tag `vMAJOR.MINOR.PATCH`, pre-releases as
`-alpha.N`, `-beta.N` or `-rc.N`. While the major is 0:

| Change | Bump | Example |
|---|---|---|
| Fix, metric map correction, doc change | PATCH | 0.2.0 to 0.2.1 |
| New resource type, input format, output, command or question | MINOR | 0.2.1 to 0.3.0 |
| Change to `answers.yaml`, `inventory.json` or `overrides.yaml` that breaks old files | MINOR, called out under **Breaking** | 0.3.0 to 0.4.0 |
| Stable schema promise | 1.0.0 | |

What counts as public interface: the slash commands, the `run.py` command line, the
`answers.yaml` and `overrides.yaml` shapes, and the inventory schema in
`skills/gaugeloom/references/inventory-schema.md`. Generated output may change between minors
(better thresholds are the point), and the CHANGELOG says how.

Tags with a hyphen publish as GitHub pre-releases and are not marked latest.

## Steps to cut a release

```bash
git switch main && git pull
python tools/release.py bump 0.2.0          # plugin.json, SKILL.md, pyproject, CHANGELOG section
$EDITOR CHANGELOG.md                         # tidy the new section
python tools/validate_plugin.py && python -m pytest
git commit -am "release: v0.2.0"
git push                                     # wait for ci to pass on main
git tag -s v0.2.0 -m "v0.2.0"                # -s signs the tag; use -a if you have no signing key
git push origin v0.2.0
```

The `release` workflow then:

1. checks the tag against all three versions and that CHANGELOG.md has the section
2. runs lint, the plugin validator, the tests and the offline checks of both examples
3. builds `gaugeloom-vX.Y.Z.tar.gz` with a SHA-256 file and a signed build provenance
   attestation (`gh attestation verify gaugeloom-vX.Y.Z.tar.gz --repo nubeninja/gaugeloom`)
4. publishes the GitHub release: the CHANGELOG section, install and update commands, then
   GitHub's generated list of merged pull requests grouped by label (`.github/release.yml`)

The publish job runs in the `release` environment. Add yourself as a required reviewer in
Settings > Environments > release to get a final approval click before anything is published.

If the workflow fails before publishing, fix on main, delete the tag locally and on GitHub
(only the tag; nothing was published), and tag again. Never move a tag that has a release.

## Repository settings to turn on once (GitHub UI)

- Branch protection on `main`: require pull requests, require the `ci ok` check, and require
  `codeql`, `zizmor` and `dependency review` from the security workflow.
- Tag protection (rulesets): only maintainers can create `v*` tags.
- Code security: secret scanning with push protection, Dependabot alerts, private
  vulnerability reporting (SECURITY.md points to it), CodeQL default setup off (the workflow
  runs it).
- Actions: "Require actions to be pinned to a full-length commit SHA", and workflow
  permissions set to read-only by default.

## Release line

| Tag | Theme | Exit criteria |
|---|---|---|
| `v0.1.0-beta.1` | First public pre-release: what is on `main` today | CI green, README and commands done, tested on two real stacks (done: gorilla clinic, terraform-3tier-aws) |
| `v0.1.0` | First stable 0.x | Real `terraform show -json` and `cdk synth` fixtures replace the generated ones; YACE names confirmed on one real scrape; baseline eval published |
| `v0.2.0` | Wider coverage | Next resource types from the roadmap, threshold calibration from a metric CSV |
| `v0.3.0` | Drift and multi-region | CI drift check, multi-region view |

The full list of planned work is in [ROADMAP.md](ROADMAP.md).

## Armory

When gaugeloom is listed in armory, the armory entry points at this repo by GitHub source and
holds no copy, so a release here is a release there. Users must install from one or the other,
never both.
