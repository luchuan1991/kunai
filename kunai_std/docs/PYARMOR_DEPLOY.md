# 发布加密（Pyarmor 8.5.8）

**当前状态：不加密，全部源码明码。** 加密能力已预留，等上线时再指定目录。

## 为什么现在不加密

开发期要改代码、跑测试、看 traceback。Pyarmor 加密后行号与变量名会变，
`inspect.getsource` 失效，R 桥接生成的临时脚本也无法加密。加密是**发版动作**，
不是开发姿态。

## 上线时怎么做

1. 装指定版本（不同大版本的加密产物互不兼容，必须锁 8.5.8）：

```bash
pip install pyarmor==8.5.8
python tools/protect.py --check
```

2. 在 `tools/protect.json` 里填要保护的目录，并把 `enabled` 改成 `true`：

```json
{
  "enabled": true,
  "targets": ["kunai_std/stats", "kunai_std/ml", "kunai_std/llm", "kunai_std/dynamic"]
}
```

3. 先看计划，再执行：

```bash
python tools/protect.py --plan     # 打印将执行的命令
python tools/protect.py --build    # 真正加密
```

## 哪些目录该加密，哪些必须留明文

| 目录 | 建议 | 原因 |
|---|---|---|
| `stats/` `ml/` `dynamic/` `dl/` `omics/` `radiomics/` | 加密 | 核心算法，商业价值所在 |
| `cli.py` `__main__.py` | **明文** | 入口，加密后无法解析参数、无法启动 |
| `core/config.py` | **明文** | 路径推导与运行上下文，报错时要能改 |
| `rbridge/` | **明文** | 要生成并调用外部 R 脚本，加密无意义 |
| `datasets/` | 可选 | 只是读取与列名映射，保护价值低 |
| `tests/` `examples/` `docs/` | **不加密** | 不随发布包分发 |

`protect.json` 的 `exclude` 字段会在规划时提示这些例外。

## 限制到授权设备

Pyarmor 支持把产物绑定到硬件指纹。流程是"在目标设备取码 → 在构建机加密"：

```bash
# 1) 在要授权的那台机器上取机器码
pyarmor-8.5.8 hdinfo

# 2) 把整段输出填进 tools/protect.json
#    "bind_device": "<贴这里>"
python tools/protect.py --build
```

也可以用 outer key（`pyarmor gen key`）做"一份产物 + 多台授权"的模式：
产物只认 key 文件，换机器时重新签发 key，不必重新加密。设备多、授权常变时用这种。

机器码属于设备凭证，不要提交到公共仓库。

## 发版前检查清单

- [ ] `python tools/protect.py --check` 通过，版本为 8.5.8
- [ ] 在目标设备上 `pytest` 全绿（加密后先跑一遍，确认导入与子进程都正常）
- [ ] `kunai-std doctor` 正常（字体、R 状态、输出目录）
- [ ] `examples/stats22_demo.py` 能跑完（覆盖 50+ 功能入口）
- [ ] 授权设备能跑、非授权设备导入即报错（验证绑定真的生效）
- [ ] 明文包与加密包分开存放，避免误发
