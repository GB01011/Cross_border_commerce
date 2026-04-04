# 部署手册（本地与 Docker）

## 1. 本地部署（Windows）

### 1.1 前置条件

1. Python 3.11+
2. Node.js 18+
3. 可选：Docker Desktop（运行 MongoDB/Redis/MinIO）

### 1.2 启动顺序

在项目根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev-preflight.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\start-backend.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\start-frontend.ps1
```

### 1.3 健康检查

1. 后端：`http://127.0.0.1:8000/api/v1/health/live`
2. 前端：`http://127.0.0.1:5173`（或脚本自动分配端口）
3. OpenAPI：`http://127.0.0.1:8000/api/v1/docs`

## 2. Docker 部署（中间件）

在 `infra` 目录执行：

```powershell
docker compose --env-file .env.example up -d
```

启用 Milvus（可选）：

```powershell
docker compose --profile milvus --env-file .env.example up -d
```

## 3. 环境变量建议

关键变量位于 `backend/.env.example`：

1. 数据库：`DATABASE_URL`、`MONGODB_URL`
2. 队列：`CELERY_ENABLED`、`CELERY_BROKER_URL`
3. 存储：`STORAGE_BACKEND`、`MINIO_*`
4. 性能：`API_RATE_LIMIT_PER_MINUTE`、`REPORT_LIST_CACHE_TTL_SECONDS`

## 4. 生产建议

1. 后端建议以进程管理器托管（Windows 服务、nssm、或容器编排）。
2. 前端建议 `npm run build` 后由 Nginx 静态托管。
3. 密钥与密码禁止使用默认值（JWT、admin 密码、数据库账号）。
4. 启用 HTTPS 与反向代理层限流。

## 5. 发布与回滚

### 5.1 发布流程

1. 拉取代码并安装依赖。
2. 执行 `batch10_regression.py`。
3. 执行 `validate_openapi_contract.py`。
4. 启动新版本并做健康检查。

### 5.2 回滚流程

1. 停止当前后端进程。
2. 切回上一个稳定版本。
3. 启动并验证 `health/live` 与关键业务接口。

## 6. 常见问题

1. 端口占用：先跑 `dev-preflight.ps1`。
2. 后端起不来：检查 `backend/.venv` 与 `.env`。
3. 图搜图效果异常：确认 `open_clip/torch` 可用，或查看 diagnostics 是否走 lightweight。
