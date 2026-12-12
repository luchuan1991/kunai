# # 🔢 病历文本 → BERT特征向量提取# > 使用 `bert-base-chinese` 将中文电子病历编码为768维特征向量## ## 依赖# ```bash# pip install transformers torch# ```

def _KP(value):
    """把历史 kunai 绝对路径重写为当前位置（pretrain/ 可能已移出仓库）。找不到路径模块时原样返回。"""
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _here = _Path(__file__).resolve()
        for _p in [_here, *_here.parents]:
            if (_p / "kunai_paths.py").is_file():
                if str(_p) not in _sys.path:
                    _sys.path.insert(0, str(_p))
                from kunai_paths import legacy_to_current
                return legacy_to_current(value)
    except Exception:
        pass
    return value

import torch
from transformers import AutoTokenizer, AutoModel
import numpy as np

# 加载中文BERT（优先本机离线模型，避免 HuggingFace 下载；模型在 pretrain/nlp/bert-base-chinese）
model_name = _KP(r"E:/kunai/pretrain/nlp/bert-base-chinese")
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModel.from_pretrained(model_name)
model.eval()

# 示例病历文本
texts = [
    "患者男，58岁，因'双下肢水肿2月余'入院。既往高血压病史10年，2型糖尿病病史5年。",
    "患者女，45岁，因'乏力、纳差1月'就诊。舌质淡红，苔薄白，脉细弱。辨证：气血两虚证。",
    "患者男，62岁，血液透析3年。近1月反复出现透析中低血压。舌质紫暗，有瘀斑，脉涩。",
    "患者女，36岁，体检发现尿蛋白+++。24h尿蛋白定量3.2g。辨证：脾肾气虚，湿瘀互结。",
]

def extract_features(texts, max_length=128):
    """提取BERT [CLS] 特征向量"""
    features = []
    with torch.no_grad():
        for text in texts:
            inputs = tokenizer(text, return_tensors='pt', truncation=True, 
                              padding=True, max_length=max_length)
            outputs = model(**inputs)
            cls_embedding = outputs.last_hidden_state[:, 0, :].squeeze().numpy()
            features.append(cls_embedding)
    return np.array(features)

embeddings = extract_features(texts)
print(f'特征矩阵: {embeddings.shape}')  # [4, 768]
print(f'Vector norm: {np.linalg.norm(embeddings, axis=1)}')

# 文本相似度
from sklearn.metrics.pairwise import cosine_similarity
sim_matrix = cosine_similarity(embeddings)
import pandas as pd
pd.DataFrame(sim_matrix, columns=[f'Text {i+1}' for i in range(4)],
             index=[f'Text {i+1}' for i in range(4)]).round(3)

