# Getting machine-readable IaC

Read this in step 1 when the input is not a plain CloudFormation template, or when the user asks how
to produce the file.

| Input | What to pass | How the user produces it |
|---|---|---|
| CloudFormation | the template (YAML or JSON) | already a file |
| CDK | the `cdk.out` directory | `npx cdk synth` |
| Terraform (applied) | state JSON | `terraform show -json > state.json` (no plan, no provider calls) |
| Terraform (not applied yet) | plan JSON | `terraform plan -out plan.out && terraform show -json plan.out > plan.json` |
| OpenTofu | state or plan JSON, plus `--format opentofu` | same with `tofu` |
| Terragrunt | one state or plan JSON per unit, all in one `inventory` run | see "Terragrunt" below |
| SAM | the template (read directly; warns about implicit resources) | `sam build` output is better |
| Kubernetes | rendered manifests with `--k8s` (files or folders), next to the IaC or alone | already YAML, or `helm template` / `kustomize build` |

## State, plan and synth: what is safe to run

- Prefer state JSON for a stack that is already applied: it needs no plan and makes no provider calls.
  With a local state (`terraform.tfstate`, `terraform.tfstate.d/`) it needs no credentials; with a
  remote backend (S3 and others) it reads the state there, so ask first.
- State output may contain secrets: write it to a scratch folder, not the repo. A state gives relations
  matched by value and lacks resources not yet applied; the inventory warns about both.
- `terraform show -json` on an existing plan is safe to run.
- Ask before `terraform plan` (it needs credentials and reads state) and before `cdk synth` (it runs app
  code, and context lookups such as `Vpc.fromLookup` call AWS unless `cdk.context.json` already holds
  them). The user runs them or gives an explicit go-ahead.
- Pass CloudFormation parameter values with `--param Key=Value` when defaults are missing.
- One run covers one stack; for several stacks, ask which to cover first and run once per stack.

## Terraform root module, workspaces and regions

Run Terraform from the root module that calls all the others (often `environment/<env>/`), not from one
module: that plan or state holds every resource of every module, with names, counts and `for_each`
already resolved, which is more than reading the `.tf` files would give.

One run designs one region. When a repo has several workspaces, environments or regions, produce one
JSON per workspace or root module and run once per region; gaugeloom does not merge regions yet, so say
so when the stack is multi-region (for example an Aurora global database or a failover region).

## Terragrunt

A repo with `terragrunt.hcl` files (`run.py units <repo>` lists them) is many root modules, so there is no
single plan. Each unit is one plan or state JSON; pass them all to one `inventory` run, named after the
unit (`run.py inventory app=app.json db=db.json`, or paths whose folder names are the units). Never read
the HCL to guess values. Ask before planning, because it needs credentials and reads the remote state.
Check the commands against `terragrunt run --help` for the installed version:

- all units: `terragrunt run --all plan --out-dir ./tfplans --json-out-dir ./tfplans` writes a
  `tfplan.json` per unit (`run-all` is the deprecated spelling)
- one unit: `terragrunt run -- plan -out=tf.plan`, then `terragrunt run -- show -json tf.plan > plan.json`
- state instead of plan: `terragrunt run -- show -json > state.json` (nothing is planned)

What to tell the user afterwards:

- Every resource is qualified as `unit:address`, so the same name in two units stays two resources, and
  alert titles get ` [unit]` when the same alert exists in several.
- Cross-unit `dependency` links are not in any plan, so they are not linked.
- Alarm dimensions become stack parameters (variables), because a resource in one unit cannot be
  referenced from another.
- The patch adds a `terragrunt-unit.hcl` snippet for a new observability unit.
- Several regions are still designed one run each.

## Kubernetes

Pass rendered manifests with `--k8s`. Deployments, StatefulSets and DaemonSets become workloads; an HPA
or KEDA ScaledObject gives the autoscaler ceiling, and a KEDA SQS trigger links the queue to the
workload. Never run `helm`, `kubectl` or a cluster command yourself: Helm templates with `{{ }}` are
skipped until the user renders them (`helm template <release> <chart> -f values.yaml > out.yaml`), so ask
them to. Alarms use Container Insights (enhanced observability, the add-on's default); with exactly one
EKS cluster in the IaC the cluster name and add-on come from it, otherwise the cluster name is a
parameter and the inventory warns. CronJobs and Jobs are listed as not monitored.
