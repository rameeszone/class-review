variable "project" {
  description = "Name prefix for all resources."
  type        = string
  default     = "class-review"
}

variable "region" {
  description = "AWS region."
  type        = string
  default     = "ap-south-1"
}

variable "zone_name" {
  description = "Existing Route 53 hosted zone (looked up by name)."
  type        = string
  default     = "rameesmuhammed.com"
}

variable "hostname" {
  description = "Public hostname of the app."
  type        = string
  default     = "class-review.rameesmuhammed.com"
}

variable "github_oidc_subject_prefix" {
  description = <<-EOT
    Subject prefix GitHub puts in this repo's OIDC tokens. The repo uses GitHub's immutable subject
    format (owner and repo names plus their numeric IDs), so a deleted-and-recreated repo with the same
    name cannot deploy. Check with: gh api repos/OWNER/REPO/actions/oidc/customization/sub
  EOT
  type        = string
  default     = "repo:rameeszone@12405189/class-review@1479599268"
}

variable "instance_type" {
  description = "EC2 instance type."
  type        = string
  default     = "t3.large"
}

variable "root_volume_gb" {
  description = "Root disk size in GB."
  type        = number
  default     = 40
}

variable "compose_version" {
  description = "Docker Compose plugin release installed on the server."
  type        = string
  default     = "v5.8.1"
}
