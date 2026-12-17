"""CloudGuard's versioned AWS IaC policy catalogue.

Rules intentionally detect explicit, statically visible risky values. Unknown or
omitted cloud defaults are not guessed; see the README for coverage limits.
"""

RULES = [
    {
        "rule_id": "S3_PUBLIC_ACCESS", "name": "Public S3 bucket access", "severity": "critical", "risk_points": 30,
        "description": "Detects S3 bucket ACLs, bucket policies, or public-access settings that can expose objects publicly.",
        "control_reference": "CIS AWS Foundations – S3 access controls",
        "remediation": "Remove public ACL grants and public bucket-policy principals. Enable all S3 Block Public Access settings and review intended sharing through a controlled access mechanism."
    },
    {
        "rule_id": "RDS_PUBLICLY_ACCESSIBLE", "name": "Publicly accessible RDS instance", "severity": "high", "risk_points": 22,
        "description": "Detects database instances explicitly configured for public network accessibility.",
        "control_reference": "CIS AWS Foundations – RDS network exposure",
        "remediation": "Set PubliclyAccessible to false and place the database in private subnets. Review application connectivity before changing network settings."
    },
    {
        "rule_id": "SG_UNRESTRICTED_INGRESS", "name": "Unrestricted security-group ingress", "severity": "critical", "risk_points": 30,
        "description": "Detects ingress rules that allow traffic from all IPv4 or IPv6 addresses, or all protocols.",
        "control_reference": "CIS AWS Foundations – Network security",
        "remediation": "Replace broad CIDR ranges with the minimum approved source ranges and restrict the required ports and protocols. Confirm application dependencies before deployment."
    },
    {
        "rule_id": "IAM_WILDCARD_ACTIONS", "name": "Wildcard IAM permissions", "severity": "high", "risk_points": 22,
        "description": "Detects IAM policy statements granting Action '*' or service-wide wildcard actions.",
        "control_reference": "AWS IAM security best practices – Least privilege",
        "remediation": "Replace wildcard actions with only the specific API actions required by the workload. Validate permissions using a representative test role."
    },
    {
        "rule_id": "RDS_ENCRYPTION_DISABLED", "name": "RDS storage encryption disabled", "severity": "high", "risk_points": 18,
        "description": "Detects RDS instances explicitly configured with storage encryption disabled.",
        "control_reference": "CIS AWS Foundations – Data protection",
        "remediation": "Enable storage encryption using an approved KMS key. For existing databases, plan the required snapshot and migration process rather than changing production settings blindly."
    },
    {
        "rule_id": "EBS_VOLUME_UNENCRYPTED", "name": "EBS volume encryption disabled", "severity": "high", "risk_points": 18,
        "description": "Detects EBS volumes or instance root/data volumes explicitly configured without encryption.",
        "control_reference": "CIS AWS Foundations – EBS encryption",
        "remediation": "Enable EBS encryption using the approved KMS key. For existing volumes, plan a snapshot and encrypted-volume migration."
    },
    {
        "rule_id": "CLOUDTRAIL_LOGGING_DISABLED", "name": "CloudTrail logging disabled", "severity": "high", "risk_points": 20,
        "description": "Detects CloudTrail trails explicitly configured not to write management or data events.",
        "control_reference": "CIS AWS Foundations – Audit logging",
        "remediation": "Enable trail logging and verify the destination bucket, log-file validation, access controls and retention policy."
    },
    {
        "rule_id": "EC2_IMDSV1_ENABLED", "name": "EC2 IMDSv1 permitted", "severity": "high", "risk_points": 18,
        "description": "Detects EC2 metadata options that do not require IMDSv2 session tokens.",
        "control_reference": "AWS EC2 security best practices – Instance metadata",
        "remediation": "Set HttpTokens to required (Terraform: http_tokens = required). Test workloads that retrieve instance metadata before deployment."
    },
    {
        "rule_id": "S3_VERSIONING_DISABLED", "name": "S3 bucket versioning suspended", "severity": "medium", "risk_points": 10,
        "description": "Detects S3 buckets with versioning explicitly suspended or disabled.",
        "control_reference": "AWS S3 data protection – Versioning",
        "remediation": "Enable S3 bucket versioning and confirm lifecycle policies and retention requirements."
    },
    {
        "rule_id": "RDS_BACKUP_DISABLED", "name": "RDS automated backups disabled", "severity": "high", "risk_points": 16,
        "description": "Detects RDS instances configured with a zero-day backup retention period.",
        "control_reference": "AWS RDS resilience – Automated backups",
        "remediation": "Set an approved non-zero backup retention period and validate restore procedures and recovery objectives."
    },
    {
        "rule_id": "ALB_HTTP_LISTENER", "name": "Application load balancer uses HTTP", "severity": "medium", "risk_points": 12,
        "description": "Detects application load balancer listeners explicitly configured for HTTP rather than TLS termination.",
        "control_reference": "AWS ELB security best practices – In-transit encryption",
        "remediation": "Use an HTTPS listener with an approved certificate and redirect or disable the HTTP listener where appropriate."
    },
    {
        "rule_id": "KMS_KEY_ROTATION_DISABLED", "name": "KMS key rotation disabled", "severity": "medium", "risk_points": 10,
        "description": "Detects customer-managed KMS keys explicitly configured without automatic key rotation.",
        "control_reference": "AWS KMS best practices – Key lifecycle",
        "remediation": "Enable automatic key rotation for eligible symmetric customer-managed keys and document exceptions."
    },
    {
        "rule_id": "S3_TLS_POLICY_MISSING", "name": "S3 bucket policy does not explicitly deny insecure transport", "severity": "low", "risk_points": 6,
        "description": "Detects an S3 bucket policy that has no explicit Deny for aws:SecureTransport=false.",
        "control_reference": "AWS S3 security best practices – Secure transport",
        "remediation": "Add and test an explicit Deny statement for aws:SecureTransport=false. Confirm integrations use HTTPS before enforcing."
    },
]

SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
RULE_VERSION = "2026.12"
