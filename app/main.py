"""FastAPI server for the Hybrid GCP Terraform Infra Agent."""

from __future__ import annotations

import hmac
import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import agent
import github_client
import guardrail
import tf_runner

app = FastAPI(title="GCP Infra Agent", version="1.0.0")
INDEX_HTML = Path(__file__).parent / "templates" / "index.html"


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []


class FilesRequest(BaseModel):
    files: dict[str, str]


class PRRequest(BaseModel):
    files: dict[str, str]
    title: str
    description: str = ""


def _require_admin(x_admin_pin: str | None) -> None:
    expected = os.getenv("ADMIN_PIN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="ADMIN_PIN is not configured on the server.",
        )
    if not x_admin_pin or not hmac.compare_digest(x_admin_pin.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid or missing Admin PIN.")


@app.get("/")
async def index():
    return FileResponse(INDEX_HTML)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/api/auth/verify")
async def verify_pin(x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    return {"authenticated": True}


@app.get("/api/config")
async def get_config():
    return {
        "project_id": tf_runner.GCP_PROJECT_ID,
        "region": tf_runner.GCP_REGION,
        "github_repo": os.getenv("GITHUB_REPO", "bibinsabu/gcp-infra-agent"),
        "github_enabled": bool(os.getenv("GITHUB_TOKEN", "").strip()),
        "allowlist": sorted(guardrail.ALLOWED_RESOURCES),
    }


@app.get("/api/state")
async def get_state():
    return {"resources": tf_runner.list_state()}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    try:
        result = agent.generate_response(req.message, req.history)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent error: {exc}") from exc

    files = result.get("files")
    guardrail_res = None
    validation_res = None

    if files:
        guardrail_obj = guardrail.check_files(files)
        guardrail_res = guardrail_obj.to_dict()
        validation_res = tf_runner.format_and_validate(files)
        files = validation_res.get("formatted_files", files)

    return {
        "explanation": result.get("explanation", ""),
        "estimated_cost": result.get("estimated_cost", ""),
        "files": files,
        "guardrail": guardrail_res,
        "validation": validation_res,
    }


@app.post("/api/plan")
async def run_plan(req: FilesRequest, x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    guardrail_obj = guardrail.check_files(req.files)
    if not guardrail_obj.passed:
        return {
            "success": False,
            "output": "Blocked by Free-Tier Policy Guardrail:\n- "
            + "\n- ".join(guardrail_obj.errors),
        }
    return tf_runner.plan(req.files)


@app.post("/api/apply")
async def run_apply(x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    res = tf_runner.apply()
    res["resources"] = tf_runner.list_state()
    return res


@app.post("/api/destroy")
async def run_destroy(x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    res = tf_runner.destroy()
    res["resources"] = tf_runner.list_state()
    return res


@app.post("/api/pr")
async def open_pr(req: PRRequest, x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    guardrail_obj = guardrail.check_files(req.files)
    if not guardrail_obj.passed:
        return {
            "success": False,
            "error": "Blocked by Free-Tier Policy Guardrail: "
            + "; ".join(guardrail_obj.errors),
        }
    resources_md = "\n".join(f"- `{r}`" for r in guardrail_obj.resources_found) or "- None"
    files_md = "\n".join(f"- `{f}`" for f in req.files.keys())
    summary = (
        f"{req.description.strip()}\n\n"
        f"### Resources to Create\n{resources_md}\n\n"
        f"### Terraform Files\n{files_md}"
    ).strip()
    return github_client.create_pull_request(
        files=req.files,
        title=req.title,
        description=summary,
    )
