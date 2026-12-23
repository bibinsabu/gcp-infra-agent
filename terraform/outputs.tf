output "artifact_registry_repo" {
  description = "Artifact Registry Docker repository URL"
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.agent_repo.repository_id}"
}

output "tf_state_bucket" {
  description = "GCS bucket for agent-managed Terraform remote state"
  value       = google_storage_bucket.tf_state.name
}

output "service_account_email" {
  description = "Dedicated least-privilege Service Account for the agent"
  value       = google_service_account.agent_sa.email
}

output "cloud_run_url" {
  description = "Public URL of the GCP Infra Agent UI"
  value       = var.deploy_cloud_run ? google_cloud_run_v2_service.agent[0].uri : "Set deploy_cloud_run=true after pushing Docker image"
}
