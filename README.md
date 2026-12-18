# 本地LM‑Studio工具集 (lmt / mtlm / vlm / xcstrings_translate)
基于 Gemma 系列模型、适配 LM‑Studio 本地网关的一套命令行工具集，用于翻译、Markdown文档处理、图片视觉解析、Xcode本地化，全部不走公网，隐私可控。

> 统一说明：本套脚本全部使用 LM‑Studio 旧版接口 `http://localhost:1234/api/v1/chat`；**xcstrings_translate.py 例外，使用标准OpenAI兼容接口 `/v1/chat/completions`**。

## 工具清单
|脚本|用途|依赖|
|---|---|---|
|`lmt.py`|短文本字幕多语种翻译，支持管道输入，BCP‑47语言标签|仅Python标准库|
|`mtlm.py`|批量Markdown文档英译中，保留格式、跳过代码块，输出`*_cn.md`|仅Python标准库|
|`vlm.py`|多模态视觉解析，本地图片 / HTTP图片URL，输出YAML数组（画面描述+OCR文本）|`pillow`|
|`xcstrings_translate.py`|Xcode String Catalog(`Localizable.xcstrings`)UI本地化批量翻译|`tqdm`|

---

## lmt.py
本地命令行字幕翻译工具，适配字幕/歌词流水线，**内部全部使用BCP‑47标准语言标签**。

### 特性
- 复用 LM‑Studio `api/v1/chat` 网关，不走公网，隐私可控
- 输入支持：命令行文本参数 / 文件路径 / stdin管道输入
- 参数：
  - `-L / --list`：打印全部支持的BCP‑47标签，打印后直接退出（最高优先级）
  - `-l / --language <tag>`：指定单个BCP‑47目标语言，大小写兼容；覆盖`FAV_LIST`
  - `--json`：输出JSON结构，输出key统一转为大写标签，兼容旧下游解析脚本
- `FAV_LIST`配置项：不使用`‑l`时，以此列表作为翻译目标集合；**必须填写BCP‑47小写标签**
- 自动归一化：自动把各类Unicode软连字符统一转为ASCII减号，复制粘贴标签也尽量兼容
- 输出文本行格式：`【ZH‑HANS】译文`；json输出key为大写标签
- 每个语种使用对应母语撰写的字幕翻译提示词，约束模型只输出译文，禁止思考/Markdown

> ⚠️升级迁移提示：旧版本FAV_LIST使用大写代号如`["EN","CN"]`；新版本全部改为BCP‑47标签，示例`["en","zh‑Hans","ja","ko"]`。输出展示层仍然大写，下游解析脚本无需改动。

### 支持BCP‑47标签
`en`、`zh‑Hans`、`zh‑Hant`、`ja`、`ko`、`de`、`fr`、`es`、`it`、`pt‑BR`、`ru`、`ar`、`sv`、`he`

### 前置依赖
1. LM‑Studio启动模型，网关地址 `http://localhost:1234/api/v1/chat`
2. Python3.10+，纯标准库，无需pip第三方包

### 配置
```python
MODEL_NAME = "gemma-4-e4b-it"
API_URL = "http://localhost:1234/api/v1/chat"
TIMEOUT = 120
FAV_LIST = ["en", "zh‑Hans", "ja"]
```

### 使用示例

```
# 打印全部支持的BCP‑47语言标签
python3 lmt.py -L

# 使用FAV_LIST批量翻译（存量流水线完全兼容）
echo "Good morning" | python3 lmt.py
python3 lmt.py input.txt

# 指定单语言，大小写兼容
python3 lmt.py "Hello world" -l ja
python3 lmt.py "Hello world" -l PT‑BR

# 单语言 + json输出，输出key大写
python3 lmt.py "Hello world" -l zh‑Hans --json
```

### 集成流水线示例

搭配vlm图片OCR结果做翻译：

```
python3 vlm.py cap.png | python3 lmt.py
```

### 限制与注意事项

1. 不携带`‑l`时，串行遍历`FAV_LIST`全部语种；语种越多请求次数越多，耗时变长，不需要的语种从FAV_LIST移除。
2. 适合字幕、短句场景；超长专业文档容易产生幻觉。
3. 输入非法BCP‑47标签直接stderr报错退出，不会调用LLM。
4. 复合标签如`pt‑BR`尽量键盘手打减号，复制粘贴可能引入U+2010软连字符，脚本会自动做修复，但仍优先手动输入。
5. 网关断开返回`[ERROR]`标记。

---

## mtlm.py

Markdown文档批量英译中工具，专门用于技术README文档翻译。

### 特性

- 批量传入多个`.md`/`.markdown`文件参数
- 严格保留Markdown全部语法；**行内`code`与```代码块完全跳过不翻译**
- 输出同目录生成`xxx_cn.md`；目标文件已存在直接跳过，防止重复覆盖
- 二进制文件检测，自动跳过非文本
- 打印LM‑Studio原生推理统计：`input_tokens`、`total_output_tokens`、`tok/s`、`time_to_first_token_seconds`，脚本结束输出全局token汇总
- 纯Python标准库，无第三方依赖

### 配置

```
API_URL = "http://localhost:1234/api/v1/chat"
MODEL_NAME = "gemma-4-e4b-it"
TIMEOUT = 1200
MAX_OUTPUT_TOKENS = 131072
```

### 使用示例

```
# 翻译单个md
python3 mtlm.py demo.md

# 批量多个markdown
python3 mtlm.py README.md doc/api.md
```

### 输出说明

- 源文件同目录输出`demo_cn.md`
- 文件不存在、后缀不匹配、二进制、utf‑8解码失败、接口异常，打印警告并跳过当前文件，继续处理剩余文件。

---

## vlm.py

Gemma‑4‑E4B‑it多模态视觉解析CLI，本地图片 / http图片URL输入，输出标准YAML数组。

### 特性

1. 支持本地图片路径 + http/https网络图片URL，支持批量多个输入
2. URL图片下载到系统临时目录，处理完毕自动清理临时文件；独立下载超时15s，支持3xx重定向；不做磁盘缓存
3. Pillow校验图片合法性，损坏/非图片直接跳过
4. stdout输出纯净YAML数组；字段：
   - `image`：简短画面描述
   - `text`：OCR提取全部可见文本，无文字填`""`
5. `-v / --verbose`：stderr输出每张图片推理统计、全局token汇总；默认关闭，stdout只输出YAML，方便重定向保存
6. 全部报错输出stderr，不污染YAML输出；单张失败不终止整体流程
7. 可封装macOS Automator Finder右键快速操作

### 前置依赖

```
pip install pillow
```

### 配置

```
API_URL = "http://localhost:1234/api/v1/chat"
MODEL_NAME = "gemma-4-e4b-it"
TIMEOUT = 1200          # LLM推理超时
DOWNLOAD_TIMEOUT = 15  # URL图片下载独立超时
CONTEXT_LENGTH = 8192
```

### 使用示例

```
# 多张本地图片，输出yaml重定向保存
python3 vlm.py pic1.png screenshot.jpg > result.yaml

# 混合本地文件 + 网络图片
python3 vlm.py test.png https://example.org/sample.jpg

# verbose模式打印性能统计（输出到stderr）
python3 vlm.py -v pic1.png

# 管道交给 lmt.py翻译OCR文本
python3 vlm.py pic.png | python3 lmt.py
```

> 
> ⚠️注意：`gemma‑4‑e4b‑it`多模态能力需要LM‑Studio后端MLX引擎；普通GGUF版本不支持图像输入。

### macOS Automator补充

可制作Finder右键快速操作，选中多张图片调用vlm.py；输出过长自动复制剪贴板并使用文本编辑打开。

> 
> 设置要点：快速操作接收「文件或文件夹」，shell脚本动作设置**传递输入：作为自变量**。

---

## xcstrings_translate.py

Xcode `Localizable.xcstrings`（String Catalog）批量UI本地化翻译工具。

> 
> ⚠️本脚本使用标准OpenAI兼容端点：`http://localhost:1234/v1/chat/completions`，**和另外三个脚本接口路径不一样**。

### 特性

- 读取xcstrings 1.3 schema JSON；源语言`sourceLanguage`(一般`en`)，源语言不写入localizations，复用key文本；英语变体`en‑GB`/`en‑AU`可作为目标语种翻译
- 内置语种BCP‑47标签：`zh‑Hans`、`zh‑Hant`、`ja`、`ko`、`de`、`fr`、`es`、`it`、`pt‑BR`、`ru`、`en‑GB`、`en‑AU`、`ar`(RTL阿拉伯)、`sv`(瑞典语)、`he`(RTL希伯来语)
- 修改`TARGET_LANGS`增减翻译目标；新增语种必须同步补充`LANG_PROMPTS`提示词
- 命令行参数：
  - `-D / --dry‑run`：干跑模拟，**不写入磁盘**，优先使用做预校验
  - `-V / --verbose`：打印每一条key、目标语言、译文，不显示进度条；默认关闭使用`tqdm`进度条+ETA预估剩余时间
- 策略：**不会覆盖已经标记`state:"translated"`的条目，适合增量迭代**；LLM错误标记`[ERROR]`，跳过该条目，不污染xcstrings
- 原地写回原xcstrings文件，Xcode直接识别；**建议运行前git提交或手动备份文件**

### 前置依赖

```
pip install tqdm
```

### 配置

```
MODEL_NAME = "gemma-4-e4b-it"
API_URL = "http://localhost:1234/v1/chat/completions"
TIMEOUT = 120
TARGET_LANGS = [
    "zh‑Hans",
    "zh‑Hant",
    "ja",
    "ko",
    "de",
    "fr",
    "es",
    "it",
    "pt‑BR",
    "ru",
    "en‑GB",
    "en‑AU",
    "ar",
    "sv",
    "he",
]
```

### 使用示例

```
# 干跑，只打印，不写入磁盘（强烈建议首次运行必用）
python3 xcstrings_translate.py ./Localizable.xcstrings -D

# 干跑+verbose逐条看输出
python3 xcstrings_translate.py ./Localizable.xcstrings -D -V

# 正式执行，原地写回文件，tqdm进度条
python3 xcstrings_translate.py ./Localizable.xcstrings
```

### Xcode工程侧注意

1. 脚本仅修改xcstrings JSON；需要在Xcode项目设置的本地化列表中手动添加对应语种，String Catalog UI才会出现该语言列。
2. `ar`阿拉伯、`he`希伯来为RTL从右向左语言，Xcode会自动处理布局方向。
3. 当前版本仅处理顶层`strings`下key，**暂不支持复数variations、设备变体节点**。
4. LLM翻译建议人工抽检校对，尤其小语种。

---

## 扩展方向

- 字幕清理、分句、语种检测小工具
- xcstrings辅助脚本：导出未翻译key清单、批量清空指定语种翻译
- 更多macOS Automator快捷动作封装

## 许可

自用工具脚本，按需修改，适配个人字幕 & 文档 & 图像识别 & iOS/macOS本地化工作流。
