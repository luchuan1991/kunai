"""
main.py — sol89 环境暴露-轨迹大数据-关联分析 入口。

用法：
    python main.py --mode data / train / eval / infer
"""

import argparse


def main():
    parser = argparse.ArgumentParser(
        description="sol89: 轨迹大数据(GPS/手机信令)→动态环境暴露→健康关联分析")
    parser.add_argument("--mode", type=str, required=True,
                        choices=["data", "train", "eval", "infer"])
    args = parser.parse_args()

    if args.mode == "data":
        import dataset
        dataset.summarize(*dataset.make_study())
    elif args.mode == "train":
        import train
        r = train.run_pipeline()
        print(f"[暴露面重建] RMSE={r['exposure_surface_rmse']:.2f} R²={r['exposure_surface_r2']:.3f}")
        print(f"[主关联] 校正 OR={r['or_adj']:.3f} (P={r['or_adj_p']:.4f}) | "
              f"E-value={r['evalue']:.3f}")
    elif args.mode == "eval":
        import train
        import eval
        eval.run_eval(train.run_pipeline())
    elif args.mode == "infer":
        import inference
        inference.run_inference()


if __name__ == "__main__":
    main()
