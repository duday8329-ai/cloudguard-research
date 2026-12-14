# Reviewer 1 evidence completion status

## Completed
- Retrieved all 15 pinned public source files via the GitHub repository integration, at the exact immutable revisions in the SHA-256 manifest: 8 Terraform/support files, 7 CloudFormation files, 8 repositories.
- Recorded SHA-256, Git blob SHA-1, byte length, license declaration, immutable URL and repository/path metadata.
- Archived source copies and four separate repair candidate copies in this branch.
- Replayed the five exact legacy regular-expression predicates: 13 raw hits across 10 source files (S3 public 2; RDS public 2; CIDR string 7; IAM literal wildcard 1; RDS encryption disabled 1).
- Prepared two separate blank 75-pair reviewer sheets and a coordinator template.

## Still pending
- The 15-file corpus is a purposive pilot, not the recommended >=100 Terraform plus >=100 CloudFormation files. It does not establish prevalence or broad generalization. A TerraDS dataset is a potential Terraform expansion source; CloudFormation needs a separately curated repository-diverse source set.
- Both independent human annotation sheets remain blank. No independent reviewer agreement, kappa, confusion matrix, precision, recall or F1 can be calculated honestly until human labels and third-reviewer adjudication are supplied.
- Native validation was not run. This environment has no Terraform, cfn-lint or AWS CLI executables, and the full Terraform project roots were not cloned. All candidates remain unvalidated.

## Repair candidate caveat
CFN001 changes the CloudFormation bucket property from PublicRead to Private but the same pipeline file contains a separate `aws s3 cp --acl public-read` command. That residual behavior must be reviewed; this candidate must not be described as a fully fixed deployment pipeline.

Do not run `terraform apply`. For Terraform, validate complete pinned project/module roots using fmt/init/validate. For CloudFormation, run cfn-lint on each candidate and optionally AWS ValidateTemplate. Record exact tool versions, commands, exit codes and full logs. Syntax/schema success does not prove security or semantic correctness.
