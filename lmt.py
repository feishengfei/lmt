#!/usr/bin/env python3
import sys
import json
import urllib.request
import argparse
import re
from pathlib import Path

# ===================== 配置区（可修改） =====================
# FAV_LIST：现在使用 BCP-47 标准标签（小写为主）
FAV_LIST = ["en", "zh-Hans", "ja"]
# 离线模式本地MLX模型路径：本地文件夹 或者 HF repo id
OFFLINE_MODEL_PATH = str(Path.home() / ".lmstudio/models/lmstudio-community/gemma-4-E4B-it-MLX-4bit")
OFFLINE_TEMP = 0.1
OFFLINE_MAX_TOKENS = 2048

# PROMPTS key：BCP-47 语言标签；system 使用 lmt 字幕翻译风格提示词
PROMPTS = {
    "en": {
        "system": """You are professional subtitle translator. Translate the text to English.
RULES:
1. ONLY output final translated text.
2. DO NOT output any thinking process, analysis, reasoning, explanation.
3. No markdown, no notes, no extra words."""
    },
    "zh-Hans": {
        "system": """你是专业字幕翻译人员。将文本翻译成简体中文。
规则：
1. 仅输出最终译文。
2. 不得输出任何思考过程、分析、推理、解释内容。
3. 不使用Markdown格式，不加注释，不附带额外文字。"""
    },
    "zh-Hant": {
        "system": """你是專業字幕翻譯人員。將文本翻譯成繁體中文。
規則：
1. 僅輸出最終譯文。
2. 不得輸出任何思考過程、分析、推理、解釋內容。
3. 不使用Markdown格式，不加註釋，不附帶額外文字。"""
    },
    "ja": {
        "system": """あなたはプロの字幕翻訳者。日本語へ翻訳してください。
ルール：
1. 翻訳結果のテキストだけ出力せよ。
2. 思考プロセス、分析、解説を一切出力禁止。
3. Markdown、注釈、余分な文章は出力しない。
4. 振假名は「漢字 (かんじ)」の形式で出力する。"""
    },
    "ko": {
        "system": """전문 자막 번역가입니다. 텍스트를 한국어로 번역하십시오.
규칙:
1. 최종 번역된 텍스트만 출력하십시오.
2. 사고과정, 분석, 설명 절대 출력 금지.
3. 마크다운, 주석, 불필요한 문장 금지."""
    },
    "de": {
        "system": """Du bist ein professioneller Untertitel-Übersetzer. Übersetze den Text ins Deutsche.
REGELN:
1. Gib NUR den fertigen übersetzten Text aus.
2. Gib KEINE Denkprozesse, Analysen oder Erklärungen aus.
3. Kein Markdown, keine Notizen, keine zusätzlichen Wörter."""
    },
    "fr": {
        "system": """Vous êtes un traducteur professionnel de sous-titres. Traduisez le texte en français.
RÈGLES:
1. Ne renvoyez QUE le texte traduit final.
2. Ne produisez AUCUNE réflexion, analyse, raisonnement ou explication.
3. Pas de markdown, pas de notes, pas de texte supplémentaire."""
    },
    "es": {
        "system": """Eres un traductor profesional de subtítulos. Traduce el texto al español.
REGLAS:
1. Solo devuelve el texto traducido final.
2. No muestres procesos de pensamiento, análisis ni explicaciones.
3. Sin markdown, sin notas, sin palabras extra."""
    },
    "it": {
        "system": """Sei un traduttore professionista di sottotitoli. Traduci il testo in italiano.
REGOLE:
1. Restituisci SOLAMENTE il testo tradotto finale.
2. Non emettere ragionamenti, analisi o spiegazioni.
3. Nessun markdown, nessuna nota, nessun testo aggiuntivo."""
    },
    "pt-BR": {
        "system": """Você é um tradutor profissional de legendas. Traduza o texto para português-BR.
REGRAS:
1. Apenas produza o texto traduzido final.
2. Não mostre processo de pensamento, análise ou explicações.
3. Sem markdown, sem anotações, sem palavras extras."""
    },
    "ru": {
        "system": """Вы профессиональный переводчик субтитров. Переведите текст на русский язык.
ПРАВИЛА:
1. Выводите ТОЛЬКО итоговый перевод.
2. Не выводите рассуждения, анализ, объяснения.
3. Без Markdown, без примечаний, без лишних слов."""
    },
    "ar": {
        "system": """أنت مترجم ترجمة ترجمة احترافية للترجمة الفرعية. ترجم النص إلى اللغة العربية.
القواعد:
1. أخرج النص المترجم النهائي فقط.
2. لا تُخرج أي تفكير أو تحليل أو شرح.
3. لا تستخدم ماركداون، لا ملاحظات، لا كلمات إضافية."""
    },
    "sv": {
        "system": """Du är en professionell undertext-översättare. Översätt texten till svenska.
Regler:
1. Returnera ENBART den slutliga översatta texten.
2. Inga tankeprocesser, analyser eller förklaringar.
3. Ingen markdown, inga anteckningar, inga extra ord."""
    },
    "he": {
        "system": """אתה מתרגם כתוביות מקצועי. תרגם את הטקסט לעברית.
כללים:
1. פלט רק את הטקסט המתורגם הסופי.
2. אין להפיק תהליכי חשיבה, ניתוח או הסברים.
3. אין מרקדאון, אין הערות, אין מילים מיותרות."""
    }
}

# HTTP 模式配置（不使用--offline时生效）
MODEL_NAME = "gemma-4-e4b-it-mlx"
API_URL = "http://localhost:1234/api/v1/chat"
TIMEOUT = 120
# ===================== 配置区结束 =====================

# 离线全局缓存：只加载一次模型，多次翻译复用model/tokenizer
_offline_model = None
_offline_tokenizer = None
g_offline_model_path: Path | None = None

def normalize_bcp47(tag_input: str) -> str:
    mapping = {k.lower(): k for k in PROMPTS.keys()}
    return mapping.get(tag_input.lower(), tag_input)

def bcp47_to_upper_label(bcp_tag: str) -> str:
    return bcp_tag.upper()

def call_llm_http(text: str, sys_prompt: str) -> str:
    payload = {
        "model": MODEL_NAME,
        "input": text,
        "system_prompt": sys_prompt,
        "temperature": 0.1,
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
            for item in resp.get("output", []):
                if item.get("type") == "message":
                    return item.get("content", "").strip()
            return "[NO_OUTPUT]"
    except Exception as e:
        return f"[ERROR] {str(e)}"

def load_offline_model(model_path: Path):
    """加载MLX模型，全局只加载一次；必须传入Path对象，规避huggingface-hub repo-id校验bug"""
    global _offline_model, _offline_tokenizer
    if _offline_model is not None and _offline_tokenizer is not None:
        return _offline_model, _offline_tokenizer
    try:
        from mlx_lm import load
    except ImportError:
        raise RuntimeError("未安装mlx-lm，请执行 pip install mlx-lm")
    if not model_path.exists():
        raise FileNotFoundError(f"离线模型目录不存在：{model_path.resolve()}")
    print(f"[Offline] Loading model: {model_path.resolve()}", file=sys.stderr)
    model, tokenizer = load(model_path)
    _offline_model = model
    _offline_tokenizer = tokenizer
    return model, tokenizer

def call_llm_offline(text: str, sys_prompt: str) -> str:
    """离线mlx-lm推理，使用apply_chat_template，构造sampler，剥离thought标记"""
    try:
        assert g_offline_model_path is not None
        model, tokenizer = load_offline_model(g_offline_model_path)
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": text}
        ]
        prompt = tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=False
        )
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_sampler

        sampler = make_sampler(temp=OFFLINE_TEMP)

        resp = generate(
            model,
            tokenizer,
            prompt=prompt,
            max_tokens=OFFLINE_MAX_TOKENS,
            sampler=sampler,
            verbose=False
        )
        # 正则移除 <|channel>thought ... <channel|> 思考块
        cleaned = re.sub(r"<\|channel>thought.*?<channel\|>", "", resp, flags=re.DOTALL)
        cleaned = cleaned.strip()
        return cleaned

    except Exception as e:
        import traceback
        err_text = str(e) + "\n" + traceback.format_exc()
        return f"[ERROR] {err_text}"

def main():
    global g_offline_model_path
    parser = argparse.ArgumentParser(description="lmt.py 本地多语种字幕翻译工具（BCP-47标签；-O离线mlx-lm）")
    parser.add_argument("input", nargs="?", default=None, help="待翻译文本 / 文件路径；不传读取 stdin")
    parser.add_argument("--json", action="store_true", help="输出JSON结构化格式，便于程序解析（key为大写标签，兼容旧版）")
    parser.add_argument("-l", "--language", help="指定单个目标BCP-47语言标签，覆盖FAV_LIST，大小写均可")
    parser.add_argument("-L", "--list", action="store_true", help="列出全部支持的BCP-47语言标签，打印后直接退出，最高优先级")
    parser.add_argument("-O", "--offline", action="store_true", help="离线模式：直接mlx-lm加载本地模型，不走LM-Studio localhost http接口")
    parser.add_argument("--model-path", help="离线模式下模型目录路径，覆盖脚本内OFFLINE_MODEL_PATH配置")
    args = parser.parse_args()

    if args.list:
        supported = " ".join(PROMPTS.keys())
        print(supported)
        sys.exit(0)

    # 设置离线模型路径
    if args.offline:
        if args.model_path:
            g_offline_model_path = Path(args.model_path).expanduser().resolve()
        else:
            g_offline_model_path = Path(OFFLINE_MODEL_PATH).expanduser().resolve()

    target_lang_set: list[str]
    if args.language is not None:
        norm_lang = normalize_bcp47(args.language)
        if norm_lang not in PROMPTS:
            print(f"错误：不支持的语言标签：{args.language}（归一化后:{norm_lang}），使用 -L 查看全部支持列表", file=sys.stderr)
            sys.exit(1)
        target_lang_set = [norm_lang]
    else:
        target_lang_set = FAV_LIST

    source_text: str
    if args.input is not None:
        p = Path(args.input)
        if p.is_file():
            source_text = p.read_text(encoding="utf-8")
        else:
            source_text = args.input
    else:
        source_text = sys.stdin.read()
    source_text = source_text.strip()
    if not source_text:
        print("错误：输入为空。\n用法示例：\n  lmt.py \"待翻译文字\"\n  lmt.py input.txt\n  echo 文本 | lmt.py\n  lmt.py \"hi\" -l ja\n  lmt.py -L\n  lmt.py -O \"some text\"\n  lmt.py -O --model-path ~/my-model \"text\"", file=sys.stderr)
        sys.exit(1)

    # 选择推理后端
    if args.offline:
        call_fn = call_llm_offline
    else:
        call_fn = call_llm_http

    result_dict = {}
    result_lines = []
    for bcp_tag in target_lang_set:
        if bcp_tag not in PROMPTS:
            continue
        prompt_item = PROMPTS[bcp_tag]
        trans = call_fn(source_text, prompt_item["system"])
        out_label = bcp47_to_upper_label(bcp_tag)
        result_dict[out_label] = trans
        result_lines.append(f"【{out_label}】{trans}")

    if args.json:
        print(json.dumps(result_dict, ensure_ascii=False))
    else:
        print("\n".join(result_lines))

if __name__ == "__main__":
    main()
