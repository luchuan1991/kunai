from pathlib import Path

import torch
import yaml
from data_loader import TCMDataset
from sklearn.metrics import accuracy_score, f1_score
from torch.utils.data import DataLoader, random_split
from transformers import (
    AdamW,
    BertForSequenceClassification,
    BertTokenizer,
    get_linear_schedule_with_warmup,
)


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def resolve_pretrain_path(value: str) -> str:
    """把配置里指向 pretrain/ 的相对路径映射到实际权重目录。

    权重目录可能已移出仓库（不进网盘），由 kunai_paths.pretrain_dir 决定实际位置；
    不含 pretrain/ 的路径、或找不到 kunai_paths 时原样返回。
    """
    norm = str(value).replace("\\", "/")
    if "pretrain/" not in norm:
        return value
    try:
        import sys

        here = Path(__file__).resolve()
        for p in [here, *here.parents]:
            if (p / "kunai_paths.py").is_file():
                if str(p) not in sys.path:
                    sys.path.insert(0, str(p))
                from kunai_paths import pretrain_dir

                tail = norm.split("pretrain/", 1)[1]
                return str(pretrain_dir().joinpath(*[t for t in tail.split("/") if t]))
    except Exception:  # noqa: BLE001
        pass
    return value


def train(cfg: dict):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_cfg = cfg["model"]
    model_cfg["pretrain_path"] = resolve_pretrain_path(model_cfg["pretrain_path"])
    train_cfg = cfg["train"]

    tokenizer = BertTokenizer.from_pretrained(model_cfg["pretrain_path"])
    dataset = TCMDataset(train_cfg["data_path"], tokenizer, train_cfg["max_length"])

    val_size = int(len(dataset) * train_cfg["val_ratio"])
    train_size = len(dataset) - val_size
    train_set, val_set = random_split(dataset, [train_size, val_size])

    train_loader = DataLoader(train_set, batch_size=train_cfg["batch_size"], shuffle=True)
    val_loader = DataLoader(val_set, batch_size=train_cfg["batch_size"])

    model = BertForSequenceClassification.from_pretrained(
        model_cfg["pretrain_path"], num_labels=model_cfg["num_labels"]
    ).to(device)

    optimizer = AdamW(model.parameters(), lr=train_cfg["learning_rate"], weight_decay=train_cfg["weight_decay"])
    total_steps = len(train_loader) * train_cfg["epochs"]
    scheduler = get_linear_schedule_with_warmup(
        optimizer, num_warmup_steps=int(total_steps * 0.1), num_training_steps=total_steps
    )

    best_f1 = 0.0
    save_dir = Path(train_cfg["checkpoint_dir"])
    save_dir.mkdir(parents=True, exist_ok=True)

    for epoch in range(train_cfg["epochs"]):
        model.train()
        total_loss = 0.0
        for batch, labels in train_loader:
            inputs = {k: v.to(device) for k, v in batch.items()}
            labels = torch.tensor(labels).to(device)
            outputs = model(**inputs, labels=labels)
            loss = outputs.loss
            loss.backward()
            optimizer.step()
            scheduler.step()
            optimizer.zero_grad()
            total_loss += loss.item()

        model.eval()
        preds, trues = [], []
        with torch.no_grad():
            for batch, labels in val_loader:
                inputs = {k: v.to(device) for k, v in batch.items()}
                logits = model(**inputs).logits
                preds.extend(logits.argmax(dim=-1).cpu().tolist())
                trues.extend(labels.tolist())

        acc = accuracy_score(trues, preds)
        f1 = f1_score(trues, preds, average="macro")
        print(f"Epoch {epoch+1}/{train_cfg['epochs']} | loss={total_loss/len(train_loader):.4f} | acc={acc:.4f} | f1={f1:.4f}")

        if f1 > best_f1:
            best_f1 = f1
            model.save_pretrained(save_dir / "best_model")
            tokenizer.save_pretrained(save_dir / "best_model")
            print(f"  => saved best model (f1={best_f1:.4f})")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/train_config.yaml")
    args = parser.parse_args()
    train(load_config(args.config))
