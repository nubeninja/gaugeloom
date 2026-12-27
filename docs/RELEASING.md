# Release plan

gaugeloom ships as a Claude Code plugin from this repository. A release is a git tag; GitHub
Actions does the rest. This page is the plan for how versions are numbered, what each release
line is for, and the steps to cut one.

## Branches: main is the latest release

`main` always equals the latest release. All work happens on branches (`feature/...`,
`fix/...`) that merge into a release branch, or straight into `main` only as part of a
release. Nothing merges into `main` between releases, so the README, the marketplace file and
the code a visitor sees on `main` all describe what users actually install.

## How users get a release

Users install from the repo's marketplace (`gaugeloom-solo`). Claude Code reads
`.claude-plugin/marketplace.json` from `main`, and that file pins the plugin to the release
tag:

```json
"source": { "source": "github", "repo": "nubeninja/gaugeloom", "ref": "v0.1.0-beta.1" }
```

So an install or update fetches the tagged commit, never whatever happens to be on a branch.
`python tools/release.py bump X.Y.Z` sets the ref to `vX.Y.Z`, and the validator, the tests
and the release workflow refuse a ref that differs from the version. Claude Code compares the
`version` in `.claude-plugin/plugin.json` to decide whether an installed plugin is out of date,
so **a release must change that version**. Pushing commits without a version change does not
reach users who run an update. The tag, plugin.json, the SKILL.md frontmatter, pyproject.toml
and the marketplace ref always carry the same version; CI and the release workflow refuse a
mismatch. The marketplace entry carries no `version` of its own (plugin.json wins anyway).

Third-party marketplaces do not auto-update by default, so release notes always repeat the
update commands: `claude plugin marketplace update gaugeloom-solo`, then
`claude plugin update gaugeloom@gaugeloom-solo`, then a restart of Claude Code. The first command
only refreshes the catalog; without the second, the installed plugin stays on its old version.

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
git switch -c release/v0.2.0 <work-branch>  # the branch holding everything for this release
python tools/release.py bump 0.2.0          # plugin.json, SKILL.md, pyproject, marketplace ref, CHANGELOG
$EDITOR CHANGELOG.md                         # tidy the new section
python tools/validate_plugin.py && python -m pytest
git commit -am "release: v0.2.0"
git push -u origin release/v0.2.0            # open a pull request into main, wait for ci
# merge the pull request, then tag main straight away:
git switch main && git pull
git tag -s v0.2.0 -m "v0.2.0"                # -s signs the tag; use -a if you have no signing key
git push origin v0.2.0
```

Tag right after the merge. Between the merge and the tag, `main`'s marketplace file names a tag
that does not exist yet, so a fresh install in that window fails. The release workflow refuses a
tag that is not the head of `main`, so tag before anything else merges.

The `release` workflow then:

1. checks the tag against all three versions and the marketplace ref, that CHANGELOG.md has
   the section, and that the tag is the head of `main`
2. runs lint, the plugin validator, the tests and the offline checks of both examples
3. builds `gaugeloom-vX.Y.Z.tar.gz` with a SHA-256 file and a signed build provenance
   attestation (`gh attestation verify gaugeloom-vX.Y.Z.tar.gz --repo nubeninja/gaugeloom`)
4. publishes the GitHub release: the CHANGELOG section, install and update commands, then
   GitHub's generated list of merged pull requests grouped by label (`.github/release.yml`)

The publish job runs in the `release` environment. Add yourself as a required reviewer in
Settings > Environments > release to get a final approval click before anything is published.

If the workflow fails before publishing, fix on a branch and merge it into main, delete the
tag locally and on GitHub (only the tag; nothing was published), and tag the new head of main.
Never move a tag that has a release.

A fix that must reach users between planned releases is a patch release: branch from `main`,
fix, `bump X.Y.Z+1`, merge, tag. There is no other way onto `main`.

## Repository settings to turn on once (GitHub UI)

- Branch ruleset on `main`: require pull requests, require the `ci ok` check, and require
  `codeql`, `zizmor` and `dependency review` from the security workflow; block force pushes
  and deletion. Only the maintainer merges, and only at release time.
- Tag ruleset on `v*`: only maintainers can create them, and block update and deletion once a
  release exists (the marketplace points users at these tags, so a moved tag changes what they
  install).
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
