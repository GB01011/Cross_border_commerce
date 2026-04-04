import json
import sys
import time
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402


def _assert_ok(resp, step: str) -> None:
    if resp.status_code >= 400:
        raise RuntimeError(f"{step} failed: {resp.status_code} {resp.text}")


def _poll_lora_task(client: TestClient, headers: dict[str, str], task_id: int, timeout_seconds: int = 20) -> dict:
    deadline = time.time() + timeout_seconds
    latest = {}
    while time.time() < deadline:
        resp = client.get(f"/api/v1/model-tuning/train-tasks/{task_id}", headers=headers)
        _assert_ok(resp, "get lora task")
        latest = resp.json()
        if latest.get("status") in {"success", "failed"}:
            return latest
        time.sleep(0.5)
    return latest


def main() -> None:
    client = TestClient(app)

    live = client.get("/api/v1/health/live")
    ready = client.get("/api/v1/health/ready")
    _assert_ok(live, "health live")
    _assert_ok(ready, "health ready")

    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    _assert_ok(login, "login")
    token = login.json().get("access_token")
    headers = {"Authorization": f"Bearer {token}"}

    overview = client.get("/api/v1/model-tuning/overview", headers=headers)
    _assert_ok(overview, "model tuning overview")
    selected_model = overview.json().get("selected_model") or "deepseek-r1:8b"

    suffix = datetime.now().strftime("%Y%m%d%H%M%S")
    profile_name = f"batch10-profile-{suffix}"
    create_train = client.post(
        "/api/v1/model-tuning/train-tasks",
        headers=headers,
        json={
            "profile_name": profile_name,
            "base_model": selected_model,
            "dataset_name": "batch10-dataset",
            "epochs": 2,
            "batch_size": 2,
            "learning_rate": 0.0002,
        },
    )
    _assert_ok(create_train, "create lora train task")
    train_task = create_train.json()
    train_task_id = train_task.get("id")

    final_task = _poll_lora_task(client, headers, train_task_id, timeout_seconds=20)

    reports = client.get("/api/v1/reports", headers=headers)
    _assert_ok(reports, "list reports")

    quality = client.get("/api/v1/quality/overview", headers=headers)
    _assert_ok(quality, "quality overview")

    openapi = client.get("/api/v1/openapi.json")
    _assert_ok(openapi, "openapi")
    paths = set((openapi.json() or {}).get("paths", {}).keys())
    required_paths = {
        "/api/v1/model-tuning/overview",
        "/api/v1/model-tuning/train-tasks",
        "/api/v1/reports",
        "/api/v1/quality/overview",
    }
    missing = sorted(list(required_paths - paths))
    if missing:
        raise RuntimeError(f"batch10 required paths missing: {missing}")

    result = {
        "success": True,
        "model_selected": selected_model,
        "lora_task_id": train_task_id,
        "lora_final_status": final_task.get("status"),
        "lora_queue_mode": final_task.get("queue_mode"),
        "lora_progress": final_task.get("progress"),
        "reports_count": len(reports.json() or []),
        "quality_sample_size": (quality.json() or {}).get("sample_size"),
        "openapi_required_paths_ok": True,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
