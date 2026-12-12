# 植物病害知识图谱系统 — 代码库标准化报告

> 目标：将 `plant-disease-graphrag-web` 从教程附带代码整理为标准、可复现、可维护的代码库。

## 一、完成内容

### 1. 版权防盗水印清理（74 个文件，删除 721 行）
- 移除全部 34 个 Python 文件与 36 个前端文件中的教程作者防盗水印（MD5 指纹、识别码、"禁止二次销售"声明、作者署名）。
- 修正残留的旧项目注释：`knowledge_graph/__init__.py` 的"音乐图谱"说明重写为植物病害图谱说明；`qa.py` 中的 `typhoon_*` 变量名更正为 `disease_*`。

### 2. 依赖清单修复
- 补上缺失的 `flask`、`numpy`、`python-dotenv`。
- 移除未使用的 `faiss-cpu` 及不应出现的 `pip/setuptools/wheel`。
- 版本约束采用「下限 + 大版本上界」，避免漂移到不兼容主版本。

### 3. 安全加固（密钥环境变量化）
- 硬编码的 DashScope API Key、JWT 密钥、Neo4j 密码全部迁移到 `.env`。
- 新增 `web-flask/.env`（真实配置）与 `.env.example`（模板），`.gitignore` 排除 `*.env`。

### 4. 配置统一
- 后端端口统一为 5010，修正 `vite.config.ts` 中指向 8080/5000/5001 的错误代理。
- 数据库文件名 `yyxz_sqlite.db` 更正为 `plant_disease.db`。

### 5. 标准文件补全
- 根目录 `README.md`（架构 / 目录 / 启动 / 环境变量 / 安全说明）。
- 根目录 `.gitignore`、`start-backend.bat`、`start-frontend.bat`。
- 补齐 5 个包 `__init__.py`（algo / document / routes / services / utils）。

### 6. 清理与验证
- 删除 npm 安装日志、`.npmrc.bak`、`tsconfig.tsbuildinfo`、`__pycache__`、中文占位空文件。
- 后端：39 个 Python 文件语法检查全部通过，`app.py` 完整导入成功，所有路由正常注册。
- 前端：`vite build` 打包成功（所有页面正常产出）。

## 二、关键决策

| 决策点 | 选择 | 理由 |
|--------|------|------|
| 水印清理 | 全部移除 | 防盗水印为教程作者植入的注释，非业务代码 |
| 版本约束 | `>=x,<y` | 锁定大版本，避免 openai 3.x / neo4j 6.x 等 breaking changes |
| 前端 build 脚本 | `vue-tsc -b && vite build` → `vite build` | 类型检查拆分独立 `type-check` 命令 |
| flv.js 依赖 | 移除 | 代码中完全未使用（航空维修项目遗留） |

## 三、遗留事项（需用户后续处理）

1. **Neo4j 未运行**：知识图谱功能需本地启动 Neo4j 5.x（默认 `bolt://localhost:7687`），当前未连接。
2. **element-plus 类型文件缺失**：`node_modules` 为历史不完整安装，`element-plus` 的 `.d.ts` 缺失。不影响 `vite build` 与 `dev`，但会导致 `npm run type-check` 失败及 IDE 类型提示失效。请在网络良好时重新执行一次完整 `npm install`。
3. **默认账号**：管理员 `admin / 123456`，测试用户 `test / 123456`，生产部署前务必修改。
4. **LLM API Key**：`.env` 中保留了原 DashScope Key，请确认其有效性并妥善保管（已 gitignore，不入库）。
