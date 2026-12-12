# Models

模型目录分为代码与资产两部分：

- `catalog.py`：前后端共用的模型注册表、权限和默认配置。
- `training_presets.py`：按生存/分类任务锁定的训练模板。
- `deep_learning/torch_backbones.py`：2D/3D Torch Backbone、设备和权重加载。
- `deep_learning/medical3d_foundation.py`：MedicalNet 医学预训练实现。
- `pathology/`：WSI 切块、Macenko 和病理基础模型实现。
- `nlp/`：报告规则 NLP 与 Transformer 表征实现。
- `medicalnet/`、`huggingface/`、`torch/`：本机下载的模型资产与缓存。

Pipeline 负责数据流和结果落盘，模型目录只负责模型定义、加载与推理训练能力。
