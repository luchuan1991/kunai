# `serving`

本地服务（serving）：把方案编排暴露成 HTTP 接口 + 运行记录查询。| 需求 | 入口 ||------|------|

- 文件数：4，代码行数约 728

## 文件与职责

| 文件 | 行数 | 职责 |
|---|---|---|
| `__init__.py` | 18 | 本地服务（serving）：把方案编排暴露成 HTTP 接口 + 运行记录查询。| 需求 | 入口 ||------|------| |
| `api.py` | 356 | HTTP 接口层：方案管理、逐步执行、运行记录、能力清单。接口面按"一条流程的生命周期"设计，而不是照搬某个旧前端的路径： |
| `server.py` | 152 | 轻量 HTTP 服务（标准库实现，无 Flask/FastAPI 依赖）。为什么不用框架 |
| `store.py` | 202 | 服务端持久化：方案（solutions）与运行记录（runs）。为什么用 JSON 文件而不是数据库 |

## 主要接口

| 接口 | 类型 | 所在文件 | 用途 |
|---|---|---|---|
| `Api` | 类 | `api.py` | 纯逻辑层：不依赖任何 Web 框架，方便单元测试直接调用。 |
| `make_handler` | 函数 | `server.py` | 构造请求处理器（把 Api 与静态目录绑进闭包）。 |
| `make_server` | 函数 | `server.py` | 创建（未启动的）服务实例，方便测试里起在随机端口。 |
| `main` | 函数 | `server.py` | — |
| `safe_id` | 函数 | `store.py` | 把任意名字变成可用作文件名/URL 段的 id（保留中文，去掉路径分隔符）。 |
| `Store` | 类 | `store.py` | 方案与运行记录的读写。所有写操作加锁，避免并发执行时互相覆盖。 |

## 对外导出（`__init__.__all__`）

`Api`、`Store`、`make_server`、`main`

## 使用约定

- 所有分析函数返回统一的 `Result`，产物落在 `<out>/runs/<run_id>/`（tables / figures / summary.md / metrics.json）。
- 统计与机器学习模块默认不引入重依赖；需要 torch / R 的能力会显式提示。
- 图表语言用 `ks.set_language('zh'|'en')` 切换，字体由 `core/fonts.py` 统一。
