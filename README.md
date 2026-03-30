# 跨境电商系统（第1-2批：工程底座 + 商品基础闭环）

当前版本已完成工程底座与商品基础业务闭环，可用于后续批次能力扩展。

## 目录结构

```
frontend/   Vue 3 + Element Plus 前端骨架
backend/    FastAPI 后端骨架 + JWT 示例鉴权 + OpenAPI 导出
infra/      Docker Compose 中间件编排
docs/       环境准备、验收清单、模型建议
```

## 已实现功能

### 后端能力（FastAPI）

- 健康检查接口：`GET /api/v1/health/live`、`GET /api/v1/health/ready`
- 登录鉴权：`POST /api/v1/auth/login`（JWT 签发与校验）
- 商品管理：`GET/POST/PUT/DELETE /api/v1/products`（分页、搜索、状态筛选、软删除）
- 图片上传：`POST /api/v1/products/upload-image`（jpg/jpeg/png/webp，大小限制）
- 批量导入：`POST /api/v1/products/import`（csv/xlsx/xls/json/txt）
- 数据层：SQLAlchemy + Pydantic 模型，默认 SQLite，可切换 PostgreSQL
- OpenAPI 文档：`/api/v1/docs`、`/api/v1/redoc`，支持契约导出

### 前端能力（Vue 3 + Element Plus）

- 登录页与路由守卫（未登录自动跳转）
- 管理后台布局（侧边导航 + 顶栏退出）
- 商品页闭环：新增、编辑、删除、分页、搜索、状态筛选
- 商品主图上传与预览
- 批量导入商品（对接后端导入接口）
- 竞品分析、智能体、设置等页面骨架

### 基础设施与工程化

- 前后端分离目录与模块化组织
- Docker Compose 中间件编排：PostgreSQL / Redis / MongoDB / MinIO
- Milvus 按 profile 可选启用
- 后端 Dockerfile
- 验收与实施文档（批次01、批次02）

## 快速启动（不含 Docker）

### 后端

1. 进入 backend 目录
2. 创建虚拟环境并安装依赖
3. 复制 .env.example 为 .env
4. 启动服务：`uvicorn app.main:app --reload --port 8000`

### 前端

1. 进入 frontend 目录
2. 安装依赖：`npm install`
3. 启动开发服务：`npm run dev`

## 启动中间件（需先安装 Docker Desktop）

在 infra 目录执行：

`docker compose --env-file .env.example up -d`

启用 Milvus（可选）：

`docker compose --profile milvus --env-file .env.example up -d`

## 验收文档

- docs/批次01-架构验收清单.md
- docs/环境准备-Windows11-AMD780M.md
- docs/模型选型建议-跨境电商.md
