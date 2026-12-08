#!/usr/bin/env python3
import sys
import json
import urllib.request

# Qwen3‑TTS支持全部10种语言标签，可在此调整启用列表
# FAV_LIST = ["EN", "CN", "JA", "KO", "DE", "FR", "ES", "IT", "PT", "RU"]
FAV_LIST = ["EN", "CN", "JA"]

# 内置4套提示词，顺序：EN, CN, JA, KO
PROMPTS = [
    {
        "label": "EN",
        "system": """You are professional subtitle translator. Translate the text to English.
RULES:
1. ONLY output final translated text.
2. DO NOT output any thinking process, analysis, reasoning, explanation.
3. No markdown, no notes, no extra words."""
    },
    {
        "label": "CN",
        "system": """你是专业字幕翻译人员。将文本翻译成中文。
规则：
1. 仅输出最终译文。
2. 不得输出任何思考过程、分析、推理、解释内容。
3. 不使用Markdown格式，不加注释，不附带额外文字。"""
    },
    {
        "label": "JA",
        "system": """あなたはプロの字幕翻訳者。日本語へ翻訳してください。
ルール：
1. 翻訳結果のテキストだけ出力せよ。
2. 思考プロセス、分析、解説を一切出力禁止。
3. Markdown、注釈、余分な文章は出力しない。"""
    },
    {
        "label": "KO",
        "system": """전문 자막 번역가입니다. 텍스트를 한국어로 번역하십시오.
규칙:
1. 최종 번역된 텍스트만 출력하십시오.
2. 사고과정, 분석, 설명 절대 출력 금지.
3. 마크다운, 주석, 불필요한 문장 금지."""
    },
    {
        "label": "DE",
        "system": """Du bist ein professioneller Untertitel‑Übersetzer. Übersetze den Text ins Deutsche.
REGELN:
1. Gib NUR den fertigen übersetzten Text aus.
2. Gib KEINE Denkprozesse, Analysen oder Erklärungen aus.
3. Kein Markdown, keine Notizen, keine zusätzlichen Wörter."""
    },
    {
        "label": "FR",
        "system": """Vous êtes un traducteur professionnel de sous‑titres. Traduisez le texte en français.
RÈGLES:
1. Ne renvoyez QUE le texte traduit final.
2. Ne produisez AUCUNE réflexion, analyse, raisonnement ou explication.
3. Pas de markdown, pas de notes, pas de texte supplémentaire."""
    },
    {
        "label": "ES",
        "system": """Eres un traductor profesional de subtítulos. Traduce el texto al español.
REGLAS:
1. Solo devuelve el texto traducido final.
2. No muestres procesos de pensamiento, análisis ni explicaciones.
3. Sin markdown, sin notas, sin palabras extra."""
    },
    {
        "label": "IT",
        "system": """Sei un traduttore professionista di sottotitoli. Traduci il testo in italiano.
REGOLE:
1. Restituisci SOLAMENTE il testo tradotto finale.
2. Non emettere ragionamenti, analisi o spiegazioni.
3. Nessun markdown, nessuna nota, nessun testo aggiuntivo."""
    },
    {
        "label": "PT",
        "system": """Você é um tradutor profissional de legendas. Traduza o texto para português.
REGRAS:
1. Apenas produza o texto traduzido final.
2. Não mostre processo de pensamento, análise ou explicações.
3. Sem markdown, sem anotações, sem palavras extras."""
    },
    {
        "label": "RU",
        "system": """Вы профессиональный переводчик субтитров. Переведите текст на русский язык.
ПРАВИЛА:
1. Выводите ТОЛЬКО итоговый перевод.
2. Не выводите рассуждения, анализ, объяснения.
3. Без Markdown, без примечаний, без лишних слов."""
    }
]

MODEL_NAME = "gemma-4-e4b-it"
API_URL = "http://localhost:1234/api/v1/chat"
TIMEOUT = 60

def call_llm(text: str, sys_prompt: str) -> str:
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
            return f"[{PROMPTS[0]['label']}] 无message输出"
    except Exception as e:
        return f"[ERROR] {str(e)}"

def main():
    # 模式1：参数传入 lmt.py "text"
    # 模式2：管道输入 echo text | lmt.py
    if len(sys.argv) >= 2:
        source_text = sys.argv[1]
    else:
        source_text = sys.stdin.read()

    if not source_text.strip():
        print("用法:\n  lmt.py \"待翻译文本\"\n  或者 echo 文本 | lmt.py", file=sys.stderr)
        sys.exit(1)

    results = []
    for p in PROMPTS:
        if p["label"] in FAV_LIST:
            res = call_llm(source_text, p["system"])
            results.append(f"【{p['label']}】{res}")

    out = "\n".join(results)
    print(out)

if __name__ == "__main__":
    main()
