output "service_account_email" {
  value       = google_service_account.agent_reader.email
  description = "The email of the created agent reader service account."
}

output "bucket_name" {
  value       = google_storage_bucket.data_bucket.name
  description = "The name of the GCS bucket."
}