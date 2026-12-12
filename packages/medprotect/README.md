# medprotect · 代码保护与构建工具

配合既有 `licensing/`（PyArmor + Ed25519 授权）使用。这里补的是**构建期分层**
与**运行时完整性校验**。

## 先说清楚能防到什么程度

| 想防的 | 能不能防住 | 靠什么 |
|---|---|---|
| 客户把安装包拷给同行用 | **能** | 授权绑定机器码 + 到期停用（`licensing/`） |
| `strings` 一眼看到服务端地址、密钥 | **能** | 字符串封存（`strings.py`） |
| 用 PyInstaller 工具拆包拿源码 | **能** | Nuitka 编译，产物没有 `.pyc` |
| 有人改本地文件解锁功能 | **能挡一阵** | 完整性清单 + HMAC 验签 |
| 高手逆向你的核心算法 | **挡不住** | 唯一解法是算法不上本地（T3） |
| 绕过授权直接调云端 | **挡不住本地，但云端会拒** | 每个高价值调用都要服务端令牌 |

**结论**：本地保护是「抬门槛」，不是「上锁」。真正让你不亏钱的是服务端令牌 ——
本地补丁打得再彻底，没有有效令牌照样调不出算法。所以 T3 那一层（权重、阈值、
方法参数空间）千万别打进安装包。

## 分层策略

```bash
python -m medprotect.build plan
```

| 等级 | 内容 | 手段 |
|---|---|---|
| T0 | 前端 HTML/JS/CSS | 压缩混淆，**不含密钥** |
| T1 | 通用工具（medtools/medreport/medstat） | Nuitka 编译成 `.pyd` |
| T2 | 算法核心（medml/meddl/medradiomics） | Nuitka + 符号剥离 |
| T3 | 权重、阈值、参数空间 | **不上本地**，云端令牌调用 |

## 两条路线，别叠加

**路线 A（推荐）：Nuitka 直接编译。** 源码 → C → 机器码，产物里没有 `.pyc`，
`pyinstxtractor` 这类工具直接失效。

```bash
python -m medprotect.build nuitka packages/medstat --module --out build/protected
# 产出 build/protected/medstat*.pyd
```

**路线 B：PyArmor 加密保留 .py。** 体积小、能走 manifest 增量更新，适合算法包热更。
`--enable-bcc` 把核心转 C，需 Pro/企业版。

```bash
python -m medprotect.build pyarmor packages/medstat --out build/obf
```

先 PyArmor 再 Nuitka 的叠加在官方文档里没有可靠路径，收益也远小于把 T3 搬上云。
**别在叠加方案上耗时间。**

## 打包铁律

1. **绝不用 `--onefile`**：启动时把全部内容解压到 `%TEMP%`，等于把明文摊在磁盘上，
   还慢好几秒。用 `--standalone`。
2. **PyArmor 先加密，PyInstaller 后打包**（走路线 B 时）；顺序反了等于没加密。
3. **`--nofollow-import-to` 排除 tkinter/test/pip**：省几十 MB，也让攻击面小一点。
4. **产物必须体检**：

```bash
python -m medprotect.build audit build/protected
# 发现残留 .py / .pyc / 明文密钥就非零退出，接进 CI
```

## 运行时校验

```python
from medprotect.guard import IntegrityGuard, TamperDetected

try:
    IntegrityGuard(root=安装目录, key=密钥, strict=False,
                   critical=("kunai_core.pyd",)).check()
except TamperDetected as e:
    show_dialog(str(e)); sys.exit(1)
```

`strict=False` 是刻意设计：医院机器上安全软件常改 dll 时间戳，一刀切退出会造成
大量误报投诉。默认只对 `critical` 里的文件强制失败。

生成清单：

```bash
python -m medprotect.build integrity build/protected --key <发布密钥>
# 产出 integrity.json（清单 + HMAC），随包分发
```

反调试（`guard.debugger_present()`）只**上报不退出**：医院里真有做安全审计的机器。
把它接进风控日志比接进退出逻辑更有价值。

## 自测

```bash
cd packages && python medprotect/test_protect.py    # 18 条
```

覆盖：封存往返 / 错密钥 / 篡改 / 清单被改 / 非严格模式 / 体检发现残留源码与明文密钥 /
Nuitka 命令不含 onefile。

## 边界

- 封存（`strings.py`）是**混淆级**，不是密码学保密 —— 密钥就在同一个二进制里
- 清单用 HMAC 而非 Ed25519，因为不想给客户机装 `cryptography`；高价值场景换签名
- 完整性校验挡不住内存补丁（把 `check()` 的返回值改了就行）—— 所以别把校验结果
  当唯一开关，云端令牌才是最终裁判
