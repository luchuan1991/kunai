"""medradiomics — 影像组学全流程包（从黄老师影像组学系统 hs 收纳）。

把 hs（`C:/baidunetdiskdownload/hs`）的算法资产收纳为 kunai 第 12 个标准包：

- `pipeline`：完整数据流（step0 预处理 → step1 PyRadiomics 特征 → step2 特征表 →
  step3 筛选 → step4 建模 → step5 高级验证 → step6 报告 + 生境/病理/报告/数字孪生 + core）
- `models`：模型目录（catalog 注册表 + training_presets 训练模板 + DL/病理/NLP）
- `application`：装配层（bootstrap / registry / services / runtime_compat）
- `visualization`：期刊风格可视化（presets/theme/renderer/svg_figures）

用法：

    from medradiomics.visualization import presets          # 纯 Python，零重依赖
    from medradiomics.pipeline.run_pipeline import build_parser  # 需 pandas/scipy/sklearn
    from medradiomics.models import catalog                 # 模型目录

注意：pipeline 依赖 PyRadiomics / SimpleITK / pandas 等，独立环境见 radiomics/README-融合说明.md。
"""

__version__ = "0.1.0-hs"

# 惰性导入：不在包级别 eager import 子模块（pipeline/models 依赖 pandas/SimpleITK/
# PyRadiomics 等重依赖）。按需 `from medradiomics.visualization import presets` 等。
__all__ = ["pipeline", "models", "application", "visualization"]
