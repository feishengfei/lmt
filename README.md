# 本地LM‑Studio工具集 (lmt / mtlm / vlm / cstrings_translate)
基于 Gemma 系列模型、适配 LM‑Studio 本地网关的一套命令行工具集，用于翻译、Markdown文档处理、图片视觉解析，全部不走公网，隐私可控。

## 工具清单
|脚本|用途|依赖|
|---|---|---|
|`lmt.py`|短文本字幕多语种翻译，支持管道输入|仅Python标准库|
|`mtlm.py`|批量Markdown文档英译中，保留格式、跳过代码块，输出`*_cn.md`|仅Python标准库|
|`vlm.py`|多模态视觉解析，本地图片 / HTTP图片URL，输出YAML数组（画面描述+OCR文本）|`pillow`|
|`xcstrings_translate.py`|Xcode String Catalog(`Localizable.xcstrings`)本地化批量翻译|`tqdm`|

## lmt.py
本地命令行翻译工具，基于 Gemma 系列模型，适配 Qwen3‑TTS 支持的多语种，适合字幕、歌词、音频流水线自动化。
### 特性
- 复用本地 OpenAI 兼容网关（LM Studio 等），不走公网，隐私可控
- 两种输入方式：命令行参数传入文本 / 管道 stdin 输入
- 内置固定、严格的字幕风格翻译提示词，每个语种使用目标语言下达约束指令，减少模型额外输出
- 预设语种列表：`EN, CN, JA, KO, DE, FR, ES, IT, PT, RU`（Qwen3‑TTS 原生支持）
- 可自由开启/关闭语种：修改 `FAV_LIST` 即可，无需删除提示词模板
- 输出带 `【标签】` 前缀，方便后续脚本解析、对接 TTS 合成

### 前置依赖
1. 本地部署 Gemma 模型（推荐 `gemma‑4‑e4b‑it`），网关提供 LM‑Studio `/api/v1/chat` 接口
2. Python 3.10+，仅标准库，不需要额外 pip 包
3. 网关地址、模型名称、超时配置在脚本内自行核对

### 配置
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

### 使用方法
#### 方式 1：参数直接传文本
```bash
python3 lmt.py "Good morning"
```
#### 方式 2：管道输入（适合串联其他工具，推荐自动化）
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
搭配图片OCR输出做翻译：
```bash
python3 vlm.py cap.png | python3 lmt.py
```

### 提示词策略说明
- 每个语种的 system prompt 使用该语种本身书写规则约束，Gemma 遵从度更高
- 强制规则：只输出译文，禁止思考、解释、Markdown、多余注释
- 温度 `temperature=0.1`，偏向稳定一致的字幕翻译，减少随机变体

### 限制与注意事项
1. 一次性开启全部 10 个语种会串行发起多次请求，长文本耗时明显增加，不需要的语种从 `FAV_LIST` 移除
2. 适合字幕、歌词这类短句；超长专业文档、强事实类翻译容易幻觉
3. 依赖本地大模型服务正常运行，网关断开会返回 `[ERROR]`
4. 输出格式固定带 `【XX】` 标记，后续对接 TTS 时，脚本需要剥离标记再送入合成

---

## mtlm.py
Markdown文档批量英译中工具，专门用于技术文档、README翻译。
### 特性
- 批量接收多个 `.md` / `.markdown` 文件作为参数
- 严格保留全部Markdown语法：标题、列表、链接、表格；**反引号代码块原样跳过不翻译**
- 输出同目录生成 `文件名_cn.md`；目标文件已存在直接跳过，避免重复处理
- 二进制文件检测，自动跳过非文本文件
- 返回LM‑Studio原生推理统计：`input_tokens`、`total_output_tokens`、`tok/s`、`time_to_first_token_seconds`，脚本结束输出全局token汇总
- 纯标准库，无第三方Python依赖

### 配置
```python
MODEL_NAME = "gemma-4-e4b-it"
API_URL = "http://localhost:1234/api/v1/chat"
TIMEOUT = 1200
MAX_OUTPUT_TOKENS = 131072
```

### 使用示例
```bash
# 翻译单个md
python3 mtlm.py demo.md

# 批量多个markdown文件
python3 mtlm.py README.md doc/api.md
```

### 输出说明
- 在源文件同目录生成 `demo_cn.md`
- 控制台打印每个文件字符数、推理性能指标，最后输出批量处理汇总统计表
- 文件不存在、后缀不匹配、二进制、解码失败、接口异常，均会打印警告并跳过当前文件，继续处理剩余文件

---

## vlm.py
Gemma‑4‑E4B‑it多模态视觉解析CLI，支持**本地图片文件 + HTTP/HTTPS网络图片URL**，输出标准化YAML数组。
### 特性
1. 输入支持：本地图片路径 / http(s)图片URL，支持批量传入多个条目
2. URL图片自动下载至系统临时目录，处理完成自动清理临时文件；独立下载超时(15s)，允许3xx重定向；不做磁盘缓存，每次重新下载
3. 使用Pillow(PIL)校验图片合法性，损坏/非图片直接跳过
4. 输出stdout为纯净YAML数组，每个条目包含：
    - `image`：画面简短描述
    - `text`：图片OCR提取全部可见文字，无文字则为空字符串`""`
5. `-v / --verbose` 参数：stderr打印每张图片推理统计、全局token汇总；默认关闭统计，stdout仅输出YAML，方便shell重定向保存
6. 全部报错、警告输出到stderr，不污染输出yaml；单张失败不终止整体流程
7. macOS可集成Automator快速操作：Finder选中图片右键调用，弹窗展示识别结果

### 前置依赖
```bash
pip install pillow
```

### 配置
```python
API_URL = "http://localhost:1234/api/v1/chat"
MODEL_NAME = "gemma-4-e4b-it"
TIMEOUT = 1200          # LLM推理超时
DOWNLOAD_TIMEOUT = 15  # URL图片下载独立超时
CONTEXT_LENGTH = 8192
```

### 使用示例
```bash
# 本地多张图片，输出yaml重定向保存
python3 vlm.py pic1.png screenshot.jpg > result.yaml

# 混合本地文件 + 网络图片URL
python3 vlm.py test.png https://example.org/sample.jpg

# verbose模式，stderr打印性能统计
python3 vlm.py -v pic1.png

# 输出yaml管道交给 lmt.py做翻译
python3 vlm.py pic.png | python3 lmt.py
```

> ⚠️注意：`gemma‑4‑e4b‑it`多模态能力需要LM‑Studio后端使用MLX引擎；GGUF版本不支持图像输入。

### macOS Automator快速操作补充
可制作Finder右键快捷动作，选中一张或多张图片直接调用vlm.py，弹窗展示解析结果；输出过长自动复制剪贴板并使用文本编辑打开。
> 关键点：快速操作接收「文件或文件夹」，shell脚本动作设置**传递输入：作为自变量**。

## 扩展方向
- 新增任务分支：字幕清理、分句、关键词提取、语言检测
- vlm + lmt流水线：图片OCR识别后直接多语种翻译
- 更多Automator快捷动作封装

---

## xcstrings_translate.py
Xcode `Localizable.xcstrings`（String Catalog）批量UI本地化翻译工具。
读取xcstrings JSON，调用本地LM‑Studio接口批量补译多国语；**不会覆盖已经 state=translated 的条目，适合增量迭代**。
遵循 xcstrings 1.3 schema，输出文件Xcode可以直接打开识别。

### 特性
- 源语言使用xcstrings内部`sourceLanguage`(一般为`en`)，源语言不生成localizations，复用key作为原始文本；`en‑GB`/`en‑AU`英语变体可以作为目标语种处理
- 内置多语种提示词：`zh‑Hans`、`zh‑Hant`、`ja`、`ko`、`de`、`fr`、`es`、`it`、`pt‑BR`、`ru`、`en‑GB`、`en‑AU`、`ar`(阿拉伯 RTL)、`sv`(瑞典语)
- 可在脚本内修改`TARGET_LANGS`增减目标语种；新增语种需要同步补充`LANG_PROMPTS`提示词
- 两种输出模式：
  - 默认安静模式：使用 **tqdm** 进度条展示进度、ETA剩余预估，不打印单条翻译详情
    - `-V/--verbose` 详细模式：打印每一条key、目标语言、模型返回译文，不显示进度条
    - `-D/--dry‑run` 干跑模式：仅模拟翻译，**不写入磁盘**，用来预校验结果
    - LLM调用失败标记`[ERROR]`，出错条目直接跳过，不污染xcstrings文件，继续处理剩余key
    - 原地写回原xcstrings文件；建议执行前git提交或手动备份文件

### 前置依赖
```bash
pip install tqdm
```

## 许可
自用工具脚本，按需修改，适配个人字幕 & 文档 & 图像识别工作流。
