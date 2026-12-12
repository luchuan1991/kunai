# 编译错误速查

## 常见错误与修复

**字体未找到** `Font "XXX" not found`
→ 本机没有请求的 CJK 字体。用 `fc-list :lang=zh family` 查可用字体；ClawsGO 云主机有 `Noto Serif CJK SC`、`Noto Sans CJK SC` 与 Fandol 系列。

**宏包冲突**（`fontenc` 或 `inputenc`）
→ 注释掉 `\usepackage[T1]{fontenc}` 和 `\usepackage[utf8]{inputenc}`——XeLaTeX / LuaLaTeX 的 Unicode 编译栈原生支持 UTF-8，通常不需要这两个包。

**宏重复定义** `LaTeX Error: Command \xxx already defined`
→ 常见于为中文支持引入 `luatexja` 后，与论文源码里的 `\newcommand\xxx...` 冲突。优先把源码中的该行从 `\newcommand` 改为 `\renewcommand`（保留论文作者期望的宏定义）。

**编译“成功”但引用/交叉引用仍是问号**（PDF 里出现 `??` 或 `[?]`）
→ 这通常意味着编译过程里发生了 LaTeX 错误，但在 `nonstopmode` 下仍生成了 PDF，导致 `latexmk` 没能完成多次编译而解析引用/交叉引用。
→ 解决思路：开启 `-halt-on-error`（让错误直接失败并返回日志）并修复首个报错后重试。
→ 若论文自带 `.bbl`，优先把 `.bbl` 内容内联到 `\bibliography{...}` 位置。

**宏包缺失** `File 'xxx.sty' not found`
→ 本机 TeX 发行版没有该包（`kpsewhich xxx.sty` 可查）。若缺失，尝试注释掉该包或替换为等价的可用包。

**中文溢出 / Overfull \hbox**
→ 在 preamble 加 `\setlength{\emergencystretch}{3em}`，通常足够。若仍溢出，添加 `\sloppy`。

**参考文献问题（bibtex/biber）**
→ 确认 `.bib` 文件已存在于工作目录并被正确引用；若论文自带 `.bbl`，优先内联 `.bbl`，不依赖 BibTeX 也能解析引用。

**PDF 文本提取出现 `�`**
→ 使用 pypdf 提取 CJK PDF 时出现 `�` 不一定是 PDF 缺字；FakeSlant 等字体特性可能影响 ToUnicode 回查。优先用 PyMuPDF 提取文本，或将页面渲染成 PNG 后目视检查。

**编译变慢**
→ 首次运行 LuaLaTeX 要先建字体缓存，之后会快很多。图多、页数多的论文本身就要几分钟，命令超时设长一些。

## 读取错误日志

编译失败时，`compile.py` 把日志末尾打到 stderr，完整日志在主文件同目录的 `<主文件名>.log`。找到以 `!` 开头或形如 `./文件:行号:` 的行定位致命错误：

```
! LaTeX Error: ...
! Undefined control sequence ...
! Missing $ inserted ...
```

优先修复第一个错误——后续错误通常是连锁反应。
