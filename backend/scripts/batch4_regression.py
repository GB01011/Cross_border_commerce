import json
import time
from datetime import datetime

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app


def assert_ok(resp, step):
    if resp.status_code >= 400:
        raise RuntimeError(f"{step} failed: {resp.status_code} {resp.text}")


def pick_model(models_resp: dict) -> str:
    models = models_resp.get("models", []) or []
    preferred = ["deepseek-r1:8b", "deepseek8b", "deepseek-r1:1.5b"]
    for name in preferred:
        if name in models:
            return name
    return models_resp.get("selected_model") or (models[0] if models else "deepseek-r1:8b")


def main() -> None:
    client = TestClient(app)

    # 1) 登录
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert_ok(login_resp, "login")
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2) 创建测试商品
    suffix = datetime.now().strftime("%Y%m%d%H%M%S")
    sku = f"B4-RG-{suffix}"
    create_resp = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku_code": sku,
            "title_zh": "批次4联测商品",
            "title_en": "Batch4 Regression Product",
            "price": 29.9,
            "currency": "USD",
            "stock": 20,
            "status": "draft",
            "description": "这是用于第4批全链路回归的测试商品。",
        },
    )
    assert_ok(create_resp, "create product")
    product_id = create_resp.json()["id"]

    # 3) AI模型选择
    models_resp = client.get("/api/v1/ai/models", headers=headers)
    assert_ok(models_resp, "list models")
    model_name = pick_model(models_resp.json())
    select_resp = client.put(
        "/api/v1/ai/models/select",
        headers=headers,
        json={"model_name": model_name},
    )
    assert_ok(select_resp, "select model")

    payload = {
        "product_id": product_id,
        "model_name": model_name,
        "language": "zh-en",
        "length_mode": "short",
        "target_fields": [
            "title_zh_opt",
            "title_en",
            "bullet_points",
            "description",
            "seo_keywords",
        ],
    }

    # 4) AI同步生成
    sync_resp = client.post("/api/v1/ai/generate-sync", headers=headers, json=payload)
    assert_ok(sync_resp, "ai sync")
    sync_data = sync_resp.json()

    # 5) AI异步生成 + WebSocket 阶段日志
    async_resp = client.post("/api/v1/ai/generate-async", headers=headers, json=payload)
    assert_ok(async_resp, "ai async create")
    task_id = async_resp.json()["id"]

    ws_last = None
    ws_updates = 0
    try:
        with client.websocket_connect(f"/api/v1/ai/ws/tasks/{task_id}?token={token}") as ws:
            deadline = time.time() + 180
            while time.time() < deadline:
                message = ws.receive_json()
                ws_last = message
                ws_updates += 1
                if message.get("type") == "update" and message.get("status") in {"success", "failed"}:
                    break
    except WebSocketDisconnect:
        # 在测试客户端中，任务结束时服务端可能先关闭连接，后续以任务日志做校验。
        pass

    task_resp = client.get(f"/api/v1/ai/tasks/{task_id}", headers=headers)
    assert_ok(task_resp, "ai task fetch")
    task_data = task_resp.json()
    if task_data.get("status") != "success":
        raise RuntimeError(f"ai async not success: {task_data.get('status')} / {task_data.get('error_message')}")
    if not (task_data.get("stage_logs") or []):
        raise RuntimeError("ai async stage logs expected but empty")

    # 6) 一键回填
    apply_resp = client.post(f"/api/v1/ai/tasks/{task_id}/apply", headers=headers)
    assert_ok(apply_resp, "ai apply")
    apply_data = apply_resp.json()

    # 7) 导入模板保存 + 失败导出
    csv_text = (
        "SKU,标题,价格,币种,库存,状态\n"
        "IMP-OK-001,导入成功商品,19.8,USD,8,active\n"
        "IMP-FAIL-001,导入失败商品,abc,USD,3,active\n"
    )

    preview_resp = client.post(
        "/api/v1/products/import/preview",
        headers=headers,
        files={"file": ("batch4.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert_ok(preview_resp, "import preview")
    preview_data = preview_resp.json()

    mapping = preview_data.get("suggested_mapping", {})
    if not mapping:
        mapping = {
            "sku_code": "SKU",
            "title_zh": "标题",
            "price": "价格",
            "currency": "币种",
            "stock": "库存",
            "status": "状态",
        }

    template_name = f"batch4-template-{suffix}"
    save_tpl_resp = client.post(
        "/api/v1/products/import/templates",
        headers=headers,
        json={"name": template_name, "mapping": mapping},
    )
    assert_ok(save_tpl_resp, "save import template")

    list_tpl_resp = client.get("/api/v1/products/import/templates", headers=headers)
    assert_ok(list_tpl_resp, "list import templates")
    templates = list_tpl_resp.json()
    if not any(item.get("name") == template_name for item in templates):
        raise RuntimeError("saved template not found in list")

    commit_resp = client.post(
        "/api/v1/products/import/commit",
        headers=headers,
        data={"mapping_json": json.dumps(mapping, ensure_ascii=False)},
        files={"file": ("batch4.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert_ok(commit_resp, "import commit")
    commit_data = commit_resp.json()

    if commit_data.get("created_count", 0) < 1:
        raise RuntimeError(f"import created_count unexpected: {commit_data}")
    if not commit_data.get("failed_rows"):
        raise RuntimeError(f"import failed rows expected: {commit_data}")
    if not commit_data.get("failed_file_url"):
        raise RuntimeError(f"import failed_file_url expected: {commit_data}")

    result = {
        "product_id": product_id,
        "model_name": model_name,
        "ai_sync_keys": sorted([k for k, v in sync_data.items() if v is not None]),
        "ai_async_task_id": task_id,
        "ai_async_status": task_data.get("status"),
        "ai_async_log_count": len(task_data.get("stage_logs") or []),
        "ws_updates": ws_updates,
        "ws_last_status": (ws_last or {}).get("status"),
        "apply_updated_fields": apply_data.get("updated_fields", []),
        "import_template_saved": template_name,
        "import_created_count": commit_data.get("created_count"),
        "import_failed_count": len(commit_data.get("failed_rows") or []),
        "failed_file_url": commit_data.get("failed_file_url"),
    }

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
