"""Safe subprocess wrapper for Terraform CLI operations."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WORKSPACE_DIR = Path(os.getenv("TF_WORKSPACE_DIR", "/tmp/tf-agent-workspace"))
VALIDATE_DIR = Path(os.getenv("TF_VALIDATE_DIR", "/tmp/tf-agent-validate"))
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "gen-lang-client-0518948364")
GCP_REGION = os.getenv("GCP_REGION", "us-central1")
TF_STATE_BUCKET = os.getenv("TF_STATE_BUCKET", "")
TF_STATE_PREFIX = os.getenv("TF_STATE_PREFIX", "agent-managed")


def _run_tf(args: list[str], cwd: Path, timeout: int = 180) -> tuple[int, str]:
    env = os.environ.copy()
    env["TF_IN_AUTOMATION"] = "1"
    proc = subprocess.run(
        ["terraform", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    output = (proc.stdout + "\n" + proc.stderr).strip()
    return proc.returncode, output


def _provider_tf() -> str:
    return (
        'terraform {\n'
        '  required_version = ">= 1.6.0"\n'
        '  required_providers {\n'
        '    google = {\n'
        '      source  = "hashicorp/google"\n'
        '      version = "~> 6.0"\n'
        '    }\n'
        '  }\n'
        '}\n\n'
        'provider "google" {\n'
        f'  project = "{GCP_PROJECT_ID}"\n'
        f'  region  = "{GCP_REGION}"\n'
        '}\n'
    )


def _backend_tf() -> str:
    if not TF_STATE_BUCKET:
        return ""
    return (
        'terraform {\n'
        '  backend "gcs" {\n'
        f'    bucket = "{TF_STATE_BUCKET}"\n'
        f'    prefix = "{TF_STATE_PREFIX}"\n'
        '  }\n'
        '}\n'
    )


def _write_tf_dir(target: Path, files: dict[str, str], include_backend: bool) -> None:
    target.mkdir(parents=True, exist_ok=True)
    # Remove old generated .tf files except .terraform/ and local state
    for item in target.glob("*.tf"):
        item.unlink()

    (target / "provider.tf").write_text(_provider_tf(), encoding="utf-8")
    if include_backend:
        backend_hcl = _backend_tf()
        if backend_hcl:
            (target / "backend.tf").write_text(backend_hcl, encoding="utf-8")

    for filename, content in files.items():
        safe_name = Path(filename).name
        if not safe_name.endswith(".tf") or safe_name in {"provider.tf", "backend.tf"}:
            continue
        (target / safe_name).write_text(content, encoding="utf-8")


def format_and_validate(files: dict[str, str]) -> dict:
    """Format generated HCL and run `terraform validate` without touching remote state."""
    if VALIDATE_DIR.exists():
        shutil.rmtree(VALIDATE_DIR, ignore_errors=True)
    _write_tf_dir(VALIDATE_DIR, files, include_backend=False)

    _run_tf(["fmt", "-no-color"], cwd=VALIDATE_DIR, timeout=30)

    # Read back formatted files
    formatted: dict[str, str] = {}
    for filename in files:
        safe_name = Path(filename).name
        fp = VALIDATE_DIR / safe_name
        if fp.exists():
            formatted[safe_name] = fp.read_text(encoding="utf-8")

    init_code, init_out = _run_tf(
        ["init", "-backend=false", "-no-color", "-input=false"],
        cwd=VALIDATE_DIR,
        timeout=120,
    )
    if init_code != 0:
        return {
            "valid": False,
            "formatted_files": formatted or files,
            "output": f"terraform init failed:\n{init_out}",
        }

    val_code, val_out = _run_tf(["validate", "-no-color"], cwd=VALIDATE_DIR, timeout=60)
    return {
        "valid": val_code == 0,
        "formatted_files": formatted or files,
        "output": val_out,
    }


def plan(files: dict[str, str]) -> dict:
    """Write files to active workspace, init remote state, and run `terraform plan`."""
    _write_tf_dir(WORKSPACE_DIR, files, include_backend=True)

    init_code, init_out = _run_tf(
        ["init", "-reconfigure", "-no-color", "-input=false"],
        cwd=WORKSPACE_DIR,
        timeout=120,
    )
    if init_code != 0:
        return {"success": False, "output": f"terraform init failed:\n{init_out}"}

    code, out = _run_tf(
        ["plan", "-no-color", "-input=false"],
        cwd=WORKSPACE_DIR,
        timeout=180,
    )
    return {"success": code == 0, "output": out}


def apply() -> dict:
    """Run `terraform apply -auto-approve` in the active workspace."""
    if not WORKSPACE_DIR.exists():
        return {"success": False, "output": "No planned workspace found. Run Plan first."}
    code, out = _run_tf(
        ["apply", "-auto-approve", "-no-color", "-input=false"],
        cwd=WORKSPACE_DIR,
        timeout=300,
    )
    return {"success": code == 0, "output": out}


def destroy() -> dict:
    """Run `terraform destroy -auto-approve` in the active workspace."""
    if not WORKSPACE_DIR.exists():
        WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    if TF_STATE_BUCKET and not (WORKSPACE_DIR / "backend.tf").exists():
        (WORKSPACE_DIR / "provider.tf").write_text(_provider_tf(), encoding="utf-8")
        (WORKSPACE_DIR / "backend.tf").write_text(_backend_tf(), encoding="utf-8")
        _run_tf(["init", "-reconfigure", "-no-color", "-input=false"], cwd=WORKSPACE_DIR)

    code, out = _run_tf(
        ["destroy", "-auto-approve", "-no-color", "-input=false"],
        cwd=WORKSPACE_DIR,
        timeout=300,
    )
    return {"success": code == 0, "output": out}


def list_state() -> list[str]:
    """Return resources currently tracked in Terraform state."""
    if TF_STATE_BUCKET and not (WORKSPACE_DIR / ".terraform").exists():
        WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
        (WORKSPACE_DIR / "provider.tf").write_text(_provider_tf(), encoding="utf-8")
        (WORKSPACE_DIR / "backend.tf").write_text(_backend_tf(), encoding="utf-8")
        init_code, _ = _run_tf(
            ["init", "-reconfigure", "-no-color", "-input=false"],
            cwd=WORKSPACE_DIR,
            timeout=120,
        )
        if init_code != 0:
            return []
    elif not WORKSPACE_DIR.exists():
        return []

    code, out = _run_tf(["state", "list"], cwd=WORKSPACE_DIR, timeout=30)
    if code != 0 or not out:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]
