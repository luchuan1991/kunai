# backend · 后端

平台后端是 FastAPI 应用，真实位置在 `webapp/`：

```
backend/run.py  ──转发──▶  webapp/run.py  ──▶  webapp/app/main.py
                                              ├─ api/      HTTP 路由
                                              ├─ *_service.py  业务逻辑
                                              └─ config.py  路径与常量
```

## 为什么后端在 webapp 里

`webapp/` 是一个**可 pip 安装的完整包**（自带 `pyproject.toml`）。
把它拆成 `backend/` + `frontend/` 两个物理目录，会打断 `app.main` 的导入链、
所有 `from ..xxx import` 的相对导入、以及 `tests/` 的导入路径——代价远大于收益。

所以采用**入口隔离**：仓库根能一键起服务，但代码位置不动。

## 启动

```bash
python backend/run.py                  # 8000
python backend/run.py --port 8010
python backend/run.py --host 0.0.0.0   # 容器/局域网
```

Windows 用户直接双击根目录的 `更新并启动系统.bat`，效果相同（还会自动找空闲端口并开浏览器）。

## 依赖

```bash
pip install -e "webapp[stat,ml,imaging]"     # 标准
pip install -e "webapp[stat,ml,imaging,dl]"  # 加深度学习
```

详见根 `README.md` 第五节。

## 主要接口

| 前缀 | 用途 |
|---|---|
| `/api/caps/*` | 能力目录（前端导航的数据源） |
| `/api/cleanup/*` | 存储治理（预览/执行/恢复） |
| `/api/tcm/*` | 中医药八域能力矩阵 |
| `/api/advisor/*` | 数据画像 → 方案推荐 |
| `/api/workbench/*` | 任务提交与产物 |
| `/api/chat/*` | 对话（接国产大模型 API 或本地 Ollama） |
| `/docs` | OpenAPI（开发模式） |
