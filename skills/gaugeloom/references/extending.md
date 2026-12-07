# Extending gaugeloom

## Add a resource kind

1. Map the IaC types to a kind in `scripts/gaugeloom/inventory.py`:
   - `CFN_KINDS` and `TF_KINDS`
   - the name property in `CFN_NAME_PROP` and `TF_NAME_ATTR`
   - props in `_cfn_props` and `_tf_props`
   - a type with no metrics of its own goes in `IGNORED_PREFIXES` / `TF_IGNORED_PREFIXES` (it is
     still counted under `read.no_metrics`). Check a new prefix does not swallow other types: the
     old `aws_route` prefix hid every `aws_route53_*` resource
2. Add relations if the kind connects to others.
3. Add the kind to `data/metric-map.yaml`:
   - `namespace` and `dimensions`
   - `dashboard` metrics with a signal for each
   - `alarms`
   - `slo` if it is an entry point
   - `tier2`
   - `skip_reason` when `applies_when` can leave it out (shown in the coverage panel)
   - the kind under one `display.groups` entry and a name in `display.titles`
   - a kind that is read but has no metrics worth watching goes under `not_monitored` with the reason
   - an `about` line for every new dashboard metric
4. **Verify every metric against AWS documentation before merging.** Check the exact name and
   casing, the namespace, the dimension set (some metrics need a dimension pair), the unit, and
   the statistic. Put the page in `source`. If the CloudWatch recommended-alarms page and the
   service's metric page disagree, follow the service page and write a `verified_note`.
5. Add the kind to both reference fixtures, or add a fixture that has it, in every format:
   - `tests/fixtures/<arch>/cloudformation.yaml`
   - a spec entry in `tests/fixtures/tfplan.py`
   - then run `python tests/fixtures/tfplan.py && python tests/fixtures/cdk_from_cfn.py`
6. Run `pytest`. The parity test must still pass.

## Add a question

1. Add an entry to `data/question-bank.yaml` with all of these:
   - `layer`
   - `applies_when`, a predicate over facts
   - `ask`
   - a `default` or a `default_from` computed in `questions.computed_default`
   - the `answer` shape
   - `changes`
   - `why`
2. Make the designer read the answer. A question that changes nothing in the output does not
   belong in the bank.
3. Update `EXPECTED_ROUND1` in the tests if a fixture's question set changes, and add a
   sensitivity test: changing the answer changes the output as `changes` declares.
4. Keep the bank small. Grow it only when the eval shows a gap.

## Predicates

`scripts/gaugeloom/predicate.py` handles:

- `and`, `or`, `not`
- comparisons
- `in`
- dotted names, numbers, strings, `true`, `false`, `null`

Unknown names raise an error, so typos fail loudly. Never replace it with `eval`.

## Fixtures

The plan JSON fixtures are built by `tests/fixtures/tfplan.py` in the `terraform show -json`
format; the state fixture by `tests/fixtures/tfstate.py`. The CDK fixtures are built by `tests/fixtures/cdk_from_cfn.py`, which reproduces what
`cdk synth` does:

- hashed logical IDs
- `Fn::Join`
- a `CDKMetadata` resource

Replace them with real `terraform show -json` and `cdk synth` output when you can. The tests
do not depend on how the fixtures were made.
