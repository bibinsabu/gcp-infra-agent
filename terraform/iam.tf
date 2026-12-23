resource "google_service_account" "agent_sa" {
  account_id   = "gcp-infra-agent-sa"
  display_name = "GCP Infra Agent Service Account"

  depends_on = [google_project_service.enabled_apis]
}

locals {
  # Scoped to the Free-Tier Allowlist (no roles/owner or roles/editor)
  agent_roles = [
    "roles/storage.admin",
    "roles/pubsub.admin",
    "roles/run.admin",
    "roles/iam.serviceAccountAdmin",
    "roles/cloudscheduler.admin",
    "roles/secretmanager.secretAccessor",
    "roles/viewer",
  ]
}

resource "google_project_iam_member" "agent_roles" {
  for_each = toset(local.agent_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.agent_sa.email}"
}
