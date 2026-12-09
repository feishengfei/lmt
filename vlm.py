#!/usr/bin/env python3
import sys
import json
import urllib.request
import base64
import argparse
from io import BytesIO
from pathlib import Path
from PIL import Image

# ===================== 配置项 =====================
API_URL = "http://localhost:1234/api/v1/chat"
MODEL_NAME = "gemma-4-e4b-it"
TIMEOUT = 1200
CONTEXT_LENGTH = 8192

SYSTEM_PROMPT = """你是图像解析模型，分析这张图片。只返回严格合法YAML，禁止输出任何解释、前言、markdown、代码块标记。
输出字段：
image: 简短描述图片画面内容；
text: 提取图片内全部可见OCR文本，无文字填写空字符串 ""。
"""
# ==================================================


def image_to_data_url(filepath: Path) -> str | None:
    """使用PIL加载图片，转为data-url；失败返回None"""
    try:
        with Image.open(filepath) as im:
            img_format = im.format.lower()
            buf = BytesIO()
            im.save(buf, format=im.format)
            b64_data = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/{img_format};base64,{b64_data}"
    except Exception:
        return None


def call_vlm_api(data_url: str) -> tuple[str | None, dict, str | None]:
    """
    调用LM-Studio /api/v1/chat VLM接口
    返回: (模型输出文本, stats字典, 错误信息)
    成功：(content, stats, None)
    失败：(None, {}, error_msg)
    """
    payload = {
        "model": MODEL_NAME,
        "input": [
            {"type": "text", "content": SYSTEM_PROMPT},
            {"type": "image", "data_url": data_url}
        ],
        "temperature": 0.0,
        "context_length": CONTEXT_LENGTH,
        "max_output_tokens": 2048,
        "stream": False
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as f:
            resp = json.load(f)
            content = None
            for item in resp.get("output", []):
                if item.get("type") == "message":
                    content = item.get("content", "").strip()
                    break
            if content is None:
                return None, {}, "[NO_OUTPUT]"
            stats = resp.get("stats", {})
            return content, stats, None
    except Exception as e:
        return None, {}, f"[ERROR] {str(e)}"


def main():
    parser = argparse.ArgumentParser(description="vlm.py：本地VLM批量解析图片，输出YAML数组到stdout")
    parser.add_argument("-v", "--verbose", action="store_true", help="在stderr输出处理日志与推理统计信息")
    parser.add_argument("images", nargs="+", help="一个或多个图片文件路径")
    args = parser.parse_args()

    file_list = args.images
    verbose = args.verbose

    # 统计计数器
    stat_total = len(file_list)
    stat_success = 0
    stat_skip_notfound = 0
    stat_skip_badimage = 0
    stat_fail_api = 0

    total_input_tokens = 0
    total_output_tokens = 0

    result_items = []

    for img_path_str in file_list:
        img_path = Path(img_path_str)
        if verbose:
            print(f"\n--- 处理图片: {img_path}", file=sys.stderr)

        # 1. 文件是否存在
        if not img_path.exists():
            print(f"❌ 文件不存在，跳过: {img_path}", file=sys.stderr)
            stat_skip_notfound += 1
            continue

        # 2. PIL加载并转data-url
        data_url = image_to_data_url(img_path)
        if data_url is None:
            print(f"❌ 不是合法图片 / 加载失败，跳过: {img_path}", file=sys.stderr)
            stat_skip_badimage += 1
            continue

        # 3. 调用VLM接口
        output_text, stats, err = call_vlm_api(data_url)
        if err is not None or output_text is None:
            print(f"❌ VLM推理失败: {err}", file=sys.stderr)
            stat_fail_api += 1
            continue

        # verbose打印单张推理指标
        if verbose:
            in_tok = stats.get("input_tokens", 0)
            out_tok = stats.get("total_output_tokens", 0)
            tps = stats.get("tokens_per_second", 0.0)
            ttft = stats.get("time_to_first_token_seconds", 0.0)
            print(
                f"📈推理统计 | input_tokens={in_tok}, output_tokens={out_tok}, tok/s={tps:.2f}, ttft_s={ttft:.2f}",
                file=sys.stderr
            )
            total_input_tokens += in_tok
            total_output_tokens += out_tok

        stat_success += 1
        result_items.append(output_text)

    # 解析每一段YAML片段，组装顶层list输出到stdout
    print("-", file=sys.stdout)
    for piece in result_items:
        lines = piece.strip().splitlines()
        for line in lines:
            print(f"  {line}", file=sys.stdout)
        if piece is not result_items[-1]:
            print("-", file=sys.stdout)

    # verbose模式输出汇总统计到stderr
    if verbose:
        print("\n" + "=" * 70, file=sys.stderr)
        print("📊 批量图片解析统计汇总", file=sys.stderr)
        print(f"总传入文件数     : {stat_total}", file=sys.stderr)
        print(f"✅ 解析成功      : {stat_success}", file=sys.stderr)
        print(f"⏭️ 跳过-文件不存在: {stat_skip_notfound}", file=sys.stderr)
        print(f"⏭️ 跳过-图片加载失败: {stat_skip_badimage}", file=sys.stderr)
        print(f"❌ 失败-VLM接口  : {stat_fail_api}", file=sys.stderr)
        print(f"🔢 Token全局汇总 | total_input_tokens={total_input_tokens}, total_output_tokens={total_output_tokens}", file=sys.stderr)
        print("=" * 70, file=sys.stderr)


if __name__ == "__main__":
    main()
