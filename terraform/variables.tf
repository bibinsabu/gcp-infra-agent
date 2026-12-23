variable "project_id" {
  description = "GCP Project ID"
  type        = string
  default     = "gen-lang-client-0518948364"
}

variable "region" {
  description = "GCP Region"
  type        = string
  default     = "us-central1"
}

variable "github_repo" {
  description = "GitHub repository (owner/repo) for PR creation"
  type        = string
  default     = "bibinsabu/gcp-infra-agent"
}

variable "deploy_cloud_run" {
  description = "Set to true after building and pushing the Docker image to Artifact Registry"
  type        = bool
  default     = false
}

variable "image_tag" {
  description = "Docker image tag for the Cloud Run service"
  type        = string
  default     = "latest"
}
