#!/usr/bin/env python3
import sys
import json
import urllib.request
from pathlib import Path

# ===================== 配置项 =====================
API_URL = "http://localhost:1234/api/v1/chat"
MODEL_NAME = "gemma-4-e4b-it-mlx"
TIMEOUT = 1200
MAX_OUTPUT_TOKENS = 131072

SYSTEM_PROMPT = """你是专业Markdown文档翻译模型。将输入文档全部英文内容翻译成通顺中文。
规则：
1. 严格保留原始Markdown全部格式：标题、列表、链接、粗体、斜体、表格结构完全不变。
2. 所有被反引号包裹内容：行内`code`、代码块 ``` … ``` 完全跳过不翻译，原样保留。
3. 只翻译标题、普通正文、表格内文本；专业技术术语保留原文不强行翻译。
4. 只输出翻译完成后的完整Markdown文档，不要解释、不要前言后记，不要额外输出。
"""
# ==================================================


def is_binary_file(filepath: Path, check_size: int = 1024 * 4) -> bool:
    """读取文件头部字节，检测是否含有 \\x00 空字节，简易判断二进制文件"""
    try:
        with open(filepath, "rb") as f:
            chunk = f.read(check_size)
        return b"\x00" in chunk
    except Exception:
        return True


def make_output_path(src: Path) -> Path:
    """生成输出文件路径：主干_cn.后缀，无后缀则直接主干_cn"""
    stem = src.stem
    suffix = src.suffix
    new_name = f"{stem}_cn{suffix}"
    return src.with_name(new_name)


def call_llm_markdown(text: str) -> tuple[str | None, dict, str | None]:
    """
    返回: (输出文本, stats字典, 错误信息)
    成功：(content, stats, None)
    失败：(None, {}, error_string)
    """
    payload = {
        "model": MODEL_NAME,
        "input": text,
        "system_prompt": SYSTEM_PROMPT,
        "temperature": 0.1,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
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
            # 提取输出文本
            content = None
            for item in resp.get("output", []):
                if item.get("type") == "message":
                    content = item.get("content", "").strip()
                    break
            if content is None:
                return None, {}, "[NO_OUTPUT]"
            # 提取LM Studio原生stats指标
            stats = resp.get("stats", {})
            return content, stats, None

    except Exception as e:
        return None, {}, f"[ERROR] {str(e)}"


def main():
    if len(sys.argv) < 2:
        print("用法：python md_cn_trans.py file1.md file2.markdown README", file=sys.stderr)
        sys.exit(1)

    file_args = sys.argv[1:]

    # 统计计数器
    stat_total = len(file_args)
    stat_success = 0
    stat_skip_exists = 0
    stat_skip_notfound = 0
    stat_skip_suffix = 0
    stat_skip_binary = 0
    stat_fail_decode = 0
    stat_fail_api = 0

    # token全局汇总
    total_input_tokens = 0
    total_output_tokens = 0

    for arg in file_args:
        src_path = Path(arg)
        print(f"\n--- 处理: {src_path}")

        # 1. 文件是否存在
        if not src_path.exists():
            print(f"❌ 文件不存在，跳过: {src_path}")
            stat_skip_notfound += 1
            continue

        # 2. 后缀判断：有后缀时仅允许 .md / .markdown；无后缀放行
        suffix_low = src_path.suffix.lower()
        if suffix_low != "":
            if suffix_low not in (".md", ".markdown"):
                print(f"⏭️  后缀不支持，跳过: {src_path}")
                stat_skip_suffix += 1
                continue

        # 3. 二进制检测
        if is_binary_file(src_path):
            print(f"⏭️  检测为二进制文件，跳过: {src_path}")
            stat_skip_binary += 1
            continue

        out_path = make_output_path(src_path)

        # 4. 输出文件已存在直接跳过
        if out_path.exists():
            print(f"⏭️  目标文件已存在，跳过: {out_path}")
            stat_skip_exists += 1
            continue

        # 5. UTF‑8读取源文件
        source_text: str
        try:
            source_text = src_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"❌ UTF‑8解码失败，跳过: {src_path}")
            stat_fail_decode += 1
            continue
        except Exception as e:
            print(f"❌ 文件读取异常 {e}，跳过: {src_path}")
            stat_fail_decode += 1
            continue

        source_char_count = len(source_text)
        print(f"源文件字符数：{source_char_count}")

        # 6. 调用翻译接口
        result_text, stats, err_msg = call_llm_markdown(source_text)
        if err_msg is not None or result_text is None:
            print(f"❌ 翻译接口失败: {err_msg}")
            stat_fail_api += 1
            continue

        target_char_count = len(result_text)

        # 打印本次推理统计（防御取值，stats缺失返回0）
        in_tok = stats.get("input_tokens", 0)
        out_tok = stats.get("total_output_tokens", 0)
        tps = stats.get("tokens_per_second", 0.0)
        ttft = stats.get("time_to_first_token_seconds", 0.0)
        print(f"📈推理统计 | input_tokens={in_tok}, output_tokens={out_tok}, tok/s={tps:.2f}, ttft_s={ttft:.2f}")

        # 累加全局token
        total_input_tokens += in_tok
        total_output_tokens += out_tok

        # 写入输出
        try:
            out_path.write_text(result_text, encoding="utf-8")
            print(f"✅ 完成输出：{out_path} | 译文字符数：{target_char_count}")
            stat_success += 1
        except Exception as e:
            print(f"❌ 写入输出文件失败 {e}")
            stat_fail_api += 1

    # ========== 汇总统计 ==========
    print("\n" + "=" * 70)
    print("📊 批量处理统计汇总")
    print(f"总传入文件数     : {stat_total}")
    print(f"✅ 翻译成功      : {stat_success}")
    print(f"⏭️ 跳过‑已存在输出: {stat_skip_exists}")
    print(f"⏭️ 跳过‑文件不存在: {stat_skip_notfound}")
    print(f"⏭️ 跳过‑后缀非法  : {stat_skip_suffix}")
    print(f"⏭️ 跳过‑二进制文件: {stat_skip_binary}")
    print(f"❌ 失败‑解码错误  : {stat_fail_decode}")
    print(f"❌ 失败‑翻译接口  : {stat_fail_api}")
    print(f"🔢 Token全局汇总 | total_input_tokens={total_input_tokens}, total_output_tokens={total_output_tokens}")
    print("=" * 70)


if __name__ == "__main__":
    main()
