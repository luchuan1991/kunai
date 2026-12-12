from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import pandas as pd


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def package_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:  # noqa: BLE001
        return "unknown"


def load_corpus(path: Path) -> pd.DataFrame:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    table = pd.DataFrame(rows)
    if table.empty or "ID" not in table.columns or "text" not in table.columns:
        raise ValueError("Transformer corpus must contain ID and text.")
    table["parsedDate"] = pd.to_datetime(table.get("date", ""), errors="coerce")
    return table


def mean_pool(last_hidden_state, attention_mask):
    import torch

    mask = attention_mask.unsqueeze(-1).expand(last_hidden_state.size()).float()
    return torch.sum(last_hidden_state * mask, dim=1) / torch.clamp(mask.sum(dim=1), min=1e-9)


def state_fingerprint(model) -> str:
    digest = hashlib.sha256()
    for index, (name, parameter) in enumerate(model.state_dict().items()):
        digest.update(name.encode("utf-8"))
        values = parameter.detach().cpu().reshape(-1)
        if values.numel():
            digest.update(values[: min(64, values.numel())].numpy().tobytes())
        if index >= 255:
            break
    return digest.hexdigest()


def run_transformer_request(payload: Dict[str, object]) -> Dict[str, object]:
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    output_dir = Path(str(payload.get("outputDir", "") or ""))
    output_dir.mkdir(parents=True, exist_ok=True)
    corpus_path = Path(str(payload.get("corpusPath", "") or ""))
    config = payload.get("config", {}) if isinstance(payload.get("config", {}), dict) else {}
    model_id = str(config.get("modelId", "") or "")
    if not model_id:
        raise ValueError("Transformer protocol has no modelId.")
    corpus = load_corpus(corpus_path)
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_id)
        model = AutoModel.from_pretrained(model_id)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"报告模型 {model_id} 未能加载；首次运行需要联网或本地缓存。原始错误：{exc}") from exc
    device = torch.device("cuda" if torch.cuda.is_available() and str(config.get("device", "auto")) != "cpu" else "cpu")
    model.eval().to(device)
    batch_size = max(1, int(config.get("batchSize", 8 if device.type == "cuda" else 4) or 4))
    max_length = max(64, min(512, int(config.get("maxLength", 512) or 512)))
    chunk_stride = max(0, min(max_length - 1, int(config.get("chunkStride", 64) or 0)))
    all_embeddings = []
    document_chunk_counts = []
    texts = corpus["text"].fillna("").astype(str).tolist()
    for text in texts:
        try:
            document_tokens = tokenizer(
                text,
                padding=True,
                truncation=True,
                max_length=max_length,
                stride=chunk_stride,
                return_overflowing_tokens=True,
                return_tensors="pt",
            )
        except (TypeError, ValueError):
            document_tokens = tokenizer(
                text,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="pt",
            )
        document_tokens.pop("overflow_to_sample_mapping", None)
        chunk_count = int(document_tokens["input_ids"].shape[0])
        document_chunk_counts.append(chunk_count)
        chunk_embeddings = []
        for start in range(0, chunk_count, batch_size):
            tokens = {key: value[start:start + batch_size].to(device) for key, value in document_tokens.items()}
            with torch.inference_mode():
                outputs = model(**tokens)
                embeddings = mean_pool(outputs.last_hidden_state, tokens["attention_mask"])
                embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
            chunk_embeddings.append(embeddings.detach().cpu())
        document_embedding = torch.cat(chunk_embeddings, dim=0).mean(dim=0, keepdim=True)
        document_embedding = torch.nn.functional.normalize(document_embedding, p=2, dim=1)
        all_embeddings.append(document_embedding.float().numpy())
    matrix = np.concatenate(all_embeddings, axis=0)
    corpus = corpus.reset_index(drop=True)
    longitudinal = bool(config.get("longitudinal", False))
    rows: List[Dict[str, object]] = []
    for patient_id, group in corpus.groupby("ID", sort=False):
        indices = group.index.to_numpy()
        patient_values = matrix[indices]
        row: Dict[str, object] = {"ID": str(patient_id)}
        mean_values = patient_values.mean(axis=0)
        for index, value in enumerate(mean_values):
            row[f"report_transformer_mean_{index:04d}"] = float(value)
        if longitudinal and len(group) >= 2:
            ordered = group.sort_values(["parsedDate"], na_position="last")
            first_index = int(ordered.index[0])
            last_index = int(ordered.index[-1])
            delta = matrix[last_index] - matrix[first_index]
            for index, value in enumerate(delta):
                row[f"report_transformer_delta_{index:04d}"] = float(value)
            row["report_transformer_first_last_cosine"] = float(np.dot(matrix[first_index], matrix[last_index]))
        rows.append(row)
    feature_table = pd.DataFrame(rows)
    feature_path = output_dir / "report_transformer_features.csv"
    feature_table.to_csv(feature_path, index=False, encoding="utf-8-sig")
    asset = {
        "schema": "huangsir.radiomics.report_transformer_asset.v1",
        "modelId": model_id,
        "modelFingerprint": state_fingerprint(model),
        "transformersVersion": package_version("transformers"),
        "torchVersion": package_version("torch"),
        "device": str(device),
        "embeddingDimensions": int(matrix.shape[1]),
        "maxLength": max_length,
        "chunkStride": chunk_stride,
        "documentChunks": int(sum(document_chunk_counts)),
        "maximumChunksPerDocument": int(max(document_chunk_counts) if document_chunk_counts else 0),
        "longitudinal": longitudinal,
        "weightsLoaded": True,
    }
    asset_path = output_dir / "report_transformer_asset.json"
    write_json(asset_path, asset)
    summary = {
        "schema": "huangsir.radiomics.report_transformer_summary.v1",
        "ok": True,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "samples": int(len(feature_table)),
        "documents": int(len(corpus)),
        "features": int(max(0, len(feature_table.columns) - 1)),
        "featurePath": str(feature_path),
        "assetPath": str(asset_path),
        "asset": asset,
    }
    write_json(output_dir / "report_transformer_summary.json", summary)
    return summary
