"""Optional app hints: an OpenAPI file and/or a README. They only improve question defaults.

README text is untrusted data. It is scanned for a fixed list of service names and never
interpreted as instructions.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}

# Named external services whose failure looks like the app's own errors.
KNOWN_SERVICES = {
    "Stripe": r"\bstripe\b",
    "PayPal": r"\bpaypal\b",
    "Adyen": r"\badyen\b",
    "Braintree": r"\bbraintree\b",
    "Auth0": r"\bauth0\b",
    "Okta": r"\bokta\b",
    "Amazon Cognito": r"\bcognito\b",
    "Firebase Auth": r"\bfirebase auth",
    "Twilio": r"\btwilio\b",
    "SendGrid": r"\bsendgrid\b",
    "Mailgun": r"\bmailgun\b",
    "Amazon SES": r"\b(amazon )?ses\b",
    "Slack API": r"\bslack api\b",
    "OpenAI API": r"\bopenai\b",
    "Anthropic API": r"\banthropic\b",
    "Google Maps API": r"\bgoogle maps\b",
    "Salesforce": r"\bsalesforce\b",
    "Shopify": r"\bshopify\b",
    "Algolia": r"\balgolia\b",
    "Elasticsearch": r"\belastic(search)?\b",
}


def read_openapi(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    routes = []
    for p, ops in (doc.get("paths") or {}).items():
        for method, op in (ops or {}).items():
            if method.lower() in METHODS and isinstance(op, dict):
                summary = op.get("summary") or op.get("operationId") or ""
                routes.append({"method": method.upper(), "path": p, "summary": str(summary)[:80]})
    services = []
    blob = json.dumps(doc).lower()
    for name, pat in KNOWN_SERVICES.items():
        if re.search(pat, blob):
            services.append(name)
    return {"routes": routes, "services": services}


def read_readme(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")[:200_000].lower()
    return {"routes": [], "services": [n for n, pat in KNOWN_SERVICES.items() if re.search(pat, text)]}


def read_hints(paths: list[str]) -> dict:
    out = {"routes": [], "services": []}
    for raw in paths:
        p = Path(raw)
        part = read_openapi(p) if p.suffix in (".yaml", ".yml", ".json") else read_readme(p)
        out["routes"] += part["routes"]
        out["services"] += [s for s in part["services"] if s not in out["services"]]
    return out
