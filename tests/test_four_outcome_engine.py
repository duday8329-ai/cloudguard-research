import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "CloudGuard_Final_External_Validation"))

from Step_3_Patched_Scanner_and_Metrics.engine import scan_configuration, ENGINE_VERSION


class FourOutcomeEngineTests(unittest.TestCase):
    def test_engine_version_is_240(self):
        self.assertEqual(ENGINE_VERSION, "2.4.0")

    def test_three_state_gate_block_review_allow(self):
        block_res = scan_configuration('resource "aws_s3_bucket" "b" {\n acl = "public-read"\n}\n', "a.tf")
        self.assertEqual(block_res["gate_verdict"], "BLOCK")

        review_res = scan_configuration('module "rds" {\n source = "terraform-aws-modules/rds/aws"\n}\n', "b.tf")
        self.assertEqual(review_res["gate_verdict"], "REVIEW_REQUIRED")
        self.assertEqual(review_res["study_policy_outcomes"]["POL_AWS_RDS_PUBLIC"], "REVIEW")
        self.assertEqual(review_res["study_policy_outcomes"]["POL_AWS_RDS_ENCRYPTION"], "REVIEW")
        self.assertEqual(review_res["study_policy_outcomes"]["POL_AWS_S3_PUBLIC"], "NOT_APPLICABLE")

        allow_res = scan_configuration('resource "aws_s3_bucket" "ok" {\n acl = "private"\n}\n', "c.tf")
        self.assertEqual(allow_res["gate_verdict"], "ALLOW")

    def test_four_outcomes_in_single_terraform_scan(self):
        tf = '''
resource "aws_s3_bucket" "bad" {
  acl = "public-read"
}

resource "aws_iam_policy" "ok" {
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = ["s3:GetObject"], Resource = "*" }]
  })
}

variable "public_db" {}

resource "aws_db_instance" "db" {
  publicly_accessible = var.public_db
  storage_encrypted   = true
}
'''
        res = scan_configuration(tf, "main.tf")
        outcomes = res["study_policy_outcomes"]
        self.assertEqual(outcomes["POL_AWS_S3_PUBLIC"], "FINDING")
        self.assertEqual(outcomes["POL_AWS_IAM_WILDCARD"], "SAFE")
        self.assertEqual(outcomes["POL_AWS_RDS_PUBLIC"], "REVIEW")
        self.assertEqual(outcomes["POL_AWS_RDS_ENCRYPTION"], "SAFE")
        self.assertEqual(outcomes["POL_AWS_SG_UNRESTRICTED"], "NOT_APPLICABLE")

    def test_cloudformation_if_and_ref_return_review(self):
        cfn = '''
AWSTemplateFormatVersion: "2010-09-09"
Parameters:
  AllowedCidr:
    Type: String
Conditions:
  IsProd: !Equals ["a", "b"]
Resources:
  WebSG:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: test
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: 443
          ToPort: 443
          CidrIp: !Ref AllowedCidr
  AppDB:
    Type: AWS::RDS::DBInstance
    Properties:
      PubliclyAccessible: false
      StorageEncrypted: !If [IsProd, true, false]
'''
        res = scan_configuration(cfn, "template.yaml")
        outcomes = res["study_policy_outcomes"]
        self.assertEqual(outcomes["POL_AWS_SG_UNRESTRICTED"], "REVIEW")
        self.assertEqual(outcomes["POL_AWS_RDS_PUBLIC"], "SAFE")
        self.assertEqual(outcomes["POL_AWS_RDS_ENCRYPTION"], "REVIEW")
        self.assertEqual(outcomes["POL_AWS_S3_PUBLIC"], "NOT_APPLICABLE")
        self.assertEqual(outcomes["POL_AWS_IAM_WILDCARD"], "NOT_APPLICABLE")


if __name__ == "__main__":
    unittest.main()
