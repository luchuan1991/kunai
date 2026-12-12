import base64
import csv
import os
from pathlib import Path

from dashscope import MultiModalConversation

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp'}
DEFAULT_PROMPT = "请分析这张舌象图片，输出舌象的属性，包括但不限于舌色、舌苔、舌形等特征。"
MODEL_NAME = "qwen-vl-plus"


def _get_image_base64(image_path: str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def analyze_tongue_image(image_path: str, prompt: str = DEFAULT_PROMPT) -> str:
    if not os.path.exists(image_path):
        return f"文件不存在: {image_path}"

    image_base64 = _get_image_base64(image_path)
    messages = [{
        "role": "user",
        "content": [
            {"image": f"data:image/jpeg;base64,{image_base64}"},
            {"text": prompt},
        ],
    }]

    try:
        response = MultiModalConversation.call(model=MODEL_NAME, messages=messages)
        if response.status_code == 200:
            content = response.output.choices[0]["message"]["content"]
            if isinstance(content, list):
                return next((item["text"] for item in content if item.get("text")), "")
            return content
        return f"API调用失败: {response.code} - {response.message}"
    except Exception as e:
        return f"处理图像时出错: {str(e)}"


def process_tongue_images(
    input_dir: str = "data/raw/tongues",
    output_csv: str = "data/processed/results.csv",
    prompt: str = DEFAULT_PROMPT,
) -> None:
    tongues_dir = Path(input_dir)
    if not tongues_dir.exists():
        print(f"目录不存在: {tongues_dir}")
        return

    image_files = [f for f in tongues_dir.iterdir()
                   if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS]
    if not image_files:
        print(f"{tongues_dir} 中没有找到图像文件")
        return

    Path(output_csv).parent.mkdir(parents=True, exist_ok=True)
    with open(output_csv, mode="w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["文件名", "舌象属性分析结果"])
        for img in image_files:
            print(f"正在处理: {img.name}")
            writer.writerow([img.name, analyze_tongue_image(str(img), prompt)])
            print(f"完成: {img.name}")

    print(f"结果已保存到 {output_csv}")


if __name__ == "__main__":
    process_tongue_images()
