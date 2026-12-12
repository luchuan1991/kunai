# kunai 授权与分发（licensing）

年费订阅制的授权层实现。三层防护中的第二层（第一层是 PyArmor 代码加密，
第三层是商业上的续费绑定）。

```
licensing/
├── server.py     授权服务：签发 / 续期 / 解绑 / 吊销 / 下发清单
├── client.py     客户端 SDK：机器码、验签、每日心跳、离线宽限、防时钟回拨
├── pack.py       发布打包：PyArmor 加密 → 逐文件哈希 → Ed25519 签名
└── README.md
```

## 一、先接受一个事实

**Python 代码交到客户机器上，就不存在绝对防护。** PyArmor 能被内存 dump，
PyInstaller 打的包能被 pyinstxtractor 拆开。所以要防的不是"技术高手抄代码"，
而是"客户把安装包拷给同行用"。后者才是真正让你亏钱的场景，而它靠**授权绑定
+ 到期停用**就能挡住。

## 二、首次部署

```bash
pip install fastapi uvicorn cryptography pyarmor

# 1) 生成签名密钥对（只做一次，私钥离线备份）
python licensing/server.py --genkey
#    产出 signing_ed25519.pem（私钥，绝不外传）
#         signing_ed25519.pub → 复制为 licensing/public_key.pem，随客户端分发

# 2) 初始化数据库并签发一个授权码
export KUNAI_ADMIN_TOKEN=<你设的管理口令>
python licensing/server.py --init-db --issue "广东省中医院肾内科" --days 365

# 3) 起服务（生产必须 HTTPS）
uvicorn licensing.server:app --host 0.0.0.0 --port 8443 \
    --ssl-keyfile key.pem --ssl-certfile cert.pem
```

## 三、客户端集成

算法入口加一行：

```python
from licensing.client import require_license, LicenseError

try:
    info = require_license(feature="meddl")
except LicenseError as e:
    show_dialog(str(e))      # message 是给医生看的，别抛 traceback
    sys.exit(1)

print(f"授权至 {info['exp']}，客户 {info['sub']}")
```

配置走环境变量或配置文件：`KUNAI_LICENSE_SERVER`、`KUNAI_LICENSE_KEY`。
Windows 单机建议写进 `%LOCALAPPDATA%\kunai\config.json`，由安装程序的激活页写入。

## 四、两层分发（这条决定你能否持续更新）

不要把 torch 打进 algo 更新包。医生的机器上：

| 层 | 内容 | 体积 | 更新频率 | 分发方式 |
|---|---|---|---|---|
| **运行时层** | Python + torch + CUDA + 依赖 | 2–3 GB | 一年一两次 | 完整安装包 / 预置 wheel |
| **算法层** | `packages/med*` 加密产物 | 几 MB | 随时 | 走 manifest 增量通道 |

`pack.py` 的 manifest 记录每个文件的 `sha256` 与 `size`，客户端只下载哈希变化的
文件。实测你现在的 `packages` 压缩后 55 MB，其中算法代码本身约几 MB，其余是
示例数据与资源——**把示例数据从更新包里剔掉**，单次更新可以压到 1–2 MB。

## 五、发布流程

```bash
# 加密核心包（默认 medstat / medml / meddl）
python licensing/pack.py build --version 1.1.0

# 只改了代码想重发
python licensing/pack.py manifest --dir licensing/release/1.1.0 --version 1.1.0
```

产物在 `licensing/release/<version>/`：`obf/`（加密代码）、`manifest.json`、`manifest.sig`。
把 `manifest.json` 放到服务端同目录，客户端即可通过 `GET /manifest` 拉到。

## 六、Windows 打包的三个坑

1. **PyArmor 先加密，PyInstaller 后打包**，顺序反了等于没加密。
2. PyInstaller 默认扫不到 `pyarmor_runtime` 的 `.pyd`，须显式 `--add-binary`，
   否则客户机上启动即报 `RuntimeError: cannot find pyarmor runtime`。
3. 用 `--onedir` 而不是 `--onefile`。onefile 每次启动解压到临时目录，既慢又
   等于把明文摊在 `%TEMP%` 上，前面加密白做。

## 七、完全离线的医院怎么办

`client.py` 目前只支持在线续期。医院内网封闭时，需要补一条离线激活通道：

1. 客户端启动失败 → 界面显示本机机器码（`machine_id()`）
2. 医生把机器码发给你
3. 你用 `/license` 后台逻辑生成 token，导出 `kunai_<机器码>.lic`
4. 医生导入文件，客户端验签后写缓存

这条路要额外做，但**医院内网封闭是常态，不做会丢单**。

## 八、商业配置建议

- **席位计费**：`seats` 字段已有，一个科室 3 台机器就卖 3 席，别按人头卖
- **续费提醒**：到期前 30 天客户端弹窗，不要等停了才通知
- **解绑流程**：换机必须走 `/admin/unbind`，每次解绑记录在 `events` 表，异常频繁即预警
- **水印**：`pack.py` 可按 `customer_id` 打不同包，泄露即可溯源

## 九、合规

- **软著登记**：中国版权保护中心，正常 30 个工作日、可加急。这是维权的前提，
  没有软著，合同里的违约条款执行力很弱。
- **SaMD 边界**：定位为科研分析工具、不输出诊断结论，通常不按医疗器械软件监管；
  一旦宣传"辅助诊断"，就要走 NMPA 注册。**销售材料里不要出现"诊断建议"字样。**
- **数据不出院**：算法在客户本地跑，不要设计任何上传临床数据的功能，否则伦理
  审查过不去。

## 十、已知限制

- `cryptography` 是硬依赖，客户机器需能装包；封闭环境要预先打 wheel
- 服务端单点，挂了客户端 7 天后全部停摆；正式商用建议加一个只读备用节点
- token 有效期 7 天，意味着客户端每天至少有一次外网可达，否则进入宽限期倒计时
