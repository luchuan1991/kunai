import argparse

import torch
import yaml
from transformers import BertForSequenceClassification, BertTokenizer


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def run_inference(cfg: dict):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_cfg = cfg["model"]
    model_path = cfg["train"]["checkpoint_dir"] + "/best_model"

    tokenizer = BertTokenizer.from_pretrained(model_path)
    model = BertForSequenceClassification.from_pretrained(model_path).to(device)
    model.eval()

    print("输入中医文本（输入 q 退出）:")
    while True:
        text = input("> ").strip()
        if text.lower() == "q":
            break
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=128)
        inputs = {k: v.to(device) for k, v in inputs.items()}
        with torch.no_grad():
            logits = model(**inputs).logits
        pred = logits.argmax(dim=-1).item()
        print(f"预测类别: {pred}  | logits: {logits.tolist()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/train_config.yaml")
    parser.add_argument("--model_config", default="configs/model_config.yaml")
    args = parser.parse_args()
    cfg = load_config(args.config)
    cfg.update(load_config(args.model_config))
    run_inference(cfg)
