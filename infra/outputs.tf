output "url" {
  value = "https://${var.hostname}"
}

# Sensitive so they are never printed in plan/apply output or logs (they contain the account ID).
# Read them with `tofu output -raw <name>` only to set the GitHub repository variable.
output "deploy_role_arn" {
  value     = aws_iam_role.deploy.arn
  sensitive = true
}

output "ecr_repository_url" {
  value     = aws_ecr_repository.app.repository_url
  sensitive = true
}
