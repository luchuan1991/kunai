import json
from pathlib import Path

from torch.utils.data import Dataset
from transformers import BertTokenizer


class TCMDataset(Dataset):
    def __init__(self, data_path: str, tokenizer: BertTokenizer, max_length: int = 128):
        self.samples = self._load(data_path)
        self.tokenizer = tokenizer
        self.max_length = max_length

    def _load(self, path: str) -> list[dict]:
        p = Path(path)
        if p.suffix == ".json":
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        # 支持 txt 格式: label\ttext
        samples = []
        with open(p, encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split("\t", 1)
                if len(parts) == 2:
                    samples.append({"label": int(parts[0]), "text": parts[1]})
        return samples

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        item = self.samples[idx]
        encoding = self.tokenizer(
            item["text"],
            truncation=True,
            max_length=self.max_length,
            padding="max_length",
            return_tensors="pt",
        )
        return {k: v.squeeze(0) for k, v in encoding.items()}, item["label"]
