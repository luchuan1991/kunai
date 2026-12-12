# sol33. text-clinical-single_multi_center

> 标题与说明待补：本目录的说明文件原为论文方法段摘录，缺方案标题。参数以 `config.yaml` 为准。
# Text-Clinical Solution — 临床文本处理与分析

> **去重说明（2026-08-14）**：本方案的代码与预训练权重（BERT-base-chinese / TCM-BERT / ZY-BERT，共约 3.2GB）原先与组件库重复，已去重。**代码与权重统一由 `packages/meddl/feature_extraction_text/` 提供**，本方案只保留方案级配置 `config.yaml`，运行时直接引用组件库。

## Overview
This comprehensive solution integrates multiple aspects of clinical text processing, including medical Q&A, EHR processing, literature mining, report generation, clinical decision support, and Traditional Chinese Medicine (TCM) text analysis.

## 代码与权重位置（去重后）

| 资产 | 位置 |
|------|------|
| 核心代码（30 个 py：NER / 检索 / 舌诊 / 训练器） | `packages/meddl/feature_extraction_text/` |
| 预训练权重（3.2GB） | `packages/meddl/feature_extraction_text/tcm_models/checkpoints/` |
| 词典（dictionary.txt / stopwords.txt） | `packages/meddl/feature_extraction_text/dict/` |
| 训练/推理脚本 | `packages/meddl/feature_extraction_text/scripts/` |
| 方案级配置 | 本目录 `config.yaml` |

## Integrated Components

### 1. Medical Question Answering
- Patient consultation and medical Q&A systems
- Medical exam assistance and knowledge retrieval

### 2. Electronic Health Record (EHR) Processing
- EHR information extraction and structuring
- ICD coding and clinical documentation summarization

### 3. Medical Literature Mining
- Literature summarization and relationship extraction
- Knowledge graph construction from medical texts

### 4. Medical Report Generation
- Automatic radiology and pathology report generation
- Structured report creation from clinical data

### 5. Clinical Decision Support
- Diagnostic assistance and treatment recommendation
- Risk assessment and clinical prediction models

### 6. Traditional Chinese Medicine (TCM) Text Analysis
- TCM syndrome text understanding and symptom extraction
- Specialized Chinese medical language models (TCM-BERT, ZY-BERT)
- TCM terminology named entity recognition (NER)

### 7. Disease Prediction
- Early disease screening and progression prediction
- Mortality risk assessment and readmission warnings

## Core Models
- TCM-BERT: Specialized BERT model for Traditional Chinese Medicine texts
- ZY-BERT: Chinese medicine and syndrome focused BERT model
- Clinical BERT variants for various medical NLP tasks
- Multi-modal models for clinical decision support

## Technical Stack
- PyTorch/Hugging Face Transformers for model implementation
- spaCy/BioBERT for medical NER and text processing
- Custom fine-tuning pipelines for clinical tasks
