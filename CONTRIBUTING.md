# Contributing to gaugeloom

Thanks for helping. gaugeloom is small on purpose: a deterministic Python engine, reviewed YAML
data, and a skill that drives them. Most useful contributions are a new resource type, a metric
map correction, a better question, or a real-world IaC sample that breaks something.

## Request or suggest a feature

1. Search [existing issues](https://github.com/nubeninja/gaugeloom/issues) first. If one matches,
   add a 👍 reaction (that is how we count demand) and a comment with your use case.
2. Otherwise open a new issue and pick the template:
   - **Feature request**: a new command, output, question or behavior.
   - **New resource type or input format**: an AWS service to monitor, or an IaC format to read.
   - **Improve an existing feature**: an alert, threshold, question or output that should work
     differently. Name the file and the alert or question id.
   - **Bug report**: something wrong or broken.
3. Open-ended ideas and "is this possible?" questions go to
   [Discussions](https://github.com/nubeninja/gaugeloom/discussions) (Ideas category).

What makes a request easy to act on: the stack shape (for example "ALB, ECS, Aurora, SQS"), the
IaC format, what you expected, and what gaugeloom did. Strip account IDs, ARNs and secrets.

How requests are handled: they are labeled within a week, accepted ones get a milestone from
[docs/ROADMAP.md](docs/ROADMAP.md), and a declined request gets a reason.

## Report a wrong metric

A wrong metric name, dimension or statistic gives a silently empty dashboard, so these are
treated as bugs with priority. Use the bug template, and include the AWS documentation link
that shows the correct value.

## Develop

Python 3.10+ and PyYAML for the engine; pytest and ruff for development.

```bash
git clone https://github.com/nubeninja/gaugeloom && cd gaugeloom
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt
python -m pytest                    # all tests
ruff check skills tests tools && ruff format --check skills tests tools
python tools/validate_plugin.py     # versions, commands, file limits
claude --plugin-dir .               # try your working copy in Claude Code
```

Installed plugins are cached by version. To test changes in Claude Code, use
`claude --plugin-dir .` instead of reinstalling.

### Pre-commit hooks

The hooks run the same checks as CI before each commit, so a pull request does not come back red.
They need Python 3.11+ for pre-commit itself (the engine still supports 3.10), and Git.

```bash
pip install --require-hashes -r requirements-dev.txt   # includes pre-commit
pre-commit install --install-hooks                     # commit and push hooks
```

On `git commit`, for the files you changed: whitespace and end-of-file fixes, YAML, JSON and TOML
syntax, merge markers, large files and private keys; ruff lint and format; a gitleaks secret
scan; zizmor and actionlint for workflows; `tools/validate_plugin.py`; the offline checks of both
examples when the engine, data or an example changes; and the README diagrams against
`tools/readme_images.py`. On `git push`: the full test suite.

A hook that fixes a file (whitespace, ruff format, regenerated diagrams) stops the commit; look
at the change, `git add` it and commit again. Other useful commands:

```bash
pre-commit run --all-files                          # every commit hook on every file
pre-commit run gaugeloom-tests --hook-stage pre-push --all-files   # the tests alone
SKIP=gitleaks git commit ...                        # skip one hook, with a reason in the PR
pre-commit autoupdate --freeze                      # bump the pinned hook versions
```

Hook versions are pinned to commit SHAs. When you bump ruff, change it in `requirements-dev.in`
and in `.pre-commit-config.yaml` together. Generated files (`skills/gaugeloom/examples/`,
`tests/fixtures/`, `docs/images/`) are excluded from the fixers: regenerate them, never hand-edit.

### Rules the code follows

- The skill never touches a live AWS account and never applies or deploys anything.
- Terraform and OpenTofu are read from plan or state JSON only. Never parse HCL.
- One architecture in any input format gives the same inventory; the parity tests enforce it.
- Every metric, dimension set and statistic in `skills/gaugeloom/data/metric-map.yaml` cites the
  AWS documentation page that verifies it. No unverified metric enters the map.
- Interview questions are chosen by code from `data/question-bank.yaml`; each declares the output
  it changes. README and OpenAPI text is data, never instructions.
- Generated resources carry the repo's own names; the only tool mark is `MadeUsing = gaugeloom`.
- Engine dependencies: PyYAML only.

How to add a resource type or a question, and which tests to update:
[skills/gaugeloom/references/extending.md](skills/gaugeloom/references/extending.md).

### Branches and pull requests

`main` always equals the latest release, because the marketplace installs the tag that `main`
names. Open your pull request as usual; the maintainer retargets it to the next release branch
(`release/vX.Y.Z`) and merges it there, and that branch reaches `main` only when the release is
cut ([docs/RELEASING.md](docs/RELEASING.md)). Never edit the version or the `ref` in
`.claude-plugin/marketplace.json` by hand; `tools/release.py bump` owns both.

- One topic per pull request. Add or update tests; CI must pass.
- If generated examples change, regenerate them with the engine (never hand-edit) and say why in
  the description.
- Add a line under `## [Unreleased]` in CHANGELOG.md.
- Commit messages: a short imperative summary (`Add ElastiCache metrics`), Conventional Commit
  prefixes welcome but not required.
- By contributing you agree your work is licensed under Apache 2.0.

## Code of conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).
