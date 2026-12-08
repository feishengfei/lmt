# lmt.py
本地命令行翻译工具，基于 Gemma 系列模型，适配 Qwen3‑TTS 支持的多语种，适合字幕、歌词、音频流水线自动化。

## 特性
- 复用本地 OpenAI 兼容网关（LM Studio 等），不走公网，隐私可控
- 两种输入方式：命令行参数传入文本 / 管道 stdin 输入
- 内置固定、严格的字幕风格翻译提示词，每个语种使用目标语言下达约束指令，减少模型额外输出
- 预设语种列表：`EN, CN, JA, KO, DE, FR, ES, IT, PT, RU`（Qwen3‑TTS 原生支持）
- 可自由开启/关闭语种：修改 `FAV_LIST` 即可，无需删除提示词模板
- 输出带 `【标签】` 前缀，方便后续脚本解析、对接 TTS 合成

## 前置依赖
1. 本地部署 Gemma 模型（推荐 `gemma-4-e4b-it`），网关提供 OpenAI 兼容 `/v1/chat` 接口
2. Python 3.10+，仅标准库，不需要额外 pip 包
3. 网关地址、模型名称、超时配置在脚本内自行核对

## 配置
打开 `lmt.py`，修改这几项匹配你的环境：
```python
MODEL_NAME = "gemma-4-e4b-it"
API_URL = "http://localhost:1234/api/v1/chat"
TIMEOUT = 60
```
按需调整 `FAV_LIST`，例如只保留中英日：
```python
FAV_LIST = ["EN", "CN", "JA"]
```

## 使用方法
### 方式 1：参数直接传文本
```bash
python3 lmt.py "Good morning"
```

### 方式 2：管道输入（适合串联其他工具，推荐自动化）
```bash
echo "Good morning" | python3 lmt.py
```

示例输出：
```
【EN】Good morning
【CN】早上好
【JA】おはようございます
【KO】좋은 아침
【DE】Guten Morgen
【FR】Bonjour
【ES】Buenos días
【IT】Buongiorno
【PT】Bom dia
【RU】Доброе утро
```

### 集成到流水线示例
搭配截图识别（vtool.py）：
```bash
vtool.py --task ocr cap.png | python3 lmt.py
```

## 提示词策略说明
- 每个语种的 system prompt 使用该语种本身书写规则约束，Gemma 遵从度更高
- 强制规则：只输出译文，禁止思考、解释、Markdown、多余注释
- 温度 `temperature=0.1`，偏向稳定一致的字幕翻译，减少随机变体

## 限制与注意事项
1. 一次性开启全部 10 个语种会串行发起多次请求，长文本耗时明显增加，不需要的语种从 `FAV_LIST` 移除
2. 这是轻量模型，适合字幕、歌词这类短句；超长专业文档、强事实类翻译容易幻觉
3. 依赖本地大模型服务正常运行，网关断开会返回 `[ERROR]`
4. 输出格式固定带 `【XX】` 标记，后续对接 TTS 时，脚本需要剥离标记再送入合成

## 扩展方向
- 新增任务分支：字幕清理、分句、关键词提取、语言检测
- 配套视觉版 `vtool.py`：Gemma4V 图片 OCR + 截图字幕翻译
- 增加输出格式选项：纯译文 / JSON 结构化输出，方便程序解析

## 许可
自用工具脚本，按需修改，适配个人字幕 & LRC 编辑器工作流。
