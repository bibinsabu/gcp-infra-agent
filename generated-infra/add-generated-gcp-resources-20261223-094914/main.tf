resource "google_service_account" "agent_read_sa" {
  account_id   = "agent-read-sa"
  display_name = "Agent Read Service Account"
}

resource "google_storage_bucket" "data_bucket" {
  name                        = "gen-lang-client-0518948364-agent-data"
  location                    = "US-CENTRAL1"
  uniform_bucket_level_access = true
  force_destroy               = true
}

resource "google_storage_bucket_iam_member" "bucket_viewer" {
  bucket = google_storage_bucket.data_bucket.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.agent_read_sa.email}"
}