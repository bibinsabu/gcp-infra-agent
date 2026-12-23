# GCP Infra Agent — AI Terraform Architect

A portfolio-ready, **Human-in-the-Loop (HITL)** AI Infrastructure Agent hosted on **Google Cloud Run** (`min_instances = 0`) that turns natural language into validated, free-tier-safe **Terraform HCL**, with optional PIN-gated `plan`, `apply`, `destroy`, and **GitHub Pull Request** creation.

---

## Architecture

```text
User Browser (Chat + HITL UI)
        │
        ▼
Cloud Run (FastAPI + Terraform CLI + Pre-warmed Google Provider Cache)
   ├── Gemini API (google-genai) ──► Generates Terraform HCL
   ├── Free-Tier Policy Guardrail ─► Enforces allowlist & blocks costly/insecure resources
   ├── terraform fmt & validate ───► Real CLI syntax & schema validation (Public)
   ├── Admin PIN Gate (X-Admin-Pin)
   │     ├── terraform plan / apply / destroy ──► GCS Remote State Bucket
   │     └── GitHub REST API ───────────────────► Opens Pull Request in repo
   └── Secret Manager ─────────────► GEMINI_API_KEY, ADMIN_PIN, GITHUB_TOKEN
```

### Security & Cost Controls
* **Public vs. Admin Split:** Anyone visiting the URL can chat, generate Terraform, run `terraform fmt`/`validate`, and inspect the Policy Guardrail. `plan`, `apply`, `destroy`, and `Open GitHub PR` require an `ADMIN_PIN`.
* **Deterministic Free-Tier Guardrail:** Only allowlisted serverless/free-tier resources (`google_storage_bucket`, `google_pubsub_topic`, `google_pubsub_subscription`, `google_cloud_run_v2_service`, `google_service_account`, etc.) are permitted. Expensive resources (GKE, Cloud SQL, Compute VMs) and `local-exec`/`remote-exec` provisioners are blocked.
* **Least-Privilege IAM:** The Cloud Run Service Account uses scoped roles matching the allowlist—no `roles/owner` or `roles/editor`.
* **Scale-to-Zero:** Cloud Run runs with `min_instance_count = 0`, and Gemini uses the Google AI Studio Free Tier.

---

## Quick Start (Local Development)

```bash
cd app
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt

set GEMINI_API_KEY=your-ai-studio-key
set ADMIN_PIN=1234
set GCP_PROJECT_ID=gen-lang-client-0518948364

uvicorn main:app --reload --port 8080
```
Open `http://localhost:8080`.

---

## Deploy to GCP with Terraform

### 1. Authenticate `gcloud`
*(Or run these commands directly in **Google Cloud Shell**)*
```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project gen-lang-client-0518948364
```

### 2. Bootstrap Base Infra (APIs, Artifact Registry, State Bucket, Secrets, IAM)
```bash
cd terraform
terraform init
terraform apply
```

### 3. Add Secret Values to Secret Manager
```bash
echo -n "YOUR_GEMINI_API_KEY" | gcloud secrets versions add gemini-api-key --data-file=-
echo -n "YOUR_CHOSEN_ADMIN_PIN" | gcloud secrets versions add admin-pin --data-file=-
# Optional (needed for "Open GitHub PR" button; use a placeholder if skipping GitHub PRs):
echo -n "YOUR_GITHUB_PAT" | gcloud secrets versions add github-token --data-file=-
```

### 4. Build & Push the Container Image
```bash
cd ../app
gcloud builds submit --tag us-central1-docker.pkg.dev/gen-lang-client-0518948364/gcp-infra-agent/gcp-infra-agent:latest
```

### 5. Deploy Cloud Run Service
```bash
cd ../terraform
terraform apply -var="deploy_cloud_run=true"
```
Terraform will output your live `cloud_run_url`!

---

## Teardown (Clean Up Everything)
1. In the web UI, click **Destroy All** (if you applied any demo resources) so the agent-managed GCS state is empty.
2. Destroy the bootstrap infrastructure:
```bash
cd terraform
terraform destroy -var="deploy_cloud_run=true"
```
