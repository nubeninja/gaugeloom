import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "gaugeloom" / "scripts"))
FIXTURES = ROOT / "tests" / "fixtures"
ARCHS = ["serverless-api", "three-tier"]
FORMATS = {
    "cloudformation": "cloudformation.yaml",
    "cdk": "cdk.out",
    "terraform": "terraform.plan.json",
    "opentofu": "opentofu.plan.json",
}
