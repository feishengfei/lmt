#!/usr/bin/env python3
"""
xcstrings_translate.py
翻译 Xcode Localizable.xcstrings 文件，调用本地 LM-Studio openai-compatible 接口
遵循 xcstrings 1.3 JSON schema
只补译尚未翻译的条目，不会覆盖已 state=translated 的内容
"""
import sys
import json
import urllib.request
import argparse
from pathlib import Path
from tqdm import tqdm

# ===================== 配置区（可修改） =====================
# 目标语言列表：BCP-47 标签，和 xcstrings 文件内部完全一致
TARGET_LANGS = [
    "zh-Hans",   # 简体中文
    "zh-Hant",   # 繁体中文
    "ja",        # 日语
    "ko",        # 韩语
    "de",        # 德语
    "fr",        # 法语
    "es",        # 西班牙语
    "it",        # 意大利语
    "pt-BR",     # 巴西葡萄牙语
    "ru",        # 俄语
    "en-GB",     # 英式英语
    "en-AU",     # 澳大利亚英语
    "ar",        # 阿拉伯语 (RTL 从右向左)
    "sv",        # 瑞典语
    "he",        # 希伯来语 (RTL 从右向左)
]

# 每种语言对应的 system prompt；key = BCP-47 语言码
LANG_PROMPTS = {
    "zh-Hans": {
        "system": """你是专业软件UI翻译。将输入英文翻译成简体中文UI文本。
规则：
1. 仅输出译文，不要输出思考、解释、markdown。
2. 保持软件界面用语简洁，符合苹果 macOS/iOS 软件本地化风格。
3. 不要增加额外标点、注释。"""
    },
    "zh-Hant": {
        "system": """你是专业软件UI翻译。将输入英文翻译成繁体中文UI文本。
規則：
1. 僅輸出譯文，不要輸出思考、解釋、markdown。
2. 保持軟件介面用語簡潔，符合蘋果 macOS/iOS 軟體在地化風格。
3. 不要增加額外標點、註解。"""
    },
    "ja": {
        "system": """あなたはソフトウェアUI専門翻訳者。英語を日本語のUIテキストに翻訳せよ。
ルール：
1. 翻訳結果のみ出力。思考プロセス、解説、Markdown一切禁止。
2. Apple iOS/macOS のローカライゼーション文体に従う。
3. 余分な記号、注釈を追加しない。"""
    },
    "ko": {
        "system": """소프트웨어 UI 전문 번역가입니다. 영어를 한국어 UI 텍스트로 번역하십시오.
규칙:
1. 번역 결과 텍스트만 출력. 사고과정, 설명, 마크다운 금지.
2. Apple iOS/macOS 소프트웨어 현지화 스타일 준수.
3. 불필요한 기호나 주석을 추가하지 마십시오."""
    },
    "de": {
        "system": """Du bist ein professioneller Software-UI-Übersetzer. Übersetze Englisch zu deutschem UI-Text.
Regeln:
1. Gib NUR den fertigen Übersetzungstext aus. Keine Denkprozesse, keine Erklärungen, kein Markdown.
2. Halte dich an Apple iOS/macOS Lokalisierungsstil.
3. Füge keine extra Zeichen oder Kommentare hinzu."""
    },
    "fr": {
        "system": """Vous êtes traducteur professionnel d'interface logicielle. Traduisez l'anglais en texte d'interface français.
Règles:
1. Ne renvoyez QUE le texte traduit. Pas de raisonnement, pas de Markdown, pas de commentaires.
2. Respectez le style de localisation Apple iOS/macOS.
3. N'ajoutez aucun symbole ou note supplémentaire."""
    },
    "es": {
        "system": """Traductor profesional de interfaces de software. Traduce el inglés a texto de interfaz en español.
Reglas:
1. Devuelve SOLO el texto traducido. Sin razonamientos, sin markdown, sin comentarios.
2. Sigue el estilo de localización de Apple iOS/macOS.
3. No añadas símbolos ni notas extra."""
    },
    "it": {
        "system": """Traduttore professionista per interfacce software. Traduci dall'inglese al testo UI italiano.
Regole:
1. Restituisci SOLAMENTE il testo tradotto. Nessun ragionamento, markdown o note.
2. Segui lo stile di localizzazione Apple iOS/macOS.
3. Non aggiungere simboli o commenti extra."""
    },
    "pt-BR": {
        "system": """Tradutor profissional de interface de software. Traduza inglês para texto de interface em português-BR.
Regras:
1. Retorne APENAS o texto traduzido. Sem raciocínio, markdown ou comentários.
2. Siga o estilo de localização Apple iOS/macOS para Brasil.
3. Não adicione símbolos ou anotações extras."""
    },
    "ru": {
        "system": """Профессиональный переводчик интерфейсов ПО. Переведите английский текст на русский для UI.
Правила:
1. Выводите ТОЛЬКО готовый перевод. Без рассуждений, Markdown и комментариев.
2. Придерживайтесь стиля локализации Apple iOS/macOS.
3. Не добавляйте лишних символов и примечаний."""
    },
    "en-GB": {
        "system": """You are software UI localizer. Rewrite given US-English source text to British-English UI text.
Rules:
1. Output ONLY final text. No explanation, no markdown.
2. Use British-English spelling and terminology for macOS/iOS UI.
3. Do not add extra notes."""
    },
    "en-AU": {
        "system": """You are software UI localizer. Rewrite given US-English source text to Australian-English UI text.
Rules:
1. Output ONLY final text. No explanation, no markdown.
2. Use Australian-English spelling for macOS/iOS UI.
3. Do not add extra notes."""
    },
    "ar": {
            "system": """أنت مترجم واجهات برمجية محترف. ترجم النص الإنجليزي إلى نص واجهة مستخدم باللغة العربية.
القواعد:
1. أخرج النص المترجم النهائي فقط. لا تفكر، لا تشرح، لا تستخدم ماركداون.
2. اتبع أسلوب ترجمة Apple iOS/macOS للغة العربية (كتابة من اليمين إلى اليسار RTL).
3. لا تضف رموزًا أو تعليقات إضافية."""
    },
    "sv": {
            "system": """Du är en professionell översättare av program-UI-texter. Översätt engelsk text till svensk gränssnittstext.
Regler:
1. Returnera ENBART den färdiga översättningen. Inga resonemang, ingen markdown, inga kommentarer.
2. Följ Apples lokaliseringsstil för iOS/macOS på svenska.
3. Lägg inte till onödiga tecken eller anmärkningar."""
    },
    "he": {
            "system": """אתה מתרגם ממשק תוכנה מקצועי. תרגם טקסט אנגלי לטקסט ממשק משתמש בעברית.
כללים:
1. פלט רק את הטקסט המתורגם הסופי. אין לחשוב, אין להסביר, אין להשתמש במרקדאון.
2. שמור על סגנון לוקליזציה של Apple iOS/macOS לעברית (כתיבה מימין לשמאל RTL).
3. אל תוסיף תווים נוספים או הערות."""
    },
}

# LM-Studio OpenAI-compatible endpoint (使用标准 chat/completions，和 lmt.py 区分)
MODEL_NAME = "gemma-4-e4b-it-mlx"
API_URL = "http://localhost:1234/v1/chat/completions"
TIMEOUT = 120
# ===================== 配置区结束 =====================


def call_llm_translate(source_text: str, system_prompt: str) -> str:
    """调用 LM-Studio openai 兼容接口，返回译文；出错返回 [ERROR]xxx"""
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": source_text}
        ],
        "temperature": 0.1,
        "max_tokens": 1024,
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
            content = resp["choices"][0]["message"]["content"].strip()
            return content
    except Exception as e:
        return f"[ERROR] {str(e)}"


def main():
    parser = argparse.ArgumentParser(
        description="xcstrings_translate.py — translate Localizable.xcstrings via local LLM"
    )
    parser.add_argument("xcstrings_file", help="Path to Localizable.xcstrings (no .json suffix)")
    parser.add_argument("-D", "--dry-run", action="store_true", help="Dry run: print only, do NOT write file")
    parser.add_argument("-V", "--verbose", action="store_true", help="Verbose mode: print each translation detail; default off, use tqdm progress bar")
    args = parser.parse_args()

    fp = Path(args.xcstrings_file)
    if not fp.exists():
        print(f"文件不存在: {fp}", file=sys.stderr)
        sys.exit(1)

    # 读取 xcstrings json
    raw_data = fp.read_text(encoding="utf-8")
    doc = json.loads(raw_data)

    source_lang = doc.get("sourceLanguage", "en")
    strings_root = doc.get("strings", {})
    print(f"sourceLanguage = {source_lang}, total string entries: {len(strings_root)}")

    modified_count = 0

    items_iter = strings_root.items()
    if not args.verbose:
        items_iter = tqdm(items_iter, desc="Translating", unit="key")

    for key_text, entry in items_iter:
        localizations = entry.setdefault("localizations", {})
        for target_lang in TARGET_LANGS:
            # 跳过没有配置prompt的语言
            if target_lang not in LANG_PROMPTS:
                if args.verbose:
                    print(f"skip lang {target_lang}: no prompt defined")
                continue
            # 如果该语言已经存在并且状态是 translated → 跳过，不覆盖
            loc = localizations.get(target_lang)
            if loc is not None:
                su = loc.get("stringUnit", {})
                state = su.get("state")
                if state == "translated":
                    continue
            # 需要翻译
            sys_prompt = LANG_PROMPTS[target_lang]["system"]
            if args.verbose:
                print(f"\n[TRANSLATE] key={repr(key_text)}, target={target_lang}")
            translated_val = call_llm_translate(key_text, sys_prompt)
            if args.verbose:
                print(f" -> result: {repr(translated_val)}")
            if translated_val.startswith("[ERROR]"):
                if args.verbose:
                    print(f"skip due LLM error: {translated_val}")
                continue
            # 写入 xcstrings 结构，state=translated
            localizations[target_lang] = {
                "stringUnit": {
                    "state": "translated",
                    "value": translated_val
                }
            }
            modified_count += 1

    print(f"\nDone. Modified entries count: {modified_count}")

    if not args.dry_run:
        # 原地写回，保留json缩进，Xcode可直接识别
        output_json = json.dumps(doc, ensure_ascii=False, indent=2)
        fp.write_text(output_json, encoding="utf-8")
        print(f"Wrote back to {fp}")
    else:
        print("Dry-run mode, file not saved.")


if __name__ == "__main__":
    main()
