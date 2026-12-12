"""
Sol23 数据准备：检查病理 patch 目录结构。
"""
import os

from config import get_param  # unified config loader


def check_data():
    data_root = get_param('data_root', None)
    img_exts = tuple(get_param('img_exts', ['.jpg', '.png']))
    if not data_root or not os.path.isdir(data_root):
        print(f"data_root 不存在：{data_root}")
        return 0
    n = 0
    for r, _ds, fs in os.walk(data_root):
        n += sum(1 for f in fs if f.lower().endswith(img_exts))
    print(f"[sol23] patch 图像：{n} 个（{data_root}）")
    return n


def run(config_path='config.yaml'):
    return check_data()


if __name__ == '__main__':
    check_data()
