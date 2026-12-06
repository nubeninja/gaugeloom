"""Turn a fixture's cloudformation.yaml into a CDK-style synthesized template.

`cdk synth` output differs from hand-written CloudFormation in ways the reader must survive:
JSON instead of YAML, hashed logical IDs (OrdersTable0A1B2C3D), long-form intrinsics
(Fn::GetAtt as a list, Fn::Join instead of Fn::Sub), a CDKMetadata resource, and literal
names where the app set them. This script applies those transformations so the parity test
covers the CDK path without a Node toolchain. Replace with real `cdk synth` output when
available: `npx cdk synth --output tests/fixtures/<arch>/cdk.out`.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "gaugeloom" / "scripts"))

from gaugeloom.inventory import _CfnResolver, load_cfn_file  # noqa: E402


def cdkify(template: dict) -> dict:
    res = template["Resources"]
    new_ids = {lid: lid + hashlib.sha1(lid.encode()).hexdigest()[:8].upper() for lid in res}
    resolver = _CfnResolver(template)

    def walk(v):
        if isinstance(v, dict):
            if len(v) == 1:
                ((fn, arg),) = v.items()
                if fn == "Ref" and arg in new_ids:
                    return {"Ref": new_ids[arg]}
                if fn == "Ref" and arg in resolver.params:
                    return resolver.params[arg]
                if fn == "Fn::GetAtt":
                    tgt = arg if isinstance(arg, list) else arg.split(".", 1)
                    return {"Fn::GetAtt": [new_ids.get(tgt[0], tgt[0]), tgt[1]]}
                if fn == "Fn::Sub":
                    resolved = resolver.resolve(v)
                    if isinstance(resolved, str) and not resolved.startswith("<unresolved:"):
                        return resolved
                    tpl = arg if isinstance(arg, str) else arg[0]
                    parts, rest = [], tpl
                    while "${" in rest:
                        pre, _, after = rest.partition("${")
                        name, _, rest = after.partition("}")
                        if pre:
                            parts.append(pre)
                        if name.startswith("AWS::"):
                            parts.append({"Ref": name})
                        elif "." in name:
                            lid, attr = name.split(".", 1)
                            parts.append({"Fn::GetAtt": [new_ids.get(lid, lid), attr]})
                        elif name in resolver.params:
                            parts.append(str(resolver.params[name]))
                        else:
                            parts.append({"Ref": new_ids.get(name, name)})
                    if rest:
                        parts.append(rest)
                    return {"Fn::Join": ["", parts]}
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v

    out = {"Resources": {}}
    for lid, body in res.items():
        body = walk(body)
        if "DependsOn" in body:
            deps = body["DependsOn"] if isinstance(body["DependsOn"], list) else [body["DependsOn"]]
            body["DependsOn"] = [new_ids[d] for d in deps]
        body["Metadata"] = {"aws:cdk:path": f"Stack/{lid}/Resource"}
        out["Resources"][new_ids[lid]] = body
    out["Resources"]["CDKMetadata"] = {"Type": "AWS::CDK::Metadata", "Properties": {"Analytics": "v2:deflate64:fixture"}}
    out["Parameters"] = {k: v for k, v in (template.get("Parameters") or {}).items() if "Default" not in v}
    out["Parameters"]["BootstrapVersion"] = {"Type": "AWS::SSM::Parameter::Value<String>", "Default": "/cdk-bootstrap/hnb659fds/version"}
    return out


def main() -> None:
    for arch in ("serverless-api", "three-tier"):
        src = HERE / arch / "cloudformation.yaml"
        dst = HERE / arch / "cdk.out"
        dst.mkdir(exist_ok=True)
        (dst / f"{arch.title().replace('-', '')}Stack.template.json").write_text(json.dumps(cdkify(load_cfn_file(src)), indent=1) + "\n")


if __name__ == "__main__":
    main()
