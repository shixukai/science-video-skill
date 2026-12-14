# 选题立项清单（Topic Decision Manifest）— `<slug>`

- **清单类型**: `topic_decision` (v1)
- **生成时间 (UTC)**: `YYYY-MM-DDTHH:MM:SS+00:00`
- **决策结果**: `select` | `revise` | `reject` | `user_commissioned`
- **剧集标识 (`slug`)**: `YYYYMMDD-topic-slug`
- **主题对象**: `<concrete everyday object or physical phenomenon>`
- **标题中要写明的对象**（`title_subject`）　写观众熟悉的名称。讲自行车换挡，标题里要有“自行车”。
- **核心问题 / 标题**　`<standalone question naming the subject, clear action and result, <= 30 chars>`
- **频道赛道 (`editorial_lane`)**: `everyday_objects_and_mechanisms` | `heavy_and_precision_engineering` | `observable_scale_or_physical_paradoxes` | `user_commissioned`
- **推荐制作路线**: `google_flow` | `controlled_3d` | `local_realistic`
- **抖音合集分类**: `<standing Douyin collection title>`
- **核心机制关键词**: `<keyword 1>、<keyword 2>`
- **一句话答案与带走收获**: `<what viewers can explain or judge afterward>`

## 自主选题的生活场景与新意核查

- 真实遭遇、来源、原先的猜测、改变一个条件后的对照和看完能做的判断
- 大多数人平常就会遇到的具体现象、频率和独立依据（`daily_reach`）。不能只证明物件常见，或某一群人天天用。
- 工程题也可以靠观众一眼看懂的处境入选。两种依据选一项，另一项留空（`null`）或省略。采用 `engineering_reach` 时，给出 `audience=general_public`、熟悉情境 `familiar_situation`、跟踪主体 `tracked_subject`、静音可见的差异 `visible_difference`、能证明原因的画面 `decisive_frame`，以及独立依据 `source` 和核对位置 `inspected_at`。
- 日常使用或实际运行中的哪一个条件变化会让直觉猜错（`depth_review.everyday_change`）？只在刻意搭的实验里才有疑问的题淘汰。
- 观众原本会怎么猜，看到哪个对照后会改变判断，下次能用在哪？一个原理就能讲清时，保留一条依赖，填写 contrast 的原始结果、改变条件后的结果、来源和位置。多个机制共同作用时，分别写清去掉各自会失去哪项预测。
- 最强的划走理由及仍值得看的依据
- 两种搜法、独立检索渠道、核对日期和访问局限
- 两份独立近似内容的原始链接、已看位置、实际答案、画面证明和未解决的问题
- 分别核实知识、问题、演示和结论是否重复。结论相同的，写清新演示如何区分原来无法判断的两种预测。仅换画风、标题或道具不通过。

## 1. 查重与竞品对照
- **选题索引查重 (`topic_index.py check-duplicate`)**: `unchecked` | `clear` | `possible_overlap` | `remake_commissioned`
- **最强竞品与差异**: `<closest existing work + what remains unexplained>`

## 2. 观众拉力与转发设计
- **生活半径**: `<recurring experience or familiar engineering problem>`
- **三层为什么（Viewer Stake）**: `<feature -> consequence -> everyday stake>`
- **时令/节点**: `none` | `<seasonal or calendar tie-in>`
- **主导情绪**: `awe` | `surprise` | `satisfaction` | `relief_or_usefulness`
- **Aha 画面**: `<the one visual frame that makes the mechanism readable at a glance>`
- **一句话复述**: `<one sentence a viewer would retell>`
- **分享动机与转发原话**: `in_the_know` | `helpful_tip` | `thats_us` | `wow_together` — `<exact message sent with link>`
- **搜索词**: `<everyday search phrase 1>, <everyday search phrase 2>`

## 3. 科学依据、叙事框架与 0–5 s Hook Lab
- **一手依据 (`S1..Sn`)**: `<exact passage/condition/unit & limits>`
- **叙事框架 (`narrative_frame`)**: `everyday_problem_solving` | `verified_historical_incident` | `what_if_counterfactual` | `direct_mechanism_discovery`
- **熟悉格式壳 + 不可预测变量 (`hook.format`)**: `<format id>` — 熟悉壳：`<shell>` / 未知变量：`<variable>`
- **前 2 秒信任线索 (`hook.trust_cue`)**: `<real setting / readable instrument / genuine hardware in first 2 s>`
- **宿主关系 (`host_relation`)**: `standalone` | `part_of_host`
- **Frame 0 与首句**: `<already moving visual>` ｜ `<warm conversational opening line>`
- **~8 s 不剧透观看承诺**: `<concrete non-spoiling promise>`
- 首个可验证的变化（`hook_lab.first_visible_change`）　计划时间、主体、可见变化、还待解释的结果。
- **置顶评论互动引子（不放视频尾部）**: `<one natural question or next-episode teaser>`
