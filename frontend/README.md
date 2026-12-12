# frontend · 前端

## 两部分，别混

| 目录 | 是什么 | 怎么跑 |
|---|---|---|
| `webapp/static/` | **主界面**：原生 JS，无构建、无 node 依赖 | 后端直接托管，访问 `http://127.0.0.1:8000/` 即是 |
| `frontend/desktop/` | **桌面壳与接口示例**：验证「前后端分离」的最小前端，含签名实现 | 见下 |

主界面之所以不建构建链，是刻意的：医生机器上不该因为 `node_modules` 装不上而打不开页面。
改完 JS 直接刷新即可，`index.html` 里带 `?v=` 版本号控制缓存。

## 主界面结构

```
webapp/static/
├── index.html          页面骨架 + 侧边栏导航
└── assets/
    ├── app.js          hash 路由与启动
    ├── core.js         api() / toast() / DOM 小工具
    ├── pages.js        概览、数据集、统计、工具…
    ├── pages_chat.js   科研工作台（对话 + 数据推荐 + 工作流自定义）
    ├── pages_cleanup.js 存储清理
    ├── pages_tcm.js    中医药八域工作台
    ├── draw_*.js       科研作图引擎与素材
    ├── portal.css      公开门户与登录表单
    ├── site-shell.css  门户和工作台共用的品牌、焦点和响应式布局
    └── style.css       工作台与工具页基础样式
```

## 桌面壳（frontend/desktop）

`index.html` + `app.js` 是一个独立可跑的最小前端：激活 → 拉方法卡 → 签名提交任务 → 轮询产物。
它演示的是**前后端分离时的安全约定**（HMAC 签名、session_key 只存内存），可以直接被
Tauri / Electron 包成安装包。

```bash
# 先起后端
python backend/run.py --port 8000 &
# 再预览桌面壳（任意静态服务器）
python -m http.server 5173 --directory frontend/desktop
```

配套两个校验脚本：

```bash
node frontend/desktop/sign_check.mjs          # 前后端签名是否一致
node frontend/desktop/e2e.mjs 8000            # 端到端冒烟
```

## 改前端时的三个约定

1. **不加构建步骤**：保持原生 JS，新页面写成 `pages_xxx.js`，在 `index.html` 里按序引入
2. **接口错误读 `detail`**：FastAPI 把错误放在 `detail` 里，`core.js` 的 `api()` 只读 `error`，
   新页面需要人话报错时自己包一层（参考 `pages_cleanup.js` 的 `clApi`）
3. **不存密钥到 localStorage**：`session_key` 只放内存，刷新即失效是特性
