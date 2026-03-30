# Windows11 + AMD780M 环境准备说明

## 结论

- 你的机器适合先做开发与联调。
- 大模型阶段建议默认小模型和量化模型，避免长时间占满 CPU。
- 建议后续准备一台独显 Linux 服务器作为生产推理节点。

## 第1步：安装 Docker Desktop（管理员权限）

1. 安装 Docker Desktop for Windows。
2. 启用 WSL2 后端。
3. 重启电脑后执行：
   - docker --version
   - docker compose version

## 第2步：安装 WSL2（管理员 PowerShell）

执行：

`wsl --install`

如果系统提示需要重启，重启后继续安装 Ubuntu 发行版。

## 第3步：Ollama 使用建议

1. 先用 deepseek 8b 进行开发调试。
2. 采用统一模型配置文件，不把模型名硬编码到业务逻辑。
3. 通过任务队列异步化模型调用，避免前端卡住。

## 第4步：CPU 兜底策略

- 单次生成长度限制
- 前端显示任务进度而非阻塞等待
- 对高频请求启用缓存
