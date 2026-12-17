resource "aws_s3_bucket" "public" {
  bucket = "public-pragmatic-terraform"
  acl    = "private"

  cors_rule {
    allowed_origins = ["https://example.com"]
    allowed_methods = ["GET"]
    allowed_headers = ["*"]
    max_age_seconds = 3000
  }
}
