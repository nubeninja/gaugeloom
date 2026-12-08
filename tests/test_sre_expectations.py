"""The promise of gaugeloom in one place: alerts that are specific to this stack, not generic.

For each fixture stack, EXPECTED lists the alerts a senior SRE would ask for after reading the IaC,
and IAC_CITED lists the ones whose threshold has to come from a value in that IaC (a timeout, a
retention period, allocated storage). The test fails when an expected alert goes missing, when an
IaC-derived threshold stops quoting the IaC value it was built from, or when a new alert appears
that nobody has reviewed (add it to EXPECTED or ALLOWED_EXTRA on purpose, or fix the noise).

The answers are the same explicit numbers the rest of the suite uses; nothing here relies on a
default threshold, because the engine has none.
"""

import pytest
from conftest import ARCHS, FORMATS
from gaugeloom import design
from test_gaugeloom import answers_for, inv_for

EXPECTED = {
    "serverless-api": {
        # the user-facing journey: SLO burn on the API, plus its latency target
        "prod-orders-api-slo-burn-fast",
        "prod-orders-api-slo-burn-slow",
        "prod-orders-api-slo-latency",
        # the order pipeline behind the API: work piling up, work lost, work failing
        "prod-orders-queue-oldest-message-age",
        "prod-orders-dlq-dlq-depth",
        "prod-fulfil-order-error-rate",
        "prod-fulfil-order-duration-near-timeout",
        # the scheduled job: it must run, and it must finish
        "prod-nightly-report-missed-run",
        "prod-nightly-report-duration-near-timeout",
        "prod-nightly-report-error-rate",
    },
    "three-tier": {
        # outage symptoms at the edge and the journey SLO on the ALB
        "prod-web-tg-no-healthy-targets",
        "prod-web-no-live-tasks",
        "prod-web-alb-slo-burn-fast",
        "prod-web-alb-slo-burn-slow",
        "prod-web-alb-slo-latency",
        # the database: running out of disk is a definite outage
        "prod-db-free-storage-low",
        "prod-db-read-latency",
    },
}

# Reviewed and kept, but not something every SRE would list first. A new alert must land here or in
# EXPECTED by a deliberate edit; that is the "would a reviewer delete this as noise" check.
ALLOWED_EXTRA = {
    "serverless-api": {
        "prod-fulfil-order-throttles",
        "prod-nightly-report-throttles",
        "prod-nightly-report-async-events-dropped",
        "prod-orders-queue-near-retention",
        "prod-orders-dlq-near-retention",
    },
    "three-tier": {
        "prod-web-cpu-high",
        "prod-web-memory-high",
        "prod-web-alb-rejected-connections",
        "prod-web-tg-unhealthy-targets",
        "prod-web-alerts-notifications-failed",
        "prod-web-alerts-failed-to-redrive",
    },
}

# alert id -> (inventory prop the threshold is built from, how that value is written in threshold_why)
IAC_CITED = {
    "serverless-api": {
        "prod-fulfil-order-duration-near-timeout": ("timeout_s", "{v}s timeout in the IaC"),
        "prod-nightly-report-duration-near-timeout": ("timeout_s", "{v}s timeout in the IaC"),
        "prod-orders-queue-near-retention": ("retention_s", "{v}s retention period in the IaC"),
        "prod-orders-dlq-near-retention": ("retention_s", "{v}s retention period in the IaC"),
    },
    "three-tier": {
        "prod-db-free-storage-low": ("allocated_storage_gb", "{v} GiB allocated in the IaC"),
    },
}


def _fmt(v):
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


@pytest.mark.parametrize("fmt", list(FORMATS))
@pytest.mark.parametrize("arch", ARCHS)
def test_stack_gets_the_alerts_an_sre_expects(arch, fmt):
    d = design.design(inv_for(arch, fmt), answers_for(arch))
    ids = {a["id"] for a in d["alerts"]}
    missing = EXPECTED[arch] - ids
    assert not missing, f"{arch}/{fmt}: expected alerts missing: {sorted(missing)}"
    unreviewed = ids - EXPECTED[arch] - ALLOWED_EXTRA[arch]
    assert not unreviewed, f"{arch}/{fmt}: new alerts nobody reviewed (noise?): {sorted(unreviewed)}"


@pytest.mark.parametrize("fmt", list(FORMATS))
@pytest.mark.parametrize("arch", ARCHS)
def test_iac_derived_thresholds_quote_the_iac_value(arch, fmt):
    inv = inv_for(arch, fmt)
    d = design.design(inv, answers_for(arch))
    by_id = {a["id"]: a for a in d["alerts"]}
    props = {r["name"]: r.get("props") or {} for r in inv["resources"]}
    for aid, (prop, phrase) in IAC_CITED[arch].items():
        a = by_id[aid]
        value = props[a["resource"]].get(prop)
        assert value is not None, f"{aid}: {prop} not read from the {fmt} IaC"
        assert a["threshold_source"] in ("iac", "derived"), aid
        assert phrase.format(v=_fmt(value)) in a["threshold_why"], f"{aid}: {a['threshold_why']!r}"


@pytest.mark.parametrize("arch", ARCHS)
def test_every_alert_says_where_its_threshold_came_from(arch):
    d = design.design(inv_for(arch), answers_for(arch))
    for a in d["alerts"]:
        assert a["threshold_source"] in ("iac", "answer", "evidence", "derived", "definition"), a["id"]
        assert a["threshold_why"], a["id"]
        assert a.get("reason") and a.get("action"), a["id"]
