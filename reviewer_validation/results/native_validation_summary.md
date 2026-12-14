# Native validation summary - Reviewer 1

Workflow run: https://github.com/duday8329-ai/cloudguard-research/actions/runs/49364057537
Artifact: https://github.com/duday8329-ai/cloudguard-research/actions/runs/49364057537/artifacts/16797480064
Environment: Ubuntu 26.04; Terraform CLI v1.17.3 and v0.12.31; AWS provider v2.70.4 for the resource-scope test; cfn-lint v1.63.0.

- TF001: full-root terraform fmt/init/validate PASS.
- TF003 full root: BLOCKED. The unchanged baseline fails on legacy syntax/provider issues; the candidate full root also fails on unrelated legacy resource schema arguments. No full-root pass is claimed.
- TF003 edited aws_db_instance RDS resource: isolated terraform init and validate PASS with Terraform v0.12.31/AWS provider 2.70.4. This is resource-scope evidence only.
- CFN001: cfn-lint PASS with no warnings/errors. Candidate uses a private S3 bucket with public-access blocks, BucketOwnerEnforced and CloudFront Origin Access Control; public-read upload ACL removed.
- CFN002: cfn-lint PASS with no warnings/errors. RDS password comes from Secrets Manager via dynamic reference.
- AWS CloudFormation ValidateTemplate not run. No infrastructure deployed and no terraform apply run.

Native syntax/schema validation does not establish security, operational intent or application semantics. Independent human labels remain outstanding.
