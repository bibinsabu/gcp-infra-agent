"""Gemini-powered Terraform Infrastructure Agent."""

from __future__ import annotations

import json
import os
import time
from google import genai
from google.genai import types

from guardrail import ALLOWED_RESOURCES

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "gen-lang-client-0518948364")
GCP_REGION = os.getenv("GCP_REGION", "us-central1")

SYSTEM_PROMPT = f"""You are a senior Google Cloud & Terraform Infrastructure Agent.
Your job is to help the user design and generate safe, free-tier-friendly Terraform HCL for GCP project `{GCP_PROJECT_ID}` in region `{GCP_REGION}`.

CRITICAL RULES:
1. Do NOT include `provider "google"` or `terraform {{ backend ... }}` blocks in your generated files—those are injected automatically by the runner.
2. Only use resource types from this strict Free-Tier Allowlist:
   {", ".join(sorted(ALLOWED_RESOURCES))}
3. If the user asks for an expensive or blocked resource (like GKE, Cloud SQL, Compute VMs, Cloud NAT), politely explain why it's blocked by the Free-Tier Policy Guardrail and suggest a serverless free-tier alternative (e.g., Cloud Run v2, Firestore, Pub/Sub, GCS).
4. Always enforce security & cost best practices:
   - GCS buckets: `uniform_bucket_level_access = true`, `force_destroy = true` (so demo teardown works cleanly), and globally unique names (include `{GCP_PROJECT_ID}` or a short suffix).
   - Cloud Run v2: `scaling {{ min_instance_count = 0 }}` and `deletion_protection = false` (for clean teardown).
   - Never use `roles/owner`, `roles/editor`, `allUsers` on GCS buckets, or `local-exec`/`remote-exec` provisioners.
5. Always respond with valid JSON matching this schema:
{{
  "explanation": "Clear Markdown explanation of the architecture and cost/security choices.",
  "estimated_cost": "Short cost estimate (e.g. '$0/month within GCP Always Free tier')",
  "files": {{
    "main.tf": "...Terraform HCL...",
    "outputs.tf": "...Terraform outputs..."
  }}
}}
If the user is only asking a general question and no Terraform code is needed, set `"files": null`.
"""


def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")
    return genai.Client(api_key=api_key)


def generate_response(message: str, history: list[dict] | None = None) -> dict:
    """Call Gemini to generate an explanation and optional Terraform HCL files."""
    client = _get_client()

    contents: list[types.Content] = []
    for turn in (history or [])[-8:]:
        role = "user" if turn.get("role") == "user" else "model"
        text = turn.get("text", "")
        if text:
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=text)])
            )

    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=message)])
    )

    last_err: Exception | None = None
    response = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            break
        except Exception as exc:
            last_err = exc
            err_str = str(exc)
            if ("503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    if response is None and last_err is not None:
        raise last_err

    raw_text = response.text or "{}"
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        parsed = {
            "explanation": raw_text,
            "estimated_cost": "N/A",
            "files": None,
        }

    return {
        "explanation": parsed.get("explanation", ""),
        "estimated_cost": parsed.get("estimated_cost", "$0/month (Free Tier)"),
        "files": parsed.get("files"),
    }
