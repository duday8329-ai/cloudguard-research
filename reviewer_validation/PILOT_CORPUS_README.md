# Pinned 15-file pilot corpus

All 15 source files are archived under `pilot_sources/` from the immutable source commit SHAs in `pilot_source_manifest.sha256.csv`. SHA-256 is calculated over the UTF-8 source text returned by GitHub. Git blob SHA-1 is recorded separately. The sources originate from 8 public repositories; retain the recorded repository licenses/NOTICE files and attributions.

This is a purposively selected pilot: 8 Terraform/support files and 7 CloudFormation files. It is not a random production sample. The annotation unit is one file-policy pair, producing 75 review rows.

Blind reviewer sheets are under `blind_packets/`. Each has no detector outputs or candidate-focus hints. Use the annotation protocol for label definitions and handling of unresolved values. Do not interpret 13 legacy regex matches as accuracy metrics.

Expansion target: at least 100 Terraform and 100 CloudFormation files from unrelated repositories, with enough resolved positives and negatives per policy when available. Keep repository groups intact in train/test splits. Expansion and independent labels are not complete in this pilot package.
