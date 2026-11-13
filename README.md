# video-recreation

从本地视频或分享链接出发，提取关键帧、拆解镜头与动作，编写完整提示词，并按需求完成视频复刻、局部重做或重剪。

**获取参考 → 看图与声音复核 → 动作时间线 → 提示词与制作 → 对照验收**

融合后的版本可选接入 [rea-video](https://github.com/JuneYaooo/rea-video)，深化制作来源、字幕／贴纸、画中画、素材与声音分析；同时保留下载、舞蹈提取、运镜选择、生成续跑和媒体验收流程。

[操作手册](usage_guide.md) · [技能入口](SKILL.md) · [rea-video 桥接](references/analysis-bridge.md) · [测试说明](tests/README.md) · [第三方来源](THIRD_PARTY_NOTICES.md)

## 能做什么

| 需求 | 执行内容 | 按需交付 |
|---|---|---|
| 拆解视频、反推提示词 | 浏览全片、关键动作密集抽帧、镜头与声音复核 | 关键帧、时间线、完整中英文提示词 |
| 分析制作方式 | 可选 rea-video 分析，区分机器候选、看图证据与未定结论 | JSON、Markdown、HTML 复核报告 |
| 完整复刻 | 角色与场景约束、关键帧生成、动作生成、合成与对照验收 | 成片、实际使用的提示词、素材与回执 |
| 舞蹈提取或换角色 | 拆动作顺序、手势、表情、重心、候选节拍与原运镜 | 动作表、关键帧、提示词或复刻成片 |
| 修改运镜或指定转场 | 区分人物动作与相机运动，记录可改与保留范围 | 镜头计划、替换片段与接缝检查 |
| 已有视频重剪、配乐、字幕 | 优先编辑已有素材，落实音轨和时间轴策略 | 编辑后的成片及处理记录 |

只要求分析、关键帧或提示词时，执行到对应交付阶段。需要生成时，沿用本次已指定、同任务已确认或明确设为长期默认的模型与渠道，只补充缺失信息；凭据从已有安全配置读取。

## 直接这样用

安装或加载完整技能后，附上视频或提供可访问的链接，再发送以下任一需求。

### 提取关键帧与完整提示词

```text
$video-recreation
分析附件视频，给出原片关键帧、全片和逐镜的完整中英文视频提示词。
保留全部故事、动作次序、人物、服装与运镜，按原时间线标注关键变化。
每份提示词都完整、自包含；这次只交付关键帧和提示词。
```

### 完整复刻

```text
$video-recreation
复刻附件视频，保留完整故事、人物设定、动作、运镜和原音轨。
沿用已确认的生图与视频生成配置，先验证困难镜头，再完成合成和对照检查。
交付成片、实际使用的完整提示词、关键帧和验收记录。
```

### 下载链接并提取舞蹈

```text
$video-recreation
提取我提供链接里的舞蹈，先获取并验证视频，再分析动作、手势、表情、重心、节拍和原运镜。
这次只要关键帧、动作表与完整提示词。
```

### 局部改运镜

```text
$video-recreation
复刻附件视频，保留人物、服装、故事和音乐。
第2镜改成从正面缓慢推近，人物继续原动作；其他镜头沿用原片。
可以给我相关镜头卡，也可以根据我补充的描述调整镜头计划。
```

运镜支持沿用原片、局部修改和按想法重设计。内置 **15 张原创镜头卡** 与 **82 条 Seedance 社区案例元数据**，用于查找表达方式；实际生成能力按所选渠道核对。详见 [运镜选择与对话](references/camera-direction.md) 和 [模型与渠道选择](references/model-selection.md)。

## rea-video 融合了什么

rea-video 是可选分析依赖，需独立安装；已有 `breakdown.json` 也可直接导入。视频复刻的制作、回执与验收仍由本技能组织，普通重剪无需启用全部分析。

| 分析结果 | 融合版的处理方式 |
|---|---|
| 实拍、AI、3D 等来源分类 | 保留机器分数与画面复核意见；分歧保留为未定，镜头时长占比不当作来源置信度 |
| 字幕、贴纸、画中画候选 | 对照画面，区分场景文字与后期层；支持排除 OCR 误报并保留依据 |
| 人声、配乐、音效与分离轨 | 分别记录检测、试听和声源判断；未试听保持 `not_checked` |
| 镜头与生成计划 | 继续细分镜内动作阶段；镜头数、动作阶段数与生成任务数分别规划 |
| 复核与交付报告 | 复核绑定输入快照；JSON、Markdown 与 HTML 从同一记录导出 |

在仓库根目录执行，`reference.mp4` 为待分析的本地视频：

```bash
# 检查本地分析依赖
python3 scripts/rea_bridge.py doctor

# 完整解码后拆解，输出到新的工作目录
python3 scripts/rea_bridge.py analyze reference.mp4 --out work/analysis-v1

# 复制模板，在实际看图／试听后填写证据、动作阶段与复核意见
cp work/analysis-v1/review_template.json work/review.json

# 用填写后的复核记录生成一致的报告
python3 scripts/rea_bridge.py import work/analysis-v1/raw/breakdown.json \
  --review work/review.json --out work/review-v1
```

输出包括 `analysis.json`、`review_template.json`、`report.md` 和 `report.html`。导入已有拆解不需要 rea-video 可执行文件，但不会自动重新解码原视频；原始证据图与音频需保留，导入不会复制这些媒体。

默认关闭外部视觉模型调用和音轨分离。`--vlm` 仅在已确认服务与素材上传范围内启用；`--stems` 按需开启。首次本地分析也可能需要下载 OCR／人脸等模型，具体依赖、复核字段、失败状态及缓存配置见 [分析桥接说明](references/analysis-bridge.md)。

## 动作、故事与提示词

- **故事完整。** 先把完整情节映射到镜头，核对动机、因果、情绪转折和结尾；紧凑靠减少空等与重复，不为固定秒数删掉关键情节。
- **动作可追溯。** 记录起止姿态、左右手／脚、重心、遮挡、道具位置和交接。相机运动与人物运动分别描述。
- **提示词完整。** 默认交付中英文独立版本，逐镜展开人物、画风、场景与动作条件；实际生成请求与交付提示词分别留存。
- **验收分项。** 技术解码、人物、动作、故事、修改范围和音频分别检查；核心动作失败不能以文件成功生成代替验收。

视频提示词采用以下结构，内容依镜头与用户要求填写：

```text
人物 → 画风 → 画面 → 场景 → 道具 → 开场状态 → 机位
→ 分秒时间轴 → 结束状态 → 固定条件 → 禁止 → 台词 → 音频
```

新交付文件使用英文 ASCII 名称，中英文提示词用 `_zh`、`_en` 区分。关键帧提取、关键帧生成和实际生成成片分别标注，反推方案不声称是原作者的原始提示词、模型或 seed。

## 安装与运行环境

### Codex

首次使用 Git 安装到个人技能目录：

```bash
git clone https://github.com/beisedebug/video-recreation.git \
  "${CODEX_HOME:-$HOME/.codex}/skills/video-recreation"
```

也可下载 ZIP，将完整目录放入个人技能目录，再使用 `$video-recreation`。已有安装时更新技能文件并保留本机的 `runtime.local.json`；只粘贴 `SKILL.md` 会缺少脚本和引用文档。

通过 Git 安装的副本，可在该目录执行 `git pull --ff-only` 更新；存在本地修改时先检查差异，不覆盖自己的改动。

### Muse 网页／桌面

将完整技能包作为附件提供给 Muse，并发送：

> 请加载附件中的 video-recreation，先读取 SKILL.md 和 references/muse.md，检查当前工具与媒体依赖，再按我的参考视频和交付要求执行。需要生成时沿用已确认的模型与渠道，只补问缺失项。

### Muse Code

在已安装 Muse Code 的环境，针对本地完整目录执行：

```bash
muse skills validate ./video-recreation
muse skills install ./video-recreation --scope user
muse skills inspect video-recreation
```

上述命令用于 Muse Code，网页端按附件流程加载。宿主工具、媒体路径和附件导出能力需要实际确认；详见 [Muse 适配](references/muse.md) 和 [官方技能文档](https://dev.meta.ai/docs/muse-code/extending)。

### 按功能准备依赖

| 功能 | 依赖 |
|---|---|
| 本地媒体探测、解码与合成 | Python 3.9+、FFmpeg；渲染需 libx264，带音轨时需 AAC 编码器 |
| 联系表 | 另需 Pillow |
| 下载／导入完整验证 | 另需 ffprobe；普通站点下载另需 yt-dlp |
| 节拍与画面变化量诊断 | 另需 NumPy、ffprobe |
| rea-video 自动拆解 | 独立安装的 rea-video、FFmpeg、ffprobe 及其实际分析依赖 |
| 图片／动作生成 | 当前宿主或用户已选模型与渠道的实际调用能力 |

```bash
python3 scripts/check_environment.py --host codex --workspace .
```

环境检查不联网、不安装依赖、不读取凭据。它报告本地依赖状态，生成服务、登录和模型能力需另外核对。复用已有 Python 环境即可，不必为每项功能重复安装工具。

非默认工具路径和已有模型缓存可通过环境变量或本机 `runtime.local.json` 设置，详见 [本地工具路径](references/analysis-bridge.md#本地工具路径)。该配置只影响当前进程及子进程，已加入 `.gitignore`，不随仓库分发。

## 验证状态

2026-11-12，融合后的仓库通过 **46 项离线测试**：

| 测试组 | 数量 | 覆盖内容 |
|---|---:|---|
| rea-video 桥接 | 12 | 来源争议、复核快照、OCR 更正、动作边界、音频状态、防覆盖与报告一致性 |
| 下载与导入 | 18 | 模拟远端结果、本地导入、路径边界、Cookie 策略与真实解码 |
| 舞蹈诊断 | 13 | 已知 BPM、无节拍输入、静止／运动视频、采样归一化与错误输入 |
| 视频时长序列化 | 3 | 整数秒、分数秒及无效时长，HTTP 传输由测试拦截 |

```bash
python3 -B -m unittest discover -s tests -v
```

测试依赖和运行方式见 [测试说明](tests/README.md)。缺依赖时的跳过不算通过；这些测试不联网、不上传参考素材、不调用付费生成服务。本地视频的完整解码、拆解和既有结果导入也已实测。

历史 Muse 网页测试完成过 5 秒片段的生成、合成原音乐与下载，但舞蹈动作复刻验收未通过；Muse Code 安装命令尚未实测。详见 [历史测试记录](usage_guide.md#10-这次-muse-测试验证了什么)。模型比较和案例索引保留资料日期与来源，实际可用能力随本次渠道核对。

## 文档导航

| 文档 | 内容 |
|---|---|
| [操作手册](usage_guide.md) | 从参考视频到关键帧、提示词和成片的操作步骤 |
| [参考视频下载](references/source-download.md) | 本地／链接入口、下载策略、来源记录与失败恢复 |
| [分析桥接](references/analysis-bridge.md) | rea-video 调用、复核、统一报告与本机配置 |
| [舞蹈分析](references/dance-analysis.md) | 动作、手势、表情、重心、候选节拍与运镜证据 |
| [运镜选择](references/camera-direction.md) | 镜头卡、自然语言想法与保留／修改范围 |
| [生成与续跑](references/generation.md) | 模型与渠道选择、任务回执、失败恢复与防重提交 |
| [制作与验收](references/production.md) | 故事与连续性、转场机制、重剪及逐项检查 |
| [数据与命令](references/schema.md) | 时间线、提示词结构、项目记录和媒体脚本 |

## 致谢与来源

感谢以下作者与项目的开放分享，使本项目能够把镜头参考、视频获取、舞蹈分析与制作拆解连接起来：

- **[JuneYaooo/rea-video](https://github.com/JuneYaooo/rea-video)**：感谢制作来源、后期层与声音拆解的思路和工具。本项目通过可选桥接调用独立安装的 rea-video，并增加复核、动作时间线与统一报告；不随包复制其引擎或模型。
- **[FizzEat / 王大锤](https://github.com/FizzEat/seedance-prompts-zh)**：感谢 Seedance 中文标题、镜头分类和案例整理。本项目使用其中 82 条案例元数据，保留原作者、原帖链接和第三方复测说明；整理内容遵循 CC BY 4.0。
- **[Nuos/awesome-seedance](https://github.com/Nuos/awesome-seedance)**、其上游 **[LearnPrompt/awesome-seedance](https://github.com/LearnPrompt/awesome-seedance)** 与 **[GoodCase.ai](https://goodcase.ai)**：感谢案例整理与复测资料，也感谢 Carl（卡尔的AI沃茨）及每一位原帖创作者。
- **[向阳乔木（joeseesun）](https://github.com/joeseesun/qiaomu-download)**：感谢 qiaomu-download 的视频下载与适配能力。随包保留 MIT 版权和许可证，[来源记录](vendor/qiaomu-download/ORIGIN.md)列明版本、原始文件摘要及本地修改。
- **《舞蹈提取 Skill 包》的作者与分享者**：感谢逐秒动作、手势、表情、体态、节拍和运镜分析的方法参考。附件未提供明确的包作者署名，因此不推测其身份；原始附件不随仓库发布。
- 感谢 X 好友 [AI art gallery](https://x.com/sandmrk) 提供的舞蹈解析思路和素材。

同时感谢 [yt-dlp](https://github.com/yt-dlp/yt-dlp)、[FFmpeg](https://ffmpeg.org/) 等基础工具，以及视频号可选后端 [ltaoo/wx_channels_download](https://github.com/ltaoo/wx_channels_download)。这些外部项目遵循各自许可证。

各来源的使用范围与许可见 [第三方来源说明](THIRD_PARTY_NOTICES.md)。
