import torch
from transformers import BertForSequenceClassification, BertTokenizer


class TCMBertModel:
    def __init__(self, model_path: str, num_labels: int = 2, device: str = "cpu"):
        self.device = torch.device(device)
        self.tokenizer = BertTokenizer.from_pretrained(model_path)
        self.model = BertForSequenceClassification.from_pretrained(
            model_path, num_labels=num_labels
        ).to(self.device)

    def encode(self, texts: list[str], max_length: int = 128):
        return self.tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        )

    def forward(self, texts: list[str]):
        inputs = {k: v.to(self.device) for k, v in self.encode(texts).items()}
        with torch.no_grad():
            outputs = self.model(**inputs)
        return outputs.logits
