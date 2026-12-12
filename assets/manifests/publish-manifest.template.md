# 发布包清单（Publish-Kit Manifest）— `<slug>`

- **清单类型**: `publish_manifest` (v1)
- **剧集标识 (`slug`)**: `YYYYMMDD-topic-slug`
- **语言版本**: `zh`
- **生成时间 (UTC)**: `YYYY-MM-DDTHH:MM:SS+00:00`

## 1. 平台视频与封面绑定
- **横屏 16:9 主成片（小红书 / YouTube / 归档）**: `<slug>-zh.mp4` ｜ SHA-256: `<sha256_prefix>`
- **竖屏 9:16 信息流版（抖音系一键同步）**: `<slug>-zh-feed916.mp4` ｜ SHA-256: `<sha256_prefix>`
- **封面 (3:4)**: `publish_kit/cover_3x4.png` ｜ SHA-256: `<sha256_prefix>`
- **封面 (4:3)**: `publish_kit/cover_4x3.png` ｜ SHA-256: `<sha256_prefix>`

## 2. 公开文案与防剧透检查
- **发布标题（`<= 30` 字）**　`<video title naming the subject>`
- **标题中要写明的对象**（`title_subject`）　遮住封面和标签，确认标题本身写明了这期讲的对象。
- **文案文件**: `publish_kit/publish_copy.md`
- **前两行防剧透检查**: `true`
- **置顶评论草稿（含互动问题 / 转发金句）**: `<pinned comment draft>`

## 3. 创意复盘标签（Creative Tags）
- `hook.pattern`: `counter_intuitive` ｜ `hook.format`: `inside_reveal` ｜ `narrative_frame`: `everyday_problem_solving`
- `dominant_emotion`: `surprise` ｜ `share_motive`: `helpful_tip` ｜ `trust_cue`: `<first-2s real visual proof>`
- `search_words`: `<everyday search phrase 1>, <everyday search phrase 2>`

## 4. 各平台发前核对清单
- **抖音创作者中心**: 合集=`<collection>` ｜ 必选标签=`科普` ｜ 同步=`抖音, 西瓜视频, 今日头条, 番茄小说` ｜ 禁止下载=`false` ｜ AI 声明=`true`
- **小红书（Agent 协同发布）** ｜ 16:9 横屏主视频 + 4:3 横屏封面 ｜ 状态=`ready_for_agent_submission`
- **YouTube**: `made_for_kids=false` ｜ 状态=`optional`
