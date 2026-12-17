# Native Repair Validation & Scope Note (Run `native-run-49364057537`)

## Repair Candidate Scope (Targeted Fixes, Not Full-Template Hardening)

| Candidate | Targeted Repair | Scope Caveat |
| :--- | :--- | :--- |
| `CFN001_repaired_pipeline.yml` | **Targeted S3 public-access repair**: private S3 origin with `PublicAccessBlockConfiguration`, `BucketOwnerEnforced`, CloudFront OAC, and removal of `public-read` upload ACL. | **Not a completely hardened template**: still contains wildcard IAM permissions (`Action: "*"` and service-wide actions). |
| `CFN002_repaired_rds-sql.template` | **Targeted RDS secret & encryption repair**: obtains RDS password via Secrets Manager dynamic reference and enables storage encryption. | Focused on the flagged RDS findings only. |
| `TF001_repaired_3.tf` | **Targeted S3 ACL repair**: changes S3 bucket ACL from `public-read` to `private`. | Full pinned root `fmt`/`init`/`validate` passed. |
| `TF003_repaired_db-app.tf` | **Targeted RDS encryption & public-access repair**: enables `storage_encrypted` and disables `publicly_accessible`. | Isolated RDS resource schema passed `terraform init`/`validate` on `v0.12.31` / AWS `2.70.4`; full legacy TerraGoat root fails due to unrelated pre-existing syntax/provider-schema issues. |

## Archived Native Tool Outputs (`logs/logs/`)
- `cfn-lint 1.63.0`:
  - `CFN001_repaired_pipeline.yml`: **PASS** (exit code `0`; `cfn_CFN001_repaired_pipeline.yml.log` is 0 bytes because no warnings/errors were emitted)
  - `CFN002_repaired_rds-sql.template`: **PASS** (exit code `0`; `cfn_CFN002_repaired_rds-sql.template.log` is 0 bytes because no warnings/errors were emitted)
  - `AWS CloudFormation ValidateTemplate`: Not run (requires live AWS credentials; `cfn-lint` used for local schema/lint validation).
- `Terraform v1.17.3` & `v0.12.31` (AWS provider `2.70.4`):
  - `TF001`: `fmt`, `init`, `validate` **PASS** (exit code `0`, see `tf001_fmt.log`, `tf001_init.log`, `tf001_validate.log`).
  - `TF003_RDS_RESOURCE_SCOPE`: `init` & `validate` on `v0.12.31` / AWS `2.70.4` **PASS** (exit code `0`, see `tf003_resource_scope_init.log`, `tf003_resource_scope_validate.log`).
  - `TF003` full legacy root: **FAIL** (see `tf003_validate.log`, `tf003_validate_0_12.log`, `tf003_validate_aws_2_70.log`).
