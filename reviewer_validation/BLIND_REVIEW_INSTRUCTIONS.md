# Blind reviewer packet instructions

Give Reviewer 1 only `blind_packets/reviewer_1_labels.csv` and Reviewer 2 only `blind_packets/reviewer_2_labels.csv`. Provide both with the 15 pinned source files, `dataset/policy_definitions.csv`, and `dataset/annotation_protocol.md`. Do not share the prediction CSV, coordinator notes, or the other reviewer's labels before both sheets are frozen.

Allowed labels: `1` (violation established), `0` (applicable resource explicitly safe), `U` (unresolved variable/module/intrinsic/parameter/context), and `NA` (no applicable resource). Reviewers should record source line numbers and a short rationale. Do not count omitted/defaulted unknown values as safe.

After both independent sheets are returned, a third reviewer adjudicates disagreements and U/NA cases in the coordinator annotation template. Preserve both original reviewer files. Compute Cohen's kappa on rows where both original reviewers supplied binary 0/1; then score adjudicated labels only. Hash and freeze the adjudicated CSV before revealing detector predictions.
