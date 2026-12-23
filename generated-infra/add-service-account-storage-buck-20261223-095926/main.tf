resource "google_service_account" "agent_reader" {
  account_id   = "agent-reader-sa"
  display_name = "Agent Reader Service Account"
  project      = "gen-lang-client-0518948364"
}

resource "google_storage_bucket" "data_bucket" {
  name                        = "gen-lang-client-0518948364-agent-data"
  location                    = "US-CENTRAL1"
  force_destroy               = true
  uniform_bucket_level_access = true
  project                     = "gen-lang-client-0518948364"
}

resource "google_storage_bucket_iam_member" "viewer_binding" {
  bucket = google_storage_bucket.data_bucket.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.agent_reader.email}"
}