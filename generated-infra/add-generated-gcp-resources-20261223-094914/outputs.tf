output "service_account_email" {
  value       = google_service_account.agent_read_sa.email
  description = "Email of the agent read service account."
}

output "bucket_name" {
  value       = google_storage_bucket.data_bucket.name
  description = "Name of the GCS bucket."
}