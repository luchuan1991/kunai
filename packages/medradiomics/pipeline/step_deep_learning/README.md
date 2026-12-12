# Deep Learning Backbone

这一层保存临床 + Radiomics + Deep Learning 路线的深度模型配置。

页面会生成：

```text
deep_learning_model_config.json
deep_learning_model_request.json
```

深度特征提取模块读取 `deep_learning_model_config.json`，决定使用 ResNet18、ResNet50、DenseNet121、EfficientNet、ViT、Swin Transformer、3D ResNet 等结构。

默认 `engine=torch` 会执行真实模型前向推理并生成 `deep_features.csv`。2D 模型支持本地训练权重或 ImageNet 权重；3D Medical 路线由 Python 3.10 AI 专项环境加载腾讯 MedicalNet 官方 23-dataset 权重，并按实际 MRI 序列数自动适配输入通道。权重结构匹配率不足时会直接拒绝正式运行。

`engine=interface` 只保留给开发排查，并会在 summary 中明确标记为 `interface_stub`；产品正式方案不会把这类输出当作研究结果。

训练入口：

```text
python -m pipeline.step_deep_learning.train_deep_model --manifest results/queue_manifest.json --config results/deep_learning_model_config.json --preset survival_free_foundation
```

训练会读取 `image_preprocess/preprocessed_queue.csv`，使用已经完成逐通道 Image/Mask 网格化和模态感知归一化的影像。多通道体素融合只在预检通过后使用 ROI 交集；identity resample 不是医学配准。2D 权重保存到 `deep_training/deep_model_weights.pt`；3D 权重保存到 `deep_training/medical3d_finetuned_weights.pt`。训练后的推理配置写入 `deep_training/trained_model_config.json`，不会回写作为断点身份依据的原始 `deep_learning_model_config.json`。

高级训练采用固定模板，不向学员开放 epoch、lr、target 等自定义输入。当前模板包括：

```text
survival_free_foundation       生存 Free 基线
survival_vip_finetune          生存 VIP 微调
survival_vip_3d_mri            生存 3D MRI 强化
classification_free_foundation 分类 Free 基线
classification_vip_finetune    分类 VIP 微调
classification_vip_3d_mri      分类 3D MRI 强化
```

`--preset auto` 会根据任务和模型类型自动选择模板；页面端保存训练模板后，也只会写入模板 ID 和锁定后的模板配置。
