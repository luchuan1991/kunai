import argparse

import yaml
from trainer import train


def parse_args():
    parser = argparse.ArgumentParser(description="TCM-BERT: 中医文本 BERT 微调")
    parser.add_argument("--mode", choices=["train", "infer"], default="train")
    parser.add_argument("--config", default="configs/train_config.yaml")
    parser.add_argument("--model_config", default="configs/model_config.yaml")
    return parser.parse_args()


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


if __name__ == "__main__":
    args = parse_args()
    cfg = load_config(args.config)
    model_cfg = load_config(args.model_config)
    cfg.update(model_cfg)

    if args.mode == "train":
        train(cfg)
    else:
        from scripts.inference import run_inference
        run_inference(cfg)
