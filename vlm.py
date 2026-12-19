#!/usr/bin/env python3
import sys
import json
import urllib.request
import base64
import argparse
import tempfile
from io import BytesIO
from pathlib import Path
from PIL import Image
from typing import Optional, Tuple

# ===================== 配置项 =====================
API_URL = "http://localhost:1234/api/v1/chat"
MODEL_NAME = "gemma-4-e4b-it-mlx"
TIMEOUT = 1200          # LLM推理超时
DOWNLOAD_TIMEOUT = 15  # URL图片下载独立超时
CONTEXT_LENGTH = 8192

SYSTEM_PROMPT = """你是图像解析模型，分析这张图片。只返回严格合法YAML，禁止输出任何解释、前言、markdown、代码块标记。
输出字段：
image: 简短描述图片画面内容；
text: 提取图片内全部可见OCR文本，无文字填写空字符串 ""。
"""
# ==================================================


def is_http_url(s: str) -> bool:
    return s.startswith("http://") or s.startswith("https://")


def download_image_to_tempfile(url: str) -> Optional[Path]:
    """下载网络图片到系统临时文件；失败返回None；允许3xx重定向"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
            if resp.getcode() != 200:
                print(f"❌ URL返回非200状态码: {resp.getcode()}, url={url}", file=sys.stderr)
                return None
            data = resp.read()
        # 创建临时文件，关闭后不自动删除，后续手动unlink
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".tmpimg")
        with open(tmp_fd, "wb") as f:
            f.write(data)
        return Path(tmp_path)
    except Exception as e:
        print(f"❌ URL下载失败 url={url} : {str(e)}", file=sys.stderr)
        return None


def image_to_data_url(filepath: Path) -> Optional[str]:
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


def call_vlm_api(data_url: str) -> Tuple[Optional[str], dict, Optional[str]]:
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
            content: Optional[str] = None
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
    parser = argparse.ArgumentParser(description="vlm.py：本地/网络图片批量VLM解析，输出YAML数组到stdout")
    parser.add_argument("-v", "--verbose", action="store_true", help="在stderr输出处理日志与推理统计信息")
    parser.add_argument("images", nargs="+", help="一个或多个本地图片路径 / http(s)图片URL")
    args = parser.parse_args()

    item_list = args.images
    verbose = args.verbose

    # 统计计数器
    stat_total = len(item_list)
    stat_success = 0
    stat_skip_notfound = 0
    stat_skip_badimage = 0
    stat_fail_api = 0
    stat_fail_url_download = 0

    total_input_tokens = 0
    total_output_tokens = 0

    result_items = []

    for entry in item_list:
        tmp_file: Optional[Path] = None
        source_label = entry

        if verbose:
            print(f"\n--- 处理: {source_label}", file=sys.stderr)

        # 判断是URL还是本地文件
        if is_http_url(entry):
            tmp_file = download_image_to_tempfile(entry)
            if tmp_file is None:
                stat_fail_url_download += 1
                continue
            work_path = tmp_file
        else:
            work_path = Path(entry)
            # 本地文件：是否存在
            if not work_path.exists():
                print(f"❌ 文件不存在，跳过: {work_path}", file=sys.stderr)
                stat_skip_notfound += 1
                continue

        # PIL加载并转data-url
        data_url = image_to_data_url(work_path)

        # 清理临时文件（无论成功失败都执行）
        if tmp_file is not None:
            try:
                tmp_file.unlink(missing_ok=True)
            except Exception:
                pass

        if data_url is None:
            if is_http_url(entry):
                print(f"❌ URL下载内容不是合法图片，跳过 url={entry}", file=sys.stderr)
                stat_fail_url_download += 1
            else:
                print(f"❌ 不是合法图片 / 加载失败，跳过: {work_path}", file=sys.stderr)
                stat_skip_badimage += 1
            continue

        # 调用VLM接口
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

    # 输出YAML数组到stdout
    for idx, piece in enumerate(result_items):
        if idx == 0:
            print("-", file=sys.stdout)
        lines = piece.strip().splitlines()
        for line in lines:
            print(f"  {line}", file=sys.stdout)
        if idx != len(result_items) - 1:
            print("-", file=sys.stdout)

    # verbose模式输出汇总统计到stderr
    if verbose:
        print("\n" + "=" * 70, file=sys.stderr)
        print("📊 批量图片解析统计汇总", file=sys.stderr)
        print(f"总传入条目数     : {stat_total}", file=sys.stderr)
        print(f"✅ 解析成功      : {stat_success}", file=sys.stderr)
        print(f"⏭️ 跳过-文件不存在: {stat_skip_notfound}", file=sys.stderr)
        print(f"⏭️ 跳过-图片加载失败: {stat_skip_badimage}", file=sys.stderr)
        print(f"❌ 失败-URL下载  : {stat_fail_url_download}", file=sys.stderr)
        print(f"❌ 失败-VLM接口  : {stat_fail_api}", file=sys.stderr)
        print(f"🔢 Token全局汇总 | total_input_tokens={total_input_tokens}, total_output_tokens={total_output_tokens}", file=sys.stderr)
        print("=" * 70, file=sys.stderr)


if __name__ == "__main__":
    main()
