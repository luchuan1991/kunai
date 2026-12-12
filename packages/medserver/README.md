# medserver · kunai 本地后端

前后端分离里的「后端」。跑在 `127.0.0.1` 随机端口，前端只通过 HTTP 调它，
算法、凭证、任务产物全在这一侧。

```
前端（Tauri/Electron/浏览器）  ──HTTP──▶  medserver  ──▶  medcompute  ──▶  本地 / 云端 / 大模型
```

## 快速跑起来

```bash
cd packages
python -m medserver --dev            # 开发：开 /docs，跳过授权
python -m medserver --port 8877      # 指定端口
python medserver/test_api.py         # 17 条契约测试
```

跑起来后 `~/.kunai/server.json` 里有端口，桌面壳读它即可。

## 接口

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/health` | 无 | 存活检查，壳用它判断后端起没起 |
| POST | `/api/v1/auth/activate` | 授权码 | 换 access + refresh + session_key |
| POST | `/api/v1/auth/refresh` | refresh | 续 access（15 分钟一续） |
| GET | `/api/v1/methods` | Bearer | 方法卡清单，**不含实现路径** |
| GET | `/api/v1/methods/{id}` | Bearer | 单张方法卡 |
| POST | `/api/v1/jobs` | Bearer + 签名 | 提交任务 |
| GET | `/api/v1/jobs` / `{id}` | Bearer | 列表 / 轮询 |
| POST | `/api/v1/jobs/{id}/cancel` | Bearer + 签名 | 取消 |
| POST | `/api/v1/uploads` | Bearer + 签名 | 建分片上传会话 |
| GET | `/api/v1/uploads/{id}` | Bearer | 查已收哪些片（续传用） |
| PUT | `/api/v1/uploads/{id}/chunks/{n}` | Bearer + 签名 | 传一片（原始字节） |
| POST | `/api/v1/uploads/{id}/complete` | Bearer + 签名 | 合并校验，返回 `upload://` 引用 |
| GET | `/api/v1/artifacts/{id}?name=&t=` | 签名 URL | 下载产物（10 分钟有效） |
| GET | `/api/v1/system` | Bearer | 硬件与授权信息 |

## 安全模型

**三层，缺一层都会让另外两层白做。**

1. **Bearer + 短有效期**：access 15 分钟，refresh 可吊销。被偷了窗口有限。
2. **请求签名**：写操作要求 `HMAC-SHA256(secret, method+path+ts+nonce+sha256(body))`，
   ±5 分钟时间窗 + nonce 去重。**改一个字节就失效**，抓到 token 也调不动任务。
3. **产物签名**：下载链接不占用登录态，但带 HMAC 与 10 分钟寿命，路径穿越用
   `resolve().relative_to()` 挡，`startswith` 挡不住同前缀兄弟目录。

`session_key` 每次激活随机生成、只存内存，前端刷新页面即失效；长期主密钥只在
后端进程内，永不下发。

## 前端怎么接

`frontend/desktop/app.js` 是可运行参考：

```js
const digest = await sha256Hex(bodyBytes);
const canonical = [method, path, ts, nonce, digest].join('\n');
const sign = await hmacHex(sessionKey, canonical);
```

**两个必须一致的细节**，否则签名永远对不上：

- 前端先 `JSON.stringify` 再编码，后端读**原始字节**，不要各自重新序列化
- 路径用 `request.url.path`，不含 query

`frontend/desktop/sign_check.mjs` 就是干这个的：Node 算一遍、Python 算一遍、比对。
实测一致（`digest` / `canonical` / `sign` 三项全等）。

## 任务怎么跑

`POST /jobs` 只做三件事：查方法卡 → 校验必填参数 → 丢进线程池。执行时
`jobs.dispatch` 按 engine 分流：

| engine | 走哪 |
|---|---|
| `local` | `medcompute.TaskRunner` + `TaskProfile.cpu_task` |
| `cloud` | 同上，`gpu_task`，由路由器决定哪家云 |
| `llm` | `medcompute.llm`，默认先脱敏再发 |

真正执行算法的是子进程：`PYTHONPATH=<packages> python dispatch_run.py <impl>`。
子进程崩了不会带崩后端，栈写进 `~/.kunai/jobs/<id>/error.log`。

`impl` 命名规则：`kunai.medstat.survival.cox` → 模块 `medstat.survival`、函数 `cox`。
模块不存在时返回「该方法在当前版本尚未实现」，不是一句 ImportError。

## 大文件怎么进来

浏览器不能一次 `POST` 一个 2 GB 文件：内存先爆，家宽断了还要全部重来。所以走分片：

```
POST /uploads {name, size, chunk_size}   → upload_id + total_chunks
PUT  /uploads/{id}/chunks/0..n           → 逐片传原始字节
POST /uploads/{id}/complete              → 合并 + 校验 sha256 → ref
```

`ref` 形如 `upload://up_abc123`，提交任务时直接当参数值：

```json
{"method_id": "dl.resnet_train",
 "params": {"dataset": "upload://up_abc123", "epochs": 50}}
```

**后端只认自己签发过的 upload id，不认客户端给的路径**——否则任何本机进程都能借
任务去读 `C:\Windows\...` 或者别人的病历目录。解析后按大小自动分流：小于 150 KB
内联进命令，大于的走 `medcompute.storage`。

断点续传靠 `GET /uploads/{id}` 返回的 `received` 数组，前端只补缺的片。

## 已知缺口

- **任务队列在内存**：后端重启丢历史，要持久化得换 SQLite
- **单副本 nonce 表**：多副本部署要换 Redis，单机够用
- **Windows 上 `chmod 600` 无效**：密钥文件靠用户目录 ACL，不要把它当安全边界
- **上传会话 24 小时过期**：超时自动清理，避免半截文件占满磁盘；跨天的大文件要重传
