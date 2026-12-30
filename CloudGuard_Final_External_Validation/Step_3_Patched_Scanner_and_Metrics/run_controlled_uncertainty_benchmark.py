#!/usr/bin/env python3
"""Controlled uncertainty benchmark & ablation across 4-outcome, 3-outcome, and forced-binary models."""
import json
import sys
from pathlib import Path

BASE = Path("repo_push/CloudGuard_Final_External_Validation")
sys.path.insert(0, str(BASE))
from Step_3_Patched_Scanner_and_Metrics.engine import scan_configuration

OUT_JSON = Path("controlled_uncertainty_benchmark_results.json")

CASES = [
    # Pair 1: Terraform RDS Publicly Accessible (Unsafe -> Safe -> Unresolved var -> External module)
    {
        "case_id": "UC_TF_RDS_PUB_UNSAFE",
        "pair_group": "TF_RDS_PUBLIC",
        "scenario": "Explicitly unsafe property",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_RDS_PUBLIC",
        "expected": "FINDING",
        "content": 'resource "aws_db_instance" "db" {\n  publicly_accessible = true\n  storage_encrypted = true\n}\n',
    },
    {
        "case_id": "UC_TF_RDS_PUB_SAFE",
        "pair_group": "TF_RDS_PUBLIC",
        "scenario": "Explicitly safe property",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_RDS_PUBLIC",
        "expected": "SAFE",
        "content": 'resource "aws_db_instance" "db" {\n  publicly_accessible = false\n  storage_encrypted = true\n}\n',
    },
    {
        "case_id": "UC_TF_RDS_PUB_VAR",
        "pair_group": "TF_RDS_PUBLIC",
        "scenario": "Unresolved Terraform variable",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_RDS_PUBLIC",
        "expected": "REVIEW",
        "content": 'variable "public_db" {}\nresource "aws_db_instance" "db" {\n  publicly_accessible = var.public_db\n  storage_encrypted = true\n}\n',
    },
    {
        "case_id": "UC_TF_RDS_PUB_MOD",
        "pair_group": "TF_RDS_PUBLIC",
        "scenario": "External module dependency",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_RDS_PUBLIC",
        "expected": "REVIEW",
        "content": 'resource "aws_db_instance" "db" {\n  publicly_accessible = module.network.public_db\n  storage_encrypted = true\n}\n',
    },
    {
        "case_id": "UC_TF_RDS_PUB_NA",
        "pair_group": "TF_RDS_PUBLIC",
        "scenario": "Missing applicable AWS resource",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_RDS_PUBLIC",
        "expected": "NOT_APPLICABLE",
        "content": 'resource "aws_vpc" "main" {\n  cidr_block = "10.0.0.0/16"\n}\n',
    },
    # Pair 2: Terraform Security Group (Unsafe -> Safe -> Unresolved var -> External module -> NA)
    {
        "case_id": "UC_TF_SG_UNSAFE",
        "pair_group": "TF_SG",
        "scenario": "Explicitly unsafe property",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "FINDING",
        "content": 'resource "aws_security_group" "sg" {\n  ingress {\n    from_port = 22\n    to_port = 22\n    protocol = "tcp"\n    cidr_blocks = ["0.0.0.0/0"]\n  }\n}\n',
    },
    {
        "case_id": "UC_TF_SG_SAFE",
        "pair_group": "TF_SG",
        "scenario": "Explicitly safe property",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "SAFE",
        "content": 'resource "aws_security_group" "sg" {\n  ingress {\n    from_port = 22\n    to_port = 22\n    protocol = "tcp"\n    cidr_blocks = ["10.0.0.0/8"]\n  }\n}\n',
    },
    {
        "case_id": "UC_TF_SG_VAR",
        "pair_group": "TF_SG",
        "scenario": "Unresolved Terraform variable",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "REVIEW",
        "content": 'variable "allowed_cidr" {}\nresource "aws_security_group" "sg" {\n  ingress {\n    from_port = 22\n    to_port = 22\n    protocol = "tcp"\n    cidr_blocks = [var.allowed_cidr]\n  }\n}\n',
    },
    {
        "case_id": "UC_TF_SG_MOD",
        "pair_group": "TF_SG",
        "scenario": "External module dependency",
        "format": "Terraform",
        "filename": "case.tf",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "REVIEW",
        "content": 'resource "aws_security_group" "sg" {\n  ingress {\n    from_port = 22\n    to_port = 22\n    protocol = "tcp"\n    cidr_blocks = [module.bastion.cidr]\n  }\n}\n',
    },
    # Pair 3: CloudFormation SG (!Ref and !If)
    {
        "case_id": "UC_CFN_SG_UNSAFE",
        "pair_group": "CFN_SG",
        "scenario": "Explicitly unsafe property",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "FINDING",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nResources:\n  SG:\n    Type: AWS::EC2::SecurityGroup\n    Properties:\n      GroupDescription: test\n      SecurityGroupIngress:\n        - IpProtocol: tcp\n          FromPort: 22\n          ToPort: 22\n          CidrIp: "0.0.0.0/0"\n',
    },
    {
        "case_id": "UC_CFN_SG_SAFE",
        "pair_group": "CFN_SG",
        "scenario": "Explicitly safe property",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "SAFE",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nResources:\n  SG:\n    Type: AWS::EC2::SecurityGroup\n    Properties:\n      GroupDescription: test\n      SecurityGroupIngress:\n        - IpProtocol: tcp\n          FromPort: 22\n          ToPort: 22\n          CidrIp: "10.0.0.0/8"\n',
    },
    {
        "case_id": "UC_CFN_SG_REF",
        "pair_group": "CFN_SG",
        "scenario": "CloudFormation !Ref",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "REVIEW",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nParameters:\n  AllowedCidr:\n    Type: String\nResources:\n  SG:\n    Type: AWS::EC2::SecurityGroup\n    Properties:\n      GroupDescription: test\n      SecurityGroupIngress:\n        - IpProtocol: tcp\n          FromPort: 22\n          ToPort: 22\n          CidrIp: !Ref AllowedCidr\n',
    },
    {
        "case_id": "UC_CFN_SG_IF",
        "pair_group": "CFN_SG",
        "scenario": "Conditional !If expression",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_SG_UNRESTRICTED",
        "expected": "REVIEW",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nConditions:\n  IsOpen: !Equals ["a", "b"]\nResources:\n  SG:\n    Type: AWS::EC2::SecurityGroup\n    Properties:\n      GroupDescription: test\n      SecurityGroupIngress:\n        - IpProtocol: tcp\n          FromPort: 22\n          ToPort: 22\n          CidrIp: !If [IsOpen, "0.0.0.0/0", "10.0.0.0/8"]\n',
    },
    # Pair 4: CloudFormation RDS Encryption (!Ref, !If, NA)
    {
        "case_id": "UC_CFN_RDS_ENC_UNSAFE",
        "pair_group": "CFN_RDS_ENC",
        "scenario": "Explicitly unsafe property",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_RDS_ENCRYPTION",
        "expected": "FINDING",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nResources:\n  DB:\n    Type: AWS::RDS::DBInstance\n    Properties:\n      PubliclyAccessible: false\n      StorageEncrypted: false\n',
    },
    {
        "case_id": "UC_CFN_RDS_ENC_SAFE",
        "pair_group": "CFN_RDS_ENC",
        "scenario": "Explicitly safe property",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_RDS_ENCRYPTION",
        "expected": "SAFE",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nResources:\n  DB:\n    Type: AWS::RDS::DBInstance\n    Properties:\n      PubliclyAccessible: false\n      StorageEncrypted: true\n',
    },
    {
        "case_id": "UC_CFN_RDS_ENC_REF",
        "pair_group": "CFN_RDS_ENC",
        "scenario": "CloudFormation !Ref",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_RDS_ENCRYPTION",
        "expected": "REVIEW",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nParameters:\n  EncryptDb:\n    Type: String\nResources:\n  DB:\n    Type: AWS::RDS::DBInstance\n    Properties:\n      PubliclyAccessible: false\n      StorageEncrypted: !Ref EncryptDb\n',
    },
    {
        "case_id": "UC_CFN_RDS_ENC_IF",
        "pair_group": "CFN_RDS_ENC",
        "scenario": "Conditional !If expression",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_RDS_ENCRYPTION",
        "expected": "REVIEW",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nConditions:\n  IsProd: !Equals ["a", "b"]\nResources:\n  DB:\n    Type: AWS::RDS::DBInstance\n    Properties:\n      PubliclyAccessible: false\n      StorageEncrypted: !If [IsProd, true, false]\n',
    },
    {
        "case_id": "UC_CFN_RDS_ENC_NA",
        "pair_group": "CFN_RDS_ENC",
        "scenario": "Missing applicable AWS resource",
        "format": "CloudFormation",
        "filename": "case.yaml",
        "policy_sid": "POL_AWS_RDS_ENCRYPTION",
        "expected": "NOT_APPLICABLE",
        "content": 'AWSTemplateFormatVersion: "2010-09-09"\nResources:\n  Topic:\n    Type: AWS::SNS::Topic\n    Properties:\n      TopicName: alerts\n',
    },
]


def main():
    results = []
    exact_4 = 0
    exact_3 = 0
    exact_bin = 0
    transitions_ok = 0
    total_transitions = 0

    for c in CASES:
        res = scan_configuration(c["content"], c["filename"])
        out_4 = res["study_policy_outcomes"][c["policy_sid"]]
        # 3-outcome collapses SAFE and NOT_APPLICABLE into NO_FINDING
        out_3 = "NO_FINDING" if out_4 in {"SAFE", "NOT_APPLICABLE"} else out_4
        # Forced-binary collapses SAFE, REVIEW, and NOT_APPLICABLE into NO_FINDING
        out_bin = "FINDING" if out_4 == "FINDING" else "NO_FINDING"

        exp_4 = c["expected"]
        exp_3 = "NO_FINDING" if exp_4 in {"SAFE", "NOT_APPLICABLE"} else exp_4
        exp_bin = "FINDING" if exp_4 == "FINDING" else "NO_FINDING"

        # Under 4-outcome, does it match exact 4-class truth?
        # Under 3-outcome, SAFE vs NOT_APPLICABLE cannot be distinguished (so if expected is SAFE or NOT_APPLICABLE, 3-outcome conflates them!)
        # Under forced-binary, REVIEW is silently treated as NO_FINDING (conflated with SAFE/NA!)
        if out_4 == exp_4:
            exact_4 += 1
        if out_3 == exp_4:  # strict check against 4-class truth
            exact_3 += 1
        if out_bin == exp_4:
            exact_bin += 1

        results.append({
            "case_id": c["case_id"],
            "scenario": c["scenario"],
            "format": c["format"],
            "policy_sid": c["policy_sid"],
            "expected": exp_4,
            "four_outcome": out_4,
            "three_outcome": out_3,
            "forced_binary": out_bin,
        })

    # Transition check: every REVIEW case in a pair must transition from SAFE/FINDING to REVIEW
    for r in results:
        if r["expected"] == "REVIEW":
            total_transitions += 1
            if r["four_outcome"] == "REVIEW":
                transitions_ok += 1

    n = len(CASES)
    summary = {
        "total_cases": n,
        "uncertainty_transitions_preserved": f"{transitions_ok}/{total_transitions}",
        "ablation_against_4class_truth": {
            "four_outcome_exact_accuracy": round(exact_4 / n, 4),
            "four_outcome_exact_count": f"{exact_4}/{n}",
            "three_outcome_exact_accuracy": round(exact_3 / n, 4),
            "three_outcome_exact_count": f"{exact_3}/{n}",
            "forced_binary_exact_accuracy": round(exact_bin / n, 4),
            "forced_binary_exact_count": f"{exact_bin}/{n}",
        },
        "cases": results,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary["ablation_against_4class_truth"], indent=2))
    print("Uncertainty transitions preserved:", summary["uncertainty_transitions_preserved"])


if __name__ == "__main__":
    main()
