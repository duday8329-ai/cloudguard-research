"""Static AWS Infrastructure-as-Code scanner for Terraform and CloudFormation.

The scanner reports explicit, statically observable configuration values. It resolves
only supported literal Terraform variable defaults and CloudFormation parameter
Defaults available in the scanned scope. Complex expressions, module inputs and
unsupported CloudFormation intrinsics remain unresolved and require review. The
scanner never connects to a cloud account.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from .rules import RULES, RULE_VERSION, SEVERITY_RANK


class CloudGuardScanError(ValueError):
    """Raised when a source file cannot be safely parsed for scanning."""


class CloudFormationLoader(yaml.SafeLoader):
    pass


def _unknown_tag(loader, tag_suffix, node):
    """Preserve CloudFormation short-form intrinsics as explicit mappings."""
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node)
    elif isinstance(node, yaml.MappingNode):
        value = loader.construct_mapping(node)
    else:
        value = None
    intrinsic = {"Ref": "Ref", "GetAtt": "Fn::GetAtt", "Sub": "Fn::Sub",
                 "Join": "Fn::Join", "If": "Fn::If", "FindInMap": "Fn::FindInMap",
                 "ImportValue": "Fn::ImportValue", "Select": "Fn::Select",
                 "Split": "Fn::Split", "Base64": "Fn::Base64"}.get(tag_suffix, f"Fn::{tag_suffix}")
    return {intrinsic: value}


CloudFormationLoader.add_multi_constructor("!", _unknown_tag)


def _load_document(content: str, filename: str) -> tuple[str, Any]:
    ext = Path(filename).suffix.lower()
    if ext == ".tf":
        try:
            import hcl2  # type: ignore
            return "Terraform", hcl2.loads(content)
        except ImportError:
            return "Terraform", _parse_hcl_subset(content)
        except Exception as exc:
            raise CloudGuardScanError(f"Terraform parse error: {exc}") from exc
    if ext in {".yaml", ".yml", ".json", ""}:
        if re.match(r"(?s)^\s*resource\s+\"", content):
            raise CloudGuardScanError("Terraform source was detected, but the filename uses a YAML/JSON extension. Save it as .tf and scan again.")
        try:
            if ext == ".json":
                parsed = json.loads(content)
            else:
                try:
                    parsed = yaml.load(content, Loader=CloudFormationLoader)
                except yaml.composer.ComposerError:
                    docs = [d for d in yaml.load_all(content, Loader=CloudFormationLoader) if isinstance(d, dict)]
                    parsed = next((d for d in docs if "Resources" in d), docs[0] if docs else {})
            if parsed is None:
                raise CloudGuardScanError("The configuration file is empty.")
            return "CloudFormation", parsed
        except CloudGuardScanError:
            raise
        except Exception as exc:
            raise CloudGuardScanError(f"YAML/JSON parse error: {exc}") from exc
    raise CloudGuardScanError("Unsupported file type. Upload .tf, .yaml, .yml, or .json files.")


def _parse_policy(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def _matching_brace(text: str, opening: int) -> int:
    depth = 0
    in_string = False
    escaped = False
    quote = ""
    for idx in range(opening, len(text)):
        ch = text[idx]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_string = False
            continue
        if ch in ('"', "'"):
            in_string, quote = True, ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return idx
    raise CloudGuardScanError("Terraform block has an unmatched opening brace.")


def _hcl_value(raw: str):
    value = raw.strip().rstrip(",")
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        tokens = re.findall(r'"((?:\\.|[^"\\])*)"|\b(true|false)\b|(-?\d+)', value)
        output = []
        for string_value, bool_value, number_value in tokens:
            if string_value:
                output.append(string_value)
            elif bool_value:
                output.append(bool_value == "true")
            elif number_value:
                output.append(int(number_value))
        for expr in re.findall(r'\b(?:var|local|module)\.[A-Za-z0-9_.-]+', value):
            if expr not in output:
                output.append(expr)
        return output
    return value


def _parse_hcl_attributes(body: str) -> dict:
    cleaned = re.sub(r"(?m)^\s*(#|//).*?$", "", body)
    attrs: dict[str, Any] = {}
    for match in re.finditer(r"(?m)^\s*([A-Za-z_][\w-]*)\s*=\s*([^\n]+)", cleaned):
        key, raw = match.group(1), match.group(2).strip()
        attrs[key] = raw if raw.startswith("jsonencode(") else _hcl_value(raw)

    # Generic nested blocks cover common Terraform structures (ingress,
    # metadata_options, root_block_device, versioning_configuration, etc.).
    blocks: dict[str, list[dict]] = {}
    for match in re.finditer(r"(?m)^\s*([A-Za-z_][\w-]*)\s*\{", cleaned):
        block_name = match.group(1)
        opening = cleaned.find("{", match.start())
        try:
            closing = _matching_brace(cleaned, opening)
        except CloudGuardScanError:
            continue
        # Ignore a brace if it is part of an attribute expression rather than
        # a top-level block (the line-anchored matcher limits this case).
        parsed = _parse_hcl_attributes(cleaned[opening + 1:closing])
        blocks.setdefault(block_name, []).append(parsed)
    for name, values in blocks.items():
        attrs[name] = values
    return attrs


def _parse_hcl_subset(content: str) -> dict:
    result = {"resource": []}
    pattern = re.compile(r'resource\s+"([^"\n]+)"\s+"([^"\n]+)"\s*\{')
    for match in pattern.finditer(content):
        opening = content.find("{", match.start())
        closing = _matching_brace(content, opening)
        rtype, name = match.group(1), match.group(2)
        result["resource"].append({rtype: {name: _parse_hcl_attributes(content[opening + 1:closing])}})
    # A project may contain variables.tf/provider.tf files with no resource
    # blocks. They are valid context files and are consumed by the project
    # scanner when resolving literal variable defaults.
    return result


def _line_for(content: str, tokens: list[str]) -> int | None:
    for token in tokens:
        if token:
            match = re.search(re.escape(str(token)), content)
            if match:
                return content.count("\n", 0, match.start()) + 1
    return None


def _source_excerpt(content: str, line: int | None) -> str:
    lines = content.splitlines()
    if not lines:
        return ""
    if line is None:
        return "\n".join(lines[:4])[:500]
    start, end = max(0, line - 2), min(len(lines), line + 2)
    return "\n".join(f"{i + 1}: {lines[i]}" for i in range(start, end))[:700]


def _iter_terraform_resources(doc: dict):
    for block in doc.get("resource", []) if isinstance(doc, dict) else []:
        if not isinstance(block, dict):
            continue
        for rtype, names in block.items():
            if not isinstance(names, dict):
                continue
            for name, config in names.items():
                if isinstance(config, dict):
                    yield rtype, str(name), config


def _as_list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _first_block(config: dict, name: str) -> dict:
    values = config.get(name, [])
    if isinstance(values, dict):
        return values
    if isinstance(values, list) and values and isinstance(values[0], dict):
        return values[0]
    return {}


_UNRESOLVED = object()


def _extract_terraform_variable_defaults(content: str) -> dict[str, Any]:
    """Read literal defaults from variable blocks in one or more .tf files."""
    defaults: dict[str, Any] = {}
    clean = _strip_hcl_comments(content)
    pattern = re.compile(r'variable\s+"([^"\n]+)"\s*\{')
    for match in pattern.finditer(clean):
        opening = clean.find("{", match.start())
        try:
            closing = _matching_brace(clean, opening)
        except CloudGuardScanError:
            continue
        attrs = _parse_hcl_attributes(clean[opening + 1:closing])
        if "default" in attrs:
            value = attrs["default"]
            if isinstance(value, str) and re.search(r'\b(var|local|module|data)\.', value):
                continue
            defaults[match.group(1)] = value
    return defaults


def _resolve_terraform_value(value: Any, variable_defaults: dict[str, Any]):
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    if not isinstance(value, str):
        return _UNRESOLVED if isinstance(value, dict) and any(k in value for k in ("${", "var", "local")) else value
    expression = value.strip().strip('"').strip()
    if expression.startswith("${") and expression.endswith("}"):
        expression = expression[2:-1].strip()
    match = re.fullmatch(r"var\.([A-Za-z_][A-Za-z0-9_]*)", expression)
    if match:
        return variable_defaults.get(match.group(1), _UNRESOLVED)
    if re.search(r'\b(var|local|module|data)\.', expression) or "${" in expression:
        return _UNRESOLVED
    return value


def _resolve_cloudformation_value(value: Any, parameters: dict[str, Any]):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, dict):
        if set(value) == {"Ref"}:
            ref = str(value["Ref"])
            parameter = parameters.get(ref, {}) if isinstance(parameters, dict) else {}
            if isinstance(parameter, dict) and "Default" in parameter:
                return _resolve_cloudformation_value(parameter["Default"], {})
            return _UNRESOLVED
        # Conditions, joins, substitutions and other intrinsic expressions are
        # deliberately unresolved unless a supported evaluator is added.
        return _UNRESOLVED
    if isinstance(value, str):
        lower = value.strip().lower()
        if lower == "true":
            return True
        if lower == "false":
            return False
        if value in parameters:
            parameter = parameters.get(value, {})
            if isinstance(parameter, dict) and "Default" in parameter:
                return _resolve_cloudformation_value(parameter["Default"], {})
        return value
    return value


def _record_unresolved(unresolved: list[dict], rule_id: str, resource: str,
                       property_name: str, expression: Any, reason: str) -> None:
    unresolved.append({"rule_id": rule_id, "resource": resource,
                       "property": property_name, "expression": str(expression),
                       "reason": reason})


def _bool(value: Any, expected: bool) -> bool:
    return value is expected


def _has_public_principal(policy: Any) -> bool:
    policy = _parse_policy(policy)
    if not isinstance(policy, dict):
        return False
    statements = policy.get("Statement", [])
    for statement in _as_list(statements):
        if not isinstance(statement, dict) or str(statement.get("Effect", "Allow")).lower() != "allow":
            continue
        principal = statement.get("Principal")
        if principal == "*":
            return True
        if isinstance(principal, dict):
            for value in principal.values():
                if "*" in [str(x) for x in _as_list(value)]:
                    return True
    return False


def _action_contains_wildcard(action: Any) -> bool:
    """AWS IAM action strings are wildcards whenever Action contains '*'.

    This deliberately inspects Action only: Resource="*" is not an
    action wildcard and must not trigger this policy by itself.
    """
    return isinstance(action, str) and "*" in action.strip()


def _has_wildcard_action(policy: Any) -> bool:
    policy = _parse_policy(policy)
    if isinstance(policy, str):
        # Used only for embedded JSON policy text. Match Action values, not
        # Resource values, and support service wildcards such as s3:Get*.
        for match in re.finditer(r'(?i)(?:"Action"|\bAction)\s*[:=]\s*("(?:\\.|[^"\\])*"|\[[^]]*\])', policy):
            rhs = match.group(1)
            if "*" in rhs:
                return True
        return False
    if not isinstance(policy, dict):
        return False
    for statement in _as_list(policy.get("Statement", [])):
        if not isinstance(statement, dict) or str(statement.get("Effect", "Allow")).lower() != "allow":
            continue
        if any(_action_contains_wildcard(action) for action in _as_list(statement.get("Action", []))):
            return True
    return False


def _policy_denies_insecure_transport(policy: Any) -> bool:
    policy = _parse_policy(policy)
    if not isinstance(policy, dict):
        return False
    for statement in _as_list(policy.get("Statement", [])):
        if not isinstance(statement, dict):
            continue
        condition = statement.get("Condition", {}) or {}
        bool_condition = condition.get("Bool", {}) if isinstance(condition, dict) else {}
        if (str(statement.get("Effect", "")).lower() == "deny"
                and isinstance(bool_condition, dict)
                and str(bool_condition.get("aws:SecureTransport", "")).lower() == "false"):
            return True
    return False


def _is_public_cidr(value: Any) -> bool:
    return any(str(v).strip() in {"0.0.0.0/0", "::/0"} for v in _as_list(value) if v is not None)


def _raw_hcl_resource_body(content: str, rtype: str, name: str) -> str:
    pattern = re.compile(r'resource\s+"' + re.escape(rtype) + r'"\s+"' + re.escape(name) + r'"\s*\{')
    match = pattern.search(content)
    if not match:
        return ""
    opening = content.find("{", match.start())
    try:
        closing = _matching_brace(content, opening)
        return content[opening + 1:closing]
    except CloudGuardScanError:
        return ""


def _strip_hcl_comments(text: str) -> str:
    """Remove HCL line/block comments without touching quoted strings."""
    out = []
    i = 0
    quote = None
    escaped = False
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if quote:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "#" or (ch == "/" and nxt == "/"):
            while i < len(text) and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            out.extend([" ", " "])
            i += 2
            while i < len(text) and not (text[i] == "*" and i + 1 < len(text) and text[i + 1] == "/"):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < len(text):
                out.extend([" ", " "])
                i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _hcl_policy_statements(body: str) -> list[str]:
    """Extract HCL/JSON-encoded statement objects without evaluating expressions."""
    body = _strip_hcl_comments(body)
    statements = []
    for effect in re.finditer(r'(?i)(?:"Effect"|\bEffect)\s*[:=]\s*"Allow"', body):
        opening = body.rfind("{", 0, effect.start())
        if opening < 0:
            continue
        try:
            closing = _matching_brace(body, opening)
        except CloudGuardScanError:
            continue
        statement = body[opening:closing + 1]
        if re.search(r'(?i)(?:"Effect"|\bEffect)\s*[:=]\s*"Allow"', statement):
            statements.append(statement)
    return statements


def _hcl_policy_has_wildcard_action(body: str) -> bool:
    # Search only Action assignments inside Allow statements. Any '*' within
    # an action token (for example s3:Get*) is a wildcard; Resource="*" is not.
    pattern = r'(?i)(?:"Action"|\bAction)\s*[:=]\s*("[^"]*\*[^"]*"|\[[^]]*\*[^]]*\])'
    return any(re.search(pattern, statement) for statement in _hcl_policy_statements(body))


def _hcl_policy_has_public_principal(body: str) -> bool:
    pattern = r'(?i)(?:"Principal"|\bPrincipal)\s*[:=]\s*(?:"\*"|\{[^}]*"?AWS"?\s*[:=]\s*"\*"|\{[^}]*"?\*"?)'
    return any(re.search(pattern, statement) for statement in _hcl_policy_statements(body))


def _hcl_attr(body: str, key: str) -> str | None:
    match = re.search(r"(?m)^\s*" + re.escape(key) + r"\s*=\s*([^\n#]+)", body)
    return match.group(1).strip().rstrip(",") if match else None


STUDY_RULE_MAP = {
    "POL_AWS_S3_PUBLIC": "S3_PUBLIC_ACCESS",
    "POL_AWS_RDS_PUBLIC": "RDS_PUBLICLY_ACCESSIBLE",
    "POL_AWS_SG_UNRESTRICTED": "SG_UNRESTRICTED_INGRESS",
    "POL_AWS_IAM_WILDCARD": "IAM_WILDCARD_ACTIONS",
    "POL_AWS_RDS_ENCRYPTION": "RDS_ENCRYPTION_DISABLED",
}
ENGINE_VERSION = "2.4.0"


def _terraform_findings(doc: dict, content: str, filename: str, variable_defaults: dict[str, Any] | None = None, unresolved: list[dict] | None = None, applicable_rules: set[str] | None = None):
    results = []
    variable_defaults = variable_defaults or _extract_terraform_variable_defaults(content)
    unresolved = unresolved if unresolved is not None else []
    applicable_rules = applicable_rules if applicable_rules is not None else set()
    for rtype, name, cfg in _iter_terraform_resources(doc):
        resource = f"{rtype}.{name}"
        raw_body = _raw_hcl_resource_body(content, rtype, name)
        if rtype == "aws_s3_bucket":
            applicable_rules.add("S3_PUBLIC_ACCESS")
            acl = str(cfg.get("acl", "")).lower().replace("_", "").replace("-", "")
            if acl in {"publicread", "publicreadwrite"}:
                results.append(("S3_PUBLIC_ACCESS", resource, "S3 bucket ACL grants public read or read/write access.", ["acl", "public-read"], "ACL value: " + acl))
            pab = _first_block(cfg, "public_access_block")
            for field in ("block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets"):
                if cfg.get(field) is False or pab.get(field) is False:
                    results.append(("S3_PUBLIC_ACCESS", resource, f"S3 public-access protection '{field}' is disabled.", [field, "false"], f"{field} = false"))
        if rtype == "aws_s3_bucket_public_access_block":
            applicable_rules.add("S3_PUBLIC_ACCESS")
            for field in ("block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets"):
                if cfg.get(field) is False:
                    results.append(("S3_PUBLIC_ACCESS", resource, f"S3 public-access protection '{field}' is disabled.", [field, "false"], f"{field} = false"))
        if rtype in {"aws_s3_bucket_policy", "aws_s3_bucket_policy_document"}:
            applicable_rules.update({"S3_PUBLIC_ACCESS", "S3_TLS_POLICY_MISSING"})
            policy = cfg.get("policy", cfg)
            if _has_public_principal(policy) or _hcl_policy_has_public_principal(raw_body):
                results.append(("S3_PUBLIC_ACCESS", resource, "S3 bucket policy contains an Allow statement for a public principal.", ["Principal", "*"], "A bucket policy grants access to Principal '*'."))
            raw_secure_deny = (bool(re.search(r'(?is)aws:SecureTransport.{0,160}(?:false|\"false\")', raw_body))
                               and bool(re.search(r'(?is)(?:Effect|\"Effect\")\s*[:=]\s*\"?Deny', raw_body)))
            if not _policy_denies_insecure_transport(policy) and not raw_secure_deny:
                results.append(("S3_TLS_POLICY_MISSING", resource, "S3 bucket policy has no explicit Deny for insecure transport.", ["PolicyDocument", "aws:SecureTransport"], "No explicit aws:SecureTransport=false Deny statement was found."))
        if rtype in {"aws_db_instance", "aws_rds_cluster_instance", "aws_rds_cluster"}:
            applicable_rules.update({"RDS_PUBLICLY_ACCESSIBLE", "RDS_ENCRYPTION_DISABLED", "RDS_BACKUP_DISABLED"})
            public_value = _resolve_terraform_value(cfg.get("publicly_accessible"), variable_defaults)
            encryption_value = _resolve_terraform_value(cfg.get("storage_encrypted"), variable_defaults)
            if "publicly_accessible" not in cfg:
                _record_unresolved(unresolved, "RDS_PUBLICLY_ACCESSIBLE", resource, "publicly_accessible", "<omitted>", "The property is omitted; provider defaults and network context are not evaluated.")
            elif public_value is True:
                results.append(("RDS_PUBLICLY_ACCESSIBLE", resource, "RDS instance is explicitly publicly accessible.", ["publicly_accessible", "true"], "publicly_accessible = true (literal or resolved variable default)"))
            elif public_value is _UNRESOLVED:
                _record_unresolved(unresolved, "RDS_PUBLICLY_ACCESSIBLE", resource, "publicly_accessible", cfg.get("publicly_accessible"), "Terraform expression has no resolvable literal default in the supplied project files.")
            if "storage_encrypted" not in cfg:
                _record_unresolved(unresolved, "RDS_ENCRYPTION_DISABLED", resource, "storage_encrypted", "<omitted>", "The property is omitted; provider defaults are not assumed to be secure or insecure.")
            elif encryption_value is False:
                results.append(("RDS_ENCRYPTION_DISABLED", resource, "RDS storage encryption is explicitly disabled.", ["storage_encrypted", "false"], "storage_encrypted = false (literal or resolved variable default)"))
            elif encryption_value is _UNRESOLVED:
                _record_unresolved(unresolved, "RDS_ENCRYPTION_DISABLED", resource, "storage_encrypted", cfg.get("storage_encrypted"), "Terraform expression has no resolvable literal default in the supplied project files.")
            if cfg.get("backup_retention_period") == 0:
                results.append(("RDS_BACKUP_DISABLED", resource, "RDS automated backup retention is explicitly set to zero days.", ["backup_retention_period", "0"], "backup_retention_period = 0"))
        if rtype == "aws_ebs_volume":
            applicable_rules.add("EBS_VOLUME_UNENCRYPTED")
        if rtype == "aws_ebs_volume" and cfg.get("encrypted") is False:
            results.append(("EBS_VOLUME_UNENCRYPTED", resource, "EBS volume encryption is explicitly disabled.", ["encrypted", "false"], "encrypted = false"))
        if rtype == "aws_instance":
            for block_name in ("root_block_device", "ebs_block_device"):
                for block in _as_list(cfg.get(block_name)):
                    if isinstance(block, dict) and block.get("encrypted") is False:
                        results.append(("EBS_VOLUME_UNENCRYPTED", resource, f"EC2 {block_name} encryption is explicitly disabled.", [block_name, "encrypted"], f"{block_name} has encrypted = false"))
        if rtype == "aws_cloudtrail":
            applicable_rules.add("CLOUDTRAIL_LOGGING_DISABLED")
        if rtype == "aws_cloudtrail" and cfg.get("enable_logging") is False:
            results.append(("CLOUDTRAIL_LOGGING_DISABLED", resource, "CloudTrail trail logging is explicitly disabled.", ["enable_logging", "false"], "enable_logging = false"))
        if rtype in {"aws_instance", "aws_launch_template"}:
            applicable_rules.add("EC2_IMDSV1_ENABLED")
            metadata = _first_block(cfg, "metadata_options")
            tokens = metadata.get("http_tokens")
            if tokens is None:
                tokens = _hcl_attr(raw_body, "http_tokens")
                if tokens and tokens.startswith('"'):
                    tokens = tokens.strip('"')
            if str(tokens).lower() == "optional":
                results.append(("EC2_IMDSV1_ENABLED", resource, "EC2 metadata configuration permits requests without IMDSv2 tokens.", ["http_tokens", "optional"], "http_tokens = optional"))
        if rtype == "aws_s3_bucket_versioning":
            applicable_rules.add("S3_VERSIONING_DISABLED")
            versioning = _first_block(cfg, "versioning_configuration")
            status = versioning.get("status", cfg.get("status"))
            if str(status).lower() == "suspended":
                results.append(("S3_VERSIONING_DISABLED", resource, "S3 bucket versioning is explicitly suspended.", ["versioning_configuration", "suspended"], "versioning_configuration.status = Suspended"))
        if rtype == "aws_lb_listener":
            applicable_rules.add("ALB_HTTP_LISTENER")
        if rtype == "aws_lb_listener" and str(cfg.get("protocol", "")).upper() == "HTTP":
            actions = _as_list(cfg.get("default_action", []))
            redirect_only = any(isinstance(action, dict) and str(action.get("type", "")).lower() == "redirect" for action in actions)
            if not redirect_only:
                results.append(("ALB_HTTP_LISTENER", resource, "Load balancer listener is explicitly configured for unencrypted HTTP without a detected redirect action.", ["protocol", "HTTP"], "protocol = HTTP"))
        if rtype == "aws_kms_key":
            applicable_rules.add("KMS_KEY_ROTATION_DISABLED")
        if rtype == "aws_kms_key" and cfg.get("enable_key_rotation") is False:
            results.append(("KMS_KEY_ROTATION_DISABLED", resource, "Customer-managed KMS key rotation is explicitly disabled.", ["enable_key_rotation", "false"], "enable_key_rotation = false"))
        if rtype in {"aws_security_group", "aws_vpc_security_group_ingress_rule", "aws_security_group_rule"}:
            if rtype != "aws_security_group_rule" or str(cfg.get("type", "")).lower() == "ingress":
                applicable_rules.add("SG_UNRESTRICTED_INGRESS")
            ingress_items = cfg.get("ingress", []) if rtype == "aws_security_group" else []
            for item in _as_list(ingress_items):
                if not isinstance(item, dict):
                    continue
                cidr_values = [item.get("cidr_blocks"), item.get("ipv6_cidr_blocks"), item.get("cidr_ipv6")]
                is_public = any(_is_public_cidr(value) for value in cidr_values if value is not None)
                if is_public:
                    ports = {item.get("from_port"), item.get("to_port")}
                    web_note = " Public ports 80/443 can be intentional for an internet-facing web endpoint; this finding remains visible and requires an explicit reviewed exception." if ports.intersection({80, 443}) else ""
                    results.append(("SG_UNRESTRICTED_INGRESS", resource, "Security-group ingress accepts traffic from an unrestricted source." + web_note, ["cidr_blocks", "0.0.0.0/0"], f"Ingress rule: {item}"))
                elif any(isinstance(x, str) and re.search(r'\b(var|local|module)\.', x) for v in cidr_values if v is not None for x in _as_list(v)):
                    _record_unresolved(unresolved, "SG_UNRESTRICTED_INGRESS", resource, "ingress CIDR", item, "Ingress CIDR is expression-driven and could not be resolved from literal project defaults.")
            if rtype == "aws_vpc_security_group_ingress_rule":
                source = cfg.get("cidr_ipv4", cfg.get("cidr_ipv6"))
                if _is_public_cidr(source):
                    port = cfg.get("from_port")
                    web_note = " Public ports 80/443 can be intentional for an internet-facing web endpoint; this finding remains visible and requires an explicit reviewed exception." if port in {80, 443} else ""
                    results.append(("SG_UNRESTRICTED_INGRESS", resource, "Security-group ingress rule has an unrestricted source." + web_note, ["cidr_ipv4", "0.0.0.0/0"], f"Ingress rule: {cfg}"))
                elif isinstance(source, str) and re.search(r'\b(var|local|module)\.', source):
                    _record_unresolved(unresolved, "SG_UNRESTRICTED_INGRESS", resource, "ingress CIDR", source, "Ingress CIDR is expression-driven and could not be resolved from literal project defaults.")
            if rtype == "aws_security_group_rule" and str(cfg.get("type", "")).lower() == "ingress":
                source_values = [cfg.get("cidr_blocks"), cfg.get("ipv6_cidr_blocks")]
                if any(_is_public_cidr(value) for value in source_values if value is not None):
                    ports = {cfg.get("from_port"), cfg.get("to_port")}
                    web_note = " Public ports 80/443 can be intentional for an internet-facing web endpoint; this finding remains visible and requires an explicit reviewed exception." if ports.intersection({80, 443}) else ""
                    results.append(("SG_UNRESTRICTED_INGRESS", resource, "Standalone security-group ingress rule has an unrestricted source." + web_note, ["cidr_blocks", "0.0.0.0/0"], f"Ingress rule: {cfg}"))
                elif any(isinstance(v, str) and re.search(r'\b(var|local|module)\.', v) for v in source_values if v is not None):
                    _record_unresolved(unresolved, "SG_UNRESTRICTED_INGRESS", resource, "ingress CIDR", cfg, "Ingress CIDR is expression-driven and could not be resolved from literal project defaults.")
        if rtype in {"aws_iam_policy", "aws_iam_role_policy", "aws_iam_user_policy", "aws_iam_group_policy", "aws_iam_role"}:
            applicable_rules.add("IAM_WILDCARD_ACTIONS")
            policy = cfg.get("policy", cfg)
            if _has_wildcard_action(policy) or _hcl_policy_has_wildcard_action(raw_body):
                results.append(("IAM_WILDCARD_ACTIONS", resource, "IAM policy allows wildcard or service-wide wildcard actions.", ["Action", "*"], "Policy contains Action '*' or a service wildcard."))

    # Module-aware uncertainty handling: uninspected Terraform module calls
    # cannot be confirmed safe or non-applicable when they target a policy domain.
    cleaned_hcl = _strip_hcl_comments(content)
    for m in re.finditer(r'(?m)^\s*module\s+"([^"]+)"\s*\{', cleaned_hcl):
        mod_name = m.group(1)
        opening = cleaned_hcl.find("{", m.start())
        try:
            closing = _matching_brace(cleaned_hcl, opening)
        except CloudGuardScanError:
            continue
        mod_body = cleaned_hcl[opening + 1 : closing]
        src_m = re.search(r'source\s*=\s*"([^"]+)"', mod_body)
        src_val = src_m.group(1) if src_m else "<module>"
        mod_ctx = f"{mod_name} {src_val} {mod_body}".lower()
        mod_res = f"module.{mod_name}"
        if any(k in mod_ctx for k in ("s3", "bucket", "acl", "block_public")):
            _record_unresolved(unresolved, "S3_PUBLIC_ACCESS", mod_res, "module", src_val, "External or uninspected Terraform module may configure S3 public access.")
        if any(k in mod_ctx for k in ("rds", "db_instance", "publicly_accessible", "storage_encrypted")):
            _record_unresolved(unresolved, "RDS_PUBLICLY_ACCESSIBLE", mod_res, "module", src_val, "External or uninspected Terraform module may configure RDS public accessibility.")
            _record_unresolved(unresolved, "RDS_ENCRYPTION_DISABLED", mod_res, "module", src_val, "External or uninspected Terraform module may configure RDS storage encryption.")
        if any(k in mod_ctx for k in ("security_group", "security-group", "ingress_cidr", "ingress_rules", "cidr_blocks")):
            _record_unresolved(unresolved, "SG_UNRESTRICTED_INGRESS", mod_res, "module", src_val, "External or uninspected Terraform module may configure security-group ingress.")
        if any(k in mod_ctx for k in ("iam", "role_policy", "policy_arn", "custom_role_policy")):
            _record_unresolved(unresolved, "IAM_WILDCARD_ACTIONS", mod_res, "module", src_val, "External or uninspected Terraform module may configure IAM policies.")

    return results


def _cloudformation_findings(doc: dict, content: str, filename: str, unresolved: list[dict] | None = None, applicable_rules: set[str] | None = None):
    results = []
    unresolved = unresolved if unresolved is not None else []
    applicable_rules = applicable_rules if applicable_rules is not None else set()
    parameters = doc.get("Parameters", {}) if isinstance(doc, dict) else {}
    resources = doc.get("Resources", {}) if isinstance(doc, dict) else {}
    if not isinstance(resources, dict):
        return results
    for logical_id, resource in resources.items():
        if not isinstance(resource, dict):
            continue
        rtype = str(resource.get("Type", ""))
        props = resource.get("Properties", {}) or {}
        if not isinstance(props, dict):
            continue
        rid = str(logical_id)
        if rtype == "AWS::S3::Bucket":
            applicable_rules.update({"S3_PUBLIC_ACCESS", "S3_VERSIONING_DISABLED"})
            acl = str(props.get("AccessControl", props.get("ACL", ""))).lower().replace("_", "").replace("-", "")
            if acl in {"publicread", "publicreadwrite"}:
                results.append(("S3_PUBLIC_ACCESS", rid, "S3 bucket ACL grants public read or read/write access.", [rid, acl], f"AccessControl: {acl}"))
            versioning = props.get("VersioningConfiguration", {}) or {}
            if isinstance(versioning, dict) and str(versioning.get("Status", "")).lower() == "suspended":
                results.append(("S3_VERSIONING_DISABLED", rid, "S3 bucket versioning is explicitly suspended.", [rid, "VersioningConfiguration"], "VersioningConfiguration.Status: Suspended"))
        if rtype == "AWS::S3::BucketPolicy":
            applicable_rules.update({"S3_PUBLIC_ACCESS", "S3_TLS_POLICY_MISSING"})
            policy = props.get("PolicyDocument", {})
            if _has_public_principal(policy):
                results.append(("S3_PUBLIC_ACCESS", rid, "S3 bucket policy allows a public principal.", [rid, "Principal"], "PolicyDocument contains an Allow statement with Principal '*'."))
            if not _policy_denies_insecure_transport(policy):
                results.append(("S3_TLS_POLICY_MISSING", rid, "S3 bucket policy has no explicit Deny for insecure transport.", [rid, "aws:SecureTransport"], "No explicit aws:SecureTransport=false Deny statement was found."))
        if rtype == "AWS::RDS::DBInstance":
            applicable_rules.update({"RDS_PUBLICLY_ACCESSIBLE", "RDS_ENCRYPTION_DISABLED", "RDS_BACKUP_DISABLED"})
            public_value = _resolve_cloudformation_value(props.get("PubliclyAccessible"), parameters)
            encryption_value = _resolve_cloudformation_value(props.get("StorageEncrypted"), parameters)
            if "PubliclyAccessible" not in props:
                _record_unresolved(unresolved, "RDS_PUBLICLY_ACCESSIBLE", rid, "PubliclyAccessible", "<omitted>", "The property is omitted; CloudFormation/provider defaults and network context are not evaluated.")
            elif public_value is True:
                results.append(("RDS_PUBLICLY_ACCESSIBLE", rid, "RDS instance is explicitly publicly accessible (literal or resolved parameter default).", [rid, "PubliclyAccessible"], "PubliclyAccessible: true"))
            elif public_value is _UNRESOLVED:
                _record_unresolved(unresolved, "RDS_PUBLICLY_ACCESSIBLE", rid, "PubliclyAccessible", props.get("PubliclyAccessible"), "CloudFormation parameter or intrinsic expression has no resolvable literal Default.")
            if "StorageEncrypted" not in props:
                _record_unresolved(unresolved, "RDS_ENCRYPTION_DISABLED", rid, "StorageEncrypted", "<omitted>", "The property is omitted; CloudFormation/provider defaults are not assumed to be secure or insecure.")
            elif encryption_value is False:
                results.append(("RDS_ENCRYPTION_DISABLED", rid, "RDS storage encryption is explicitly disabled (literal or resolved parameter default).", [rid, "StorageEncrypted"], "StorageEncrypted: false"))
            elif encryption_value is _UNRESOLVED:
                _record_unresolved(unresolved, "RDS_ENCRYPTION_DISABLED", rid, "StorageEncrypted", props.get("StorageEncrypted"), "CloudFormation parameter or intrinsic expression has no resolvable literal Default.")
            if props.get("BackupRetentionPeriod") == 0:
                results.append(("RDS_BACKUP_DISABLED", rid, "RDS automated backup retention is explicitly set to zero days.", [rid, "BackupRetentionPeriod"], "BackupRetentionPeriod: 0"))
        if rtype == "AWS::EC2::Volume":
            applicable_rules.add("EBS_VOLUME_UNENCRYPTED")
        if rtype == "AWS::EC2::Volume" and props.get("Encrypted") is False:
            results.append(("EBS_VOLUME_UNENCRYPTED", rid, "EBS volume encryption is explicitly disabled.", [rid, "Encrypted"], "Encrypted: false"))
        if rtype == "AWS::EC2::Instance":
            for mapping in _as_list(props.get("BlockDeviceMappings", [])):
                ebs = mapping.get("Ebs", {}) if isinstance(mapping, dict) else {}
                if isinstance(ebs, dict) and ebs.get("Encrypted") is False:
                    results.append(("EBS_VOLUME_UNENCRYPTED", rid, "EC2 attached EBS block-device encryption is explicitly disabled.", [rid, "BlockDeviceMappings"], "BlockDeviceMappings[].Ebs.Encrypted: false"))
        if rtype == "AWS::CloudTrail::Trail":
            applicable_rules.add("CLOUDTRAIL_LOGGING_DISABLED")
        if rtype == "AWS::CloudTrail::Trail" and props.get("IsLogging") is False:
            results.append(("CLOUDTRAIL_LOGGING_DISABLED", rid, "CloudTrail trail logging is explicitly disabled.", [rid, "IsLogging"], "IsLogging: false"))
        if rtype in {"AWS::EC2::Instance", "AWS::EC2::LaunchTemplate"}:
            applicable_rules.add("EC2_IMDSV1_ENABLED")
            metadata = props.get("MetadataOptions", {}) or {}
            if isinstance(metadata, dict) and str(metadata.get("HttpTokens", "")).lower() == "optional":
                results.append(("EC2_IMDSV1_ENABLED", rid, "EC2 metadata configuration permits requests without IMDSv2 tokens.", [rid, "MetadataOptions"], "MetadataOptions.HttpTokens: optional"))
        if rtype == "AWS::ElasticLoadBalancingV2::Listener":
            applicable_rules.add("ALB_HTTP_LISTENER")
        if rtype == "AWS::ElasticLoadBalancingV2::Listener" and str(props.get("Protocol", "")).upper() == "HTTP":
            actions = _as_list(props.get("DefaultActions", []))
            redirect_only = any(isinstance(action, dict) and str(action.get("Type", "")).lower() == "redirect" for action in actions)
            if not redirect_only:
                results.append(("ALB_HTTP_LISTENER", rid, "Load balancer listener is explicitly configured for unencrypted HTTP without a detected redirect action.", [rid, "Protocol"], "Protocol: HTTP"))
        if rtype == "AWS::KMS::Key":
            applicable_rules.add("KMS_KEY_ROTATION_DISABLED")
        if rtype == "AWS::KMS::Key" and props.get("EnableKeyRotation") is False:
            results.append(("KMS_KEY_ROTATION_DISABLED", rid, "Customer-managed KMS key rotation is explicitly disabled.", [rid, "EnableKeyRotation"], "EnableKeyRotation: false"))
        if rtype in {"AWS::EC2::SecurityGroup", "AWS::EC2::SecurityGroupIngress"}:
            applicable_rules.add("SG_UNRESTRICTED_INGRESS")
            ingress_items = props.get("SecurityGroupIngress", []) if rtype == "AWS::EC2::SecurityGroup" else [props]
            for item in _as_list(ingress_items):
                if not isinstance(item, dict):
                    continue
                source = item.get("CidrIp", item.get("CidrIpv6"))
                if _is_public_cidr(source):
                    raw_ports = (
                        _resolve_cloudformation_value(item.get("FromPort"), parameters),
                        _resolve_cloudformation_value(item.get("ToPort"), parameters),
                    )
                    ports = {p for p in raw_ports if isinstance(p, (int, str))}
                    web_note = " Public ports 80/443 can be intentional for an internet-facing web endpoint; this finding remains visible and requires an explicit reviewed exception." if ports.intersection({80, 443, "80", "443"}) else ""
                    results.append(("SG_UNRESTRICTED_INGRESS", rid, "Security-group ingress accepts traffic from an unrestricted source." + web_note, [rid, "CidrIp"], f"Ingress rule: {item}"))
                elif isinstance(source, dict):
                    _record_unresolved(unresolved, "SG_UNRESTRICTED_INGRESS", rid, "SecurityGroupIngress.Cidr", source, "CloudFormation intrinsic expression for the ingress CIDR could not be resolved.")
        if rtype in {"AWS::IAM::Policy", "AWS::IAM::ManagedPolicy", "AWS::IAM::Role", "AWS::IAM::User", "AWS::IAM::Group"}:
            applicable_rules.add("IAM_WILDCARD_ACTIONS")
            policies = _as_list(props.get("Policies", []))
            policy_docs = [props.get("PolicyDocument", {})]
            policy_docs.extend(item.get("PolicyDocument", {}) for item in policies if isinstance(item, dict))
            if any(_has_wildcard_action(policy) for policy in policy_docs):
                results.append(("IAM_WILDCARD_ACTIONS", rid, "IAM policy allows wildcard or service-wide wildcard actions.", [rid, "Action"], "PolicyDocument contains Action '*' or a service wildcard."))
    return results


def _serialize_value(value: Any) -> Any:
    """Make parsed HCL/YAML values JSON-safe for inventory comparisons."""
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


def extract_resource_inventory(content: str, filename: str) -> dict:
    """Return a best-effort resource inventory and explicit dependency graph."""
    fmt, doc = _load_document(content, filename)
    if not isinstance(doc, dict):
        raise CloudGuardScanError("The configuration root must be an object or mapping.")
    inventory: dict[str, dict] = {}
    dependencies: dict[str, list[str]] = {}
    if fmt == "Terraform":
        for rtype, name, cfg in _iter_terraform_resources(doc):
            address = f"{rtype}.{name}"
            inventory[address] = {"type": rtype, "attributes": _serialize_value(cfg)}
            deps = []
            depends_on = cfg.get("depends_on", [])
            for dep in _as_list(depends_on):
                dep_text = str(dep).strip('${" }')
                if dep_text:
                    deps.append(dep_text)
            raw = _raw_hcl_resource_body(content, rtype, name)
            for ref in re.findall(r"\b(aws_[A-Za-z0-9_]+\.[A-Za-z0-9_-]+)", raw):
                if ref != address and ref not in deps:
                    deps.append(ref)
            dependencies[address] = sorted(set(deps))
    else:
        resources = doc.get("Resources", {})
        if isinstance(resources, dict):
            for logical_id, resource in resources.items():
                if not isinstance(resource, dict):
                    continue
                address = str(logical_id)
                inventory[address] = {"type": resource.get("Type", "Unknown"), "attributes": _serialize_value(resource.get("Properties", {}))}
                deps = [str(x) for x in _as_list(resource.get("DependsOn", []))]
                raw = json.dumps(resource, default=str)
                for ref in re.findall(r'"(?:Ref|Fn::GetAtt)"\s*:\s*(?:\[\s*)?"([A-Za-z0-9]+)', raw):
                    if ref != address and ref not in deps:
                        deps.append(ref)
                dependencies[address] = sorted(set(deps))
    return {"format": fmt, "resources": inventory, "dependencies": dependencies}


def scan_configuration(content: str, filename: str, policy_overrides: dict | None = None, variable_defaults: dict[str, Any] | None = None, block_at: str = "high") -> dict:
    if not content or not content.strip():
        raise CloudGuardScanError("The configuration file is empty.")
    if len(content.encode("utf-8")) > 1024 * 1024:
        raise CloudGuardScanError("File exceeds the 1 MB scan limit.")
    fmt, doc = _load_document(content, filename)
    if not isinstance(doc, dict):
        raise CloudGuardScanError("The configuration root must be an object or mapping.")
    unresolved: list[dict] = []
    applicable_rules: set[str] = set()
    if fmt == "Terraform":
        defaults = dict(variable_defaults or {})
        defaults.update(_extract_terraform_variable_defaults(content))
        raw_findings = _terraform_findings(doc, content, filename, defaults, unresolved, applicable_rules)
    else:
        raw_findings = _cloudformation_findings(doc, content, filename, unresolved, applicable_rules)
    defaults = {r["rule_id"]: r for r in RULES}
    overrides = policy_overrides or {}
    findings = []
    seen = {}
    for rule_id, resource, message, tokens, evidence in raw_findings:
        default = defaults[rule_id]
        config = overrides.get(rule_id, default)
        if not config.get("enabled", True):
            continue
        key = (rule_id, resource)
        if key in seen:
            existing = findings[seen[key]]
            if message not in existing["message"]:
                existing["message"] += " " + message
            if evidence not in existing["evidence"]:
                existing["evidence"] += "\n- Additional evidence: " + evidence
            continue
        line = _line_for(content, [resource.split(".")[-1], *tokens])
        seen[key] = len(findings)
        findings.append({
            "rule_id": rule_id,
            "title": config.get("name", default["name"]),
            "severity": config.get("severity", default["severity"]),
            "resource": resource,
            "file_path": filename,
            "line_number": line,
            "message": message,
            "evidence": evidence + "\n\n" + _source_excerpt(content, line),
            "remediation": config.get("remediation", default["remediation"]),
            "control_reference": config.get("control_reference", default["control_reference"]),
            "risk_points": int(config.get("risk_points", default["risk_points"])),
            "status": "open",
        })
    score = max(0, 100 - min(100, sum(f["risk_points"] for f in findings)))
    if score >= 85:
        risk_level = "Low"
    elif score >= 65:
        risk_level = "Moderate"
    elif score >= 40:
        risk_level = "High"
    else:
        risk_level = "Critical"
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in ("critical", "high", "medium", "low", "info")}
    context_review_count = sum(1 for f in findings if "requires an explicit reviewed exception" in f["message"])
    enabled_rules = sum(1 for rule in RULES if overrides.get(rule["rule_id"], {}).get("enabled", True))
    summary = {"total_findings": len(findings), "by_severity": counts, "by_rule": {},
               "security_score": score, "risk_level": risk_level,
               "policy_version": RULE_VERSION, "rules_evaluated": enabled_rules,
               "unresolved_count": len(unresolved), "context_review_count": context_review_count}
    for finding in findings:
        summary["by_rule"][finding["rule_id"]] = summary["by_rule"].get(finding["rule_id"], 0) + 1
    finding_rules = {f["rule_id"] for f in findings}
    unresolved_rules = {u["rule_id"] for u in unresolved}
    policy_outcomes: dict[str, str] = {}
    for rule in RULES:
        rid = rule["rule_id"]
        if not overrides.get(rid, {}).get("enabled", True):
            continue
        if rid in finding_rules:
            policy_outcomes[rid] = "FINDING"
        elif rid in unresolved_rules:
            policy_outcomes[rid] = "REVIEW"
        elif rid in applicable_rules:
            policy_outcomes[rid] = "SAFE"
        else:
            policy_outcomes[rid] = "NOT_APPLICABLE"
    study_policy_outcomes = {
        sid: policy_outcomes.get(rid, "NOT_APPLICABLE")
        for sid, rid in STUDY_RULE_MAP.items()
    }
    threshold_rank = SEVERITY_RANK.get(block_at.lower(), 3)
    has_blocking = any(SEVERITY_RANK.get(f["severity"].lower(), 0) >= threshold_rank for f in findings)
    has_review = bool(unresolved) or any(v == "REVIEW" for v in policy_outcomes.values())
    if has_blocking:
        gate_verdict = "BLOCK"
    elif has_review:
        gate_verdict = "REVIEW_REQUIRED"
    else:
        gate_verdict = "ALLOW"
    summary["gate_verdict"] = gate_verdict
    return {
        "format": fmt,
        "engine_version": ENGINE_VERSION,
        "gate_verdict": gate_verdict,
        "findings": findings,
        "unresolved": unresolved,
        "applicable_rules": sorted(applicable_rules),
        "policy_outcomes": policy_outcomes,
        "study_policy_outcomes": study_policy_outcomes,
        "summary": summary,
    }


def scan_project_sources(sources: dict[str, str], policy_overrides: dict | None = None) -> dict:
    """Scan a map of relative paths to text, sharing literal Terraform defaults.

    This supports directory/project scans so a resource file can resolve a
    variable default declared in a sibling .tf file. It intentionally does
    not evaluate modules, locals, provider defaults, remote state or dynamic
    expressions; unresolved references remain review items.
    """
    if not sources:
        raise CloudGuardScanError("The project contains no supported IaC source files.")
    supported = {name: text for name, text in sources.items()
                 if Path(name).suffix.lower() in {".tf", ".yaml", ".yml", ".json"}}
    if not supported:
        raise CloudGuardScanError("No .tf, .yaml, .yml or .json files were found in the project.")
    total_bytes = sum(len(text.encode("utf-8")) for text in supported.values())
    if total_bytes > 10 * 1024 * 1024:
        raise CloudGuardScanError("Project IaC sources exceed the 10 MB scan limit.")
    # Terraform modules are isolated scopes. Resolve only defaults declared in
    # the same module directory as a resource file; never merge sibling modules'
    # variables merely because they share a repository scan.
    defaults_by_directory: dict[str, dict[str, Any]] = {}
    for name, text in supported.items():
        if Path(name).suffix.lower() == ".tf":
            directory = Path(name).parent.as_posix()
            scoped = defaults_by_directory.setdefault(directory, {})
            scoped.update(_extract_terraform_variable_defaults(text))
    findings: list[dict] = []
    unresolved: list[dict] = []
    formats: set[str] = set()
    for name in sorted(supported):
        defaults = defaults_by_directory.get(Path(name).parent.as_posix(), {})
        result = scan_configuration(supported[name], name, policy_overrides, defaults)
        formats.add(result["format"])
        findings.extend(result["findings"])
        unresolved.extend(result.get("unresolved", []))
    rules = {rule["rule_id"]: rule for rule in RULES}
    score = max(0, 100 - min(100, sum(int(f["risk_points"]) for f in findings)))
    if score >= 85:
        level = "Low"
    elif score >= 65:
        level = "Moderate"
    elif score >= 40:
        level = "High"
    else:
        level = "Critical"
    counts = {severity: sum(1 for item in findings if item["severity"] == severity)
              for severity in ("critical", "high", "medium", "low", "info")}
    context_review_count = sum(1 for item in findings if "requires an explicit reviewed exception" in item["message"])
    by_rule: dict[str, int] = {}
    for item in findings:
        by_rule[item["rule_id"]] = by_rule.get(item["rule_id"], 0) + 1
    return {
        "format": " + ".join(sorted(formats)) + " project",
        "files_scanned": len(supported),
        "findings": findings,
        "unresolved": unresolved,
        "summary": {"total_findings": len(findings), "by_severity": counts,
                    "by_rule": by_rule, "security_score": score,
                    "risk_level": level, "policy_version": RULE_VERSION,
                    "rules_evaluated": sum(1 for rule in RULES if (policy_overrides or {}).get(rule["rule_id"], {}).get("enabled", True)),
                    "unresolved_count": len(unresolved), "context_review_count": context_review_count,
                    "files_scanned": len(supported)}
    }
