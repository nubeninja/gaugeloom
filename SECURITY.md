# Security policy

## Supported versions

Only the latest release, and `main`, get security fixes while gaugeloom is at 0.x.

## Report a vulnerability

Please do not open a public issue. Use GitHub's private reporting:
**[Report a vulnerability](https://github.com/nubeninja/gaugeloom/security/advisories/new)**
(Security tab > Report a vulnerability).

Include what you found, how to reproduce it, and the impact. You will get an answer within 7
days, and a fix or a plan within 30. Reporters are credited in the advisory unless they ask not
to be.

## What is in scope

gaugeloom runs locally inside Claude Code. It reads IaC files and writes files; it makes no
network calls and never calls AWS. Things we treat as vulnerabilities:

- The engine or a command executing code or shell from IaC, README or OpenAPI content
- Prompt injection through IaC, README or OpenAPI content that makes the skill run commands,
  edit files outside the output folder, or skip its approval steps
- Secrets from a Terraform state copied into generated output
- Generated alarms or IaC patches that weaken the user's security posture (for example an
  over-broad SNS topic policy)
- Supply-chain issues in this repository's workflows or release artifacts

## Handling Terraform state

`terraform show -json` on a state can contain secrets. The skill writes it to a scratch folder,
not the repo, and the project settings deny reading `*.tfstate`. Do not attach state files to
issues; strip values first.

## Verifying a release

Each release archive has a SHA-256 file and a build provenance attestation:

```bash
gh attestation verify gaugeloom-vX.Y.Z.tar.gz --repo nubeninja/gaugeloom
```
