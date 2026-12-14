# Corpus expansion plan

The 15-file pilot is pinned and hashed. The reviewer's suggested target is >=100 Terraform and >=100 CloudFormation files from unrelated repositories, with approximately >=20 resolved positives and >=20 resolved negatives per policy where feasible.

## Terraform candidate source
TerraDS is a research dataset of public Terraform HCL programs. The 2026 Zenodo record describes a corpus covering 82,749 licensed open-source repositories and offers large archive/database downloads. It is a candidate source for selecting 100 files with repository diversity, license/provenance and resource-type filtering. It must be sampled, pinned and hashed; do not randomly select many files from the same repository.

## CloudFormation candidate source
Use public CloudFormation repositories and examples, including repository-diverse projects in the AWS CloudFormation template ecosystem. Pin repository commits and paths. Avoid counting multiple copies/forks of the same template as independent observations.

## Sampling protocol
1. Freeze repository and commit SHA before selecting files.
2. Record repository, path, source format, license, commit, SHA-256 and source retrieval date.
3. Deduplicate exact hashes and likely forks/duplicate templates.
4. Stratify by resource types and candidate policy coverage; do not choose only examples containing violations.
5. Keep all files from one repository in one evaluation split.
6. Expand the annotation design to one row per (file_id, policy_sid); two reviewers label blind; third reviewer adjudicates.
7. Report sample size, unresolved/NA exclusions and per-policy positive/negative denominators.

TerraDS references: https://zenodo.org/records/20339474 and https://doi.org/10.1109/MSR66628.2025.00101. The TerraDS source is a potential dataset for Terraform only; it does not satisfy the CloudFormation portion.
