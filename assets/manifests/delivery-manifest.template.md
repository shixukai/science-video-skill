# 视频审核与交付清单（Delivery Manifest）— `<slug>`

- **清单类型**: `delivery_manifest` (v1)
- **当前生命周期目录**: `review-pending`（待评审） | `release-candidate`（待发布） | `archive`（已发布）
- **状态 (`stage`)**: `pending_review` | `release_candidate` | `archived` | `local_preview`
- **主题对象**: `<concrete everyday object or physical phenomenon>`
- **视频标题**: `<video title <= 30 chars>`
- **制作路线**: `google_flow` | `controlled_3d` | `local_realistic`
- **合集分类**: `<standing Douyin collection title>`
- **交付时间 (UTC)**: `YYYY-MM-DDTHH:MM:SS+00:00`
- **存放路径**: `<archive_root>/review-pending/<slug>`

## 1. 成片与衍生文件（含 SHA-256）

| 角色 | 相对路径 | 规格 | 大小 (MB) | SHA-256（前 16 位） |
| --- | --- | --- | --- | --- |
| 16:9 成品主视频 | `<slug>-zh.mp4` | `1920x1080 @ 30/1` | `0.00` | `<sha256_prefix>` |
| 9:16 竖屏成片 | `<slug>-zh-feed916.mp4` | `1080x1920 @ 30/1` | `0.00` | `<sha256_prefix>` |

## 2. 封面与发布包 (`publish_kit/`)

| 类型 | 相对路径 | 大小 (KB) | SHA-256（前 16 位） |
| --- | --- | --- | --- |
| 封面 (3:4) | `publish_kit/cover_3x4.png` | `0.0` | `<sha256_prefix>` |
| 封面 (4:3) | `publish_kit/cover_4x3.png` | `0.0` | `<sha256_prefix>` |
| 发布文档 | `publish_kit/publish_copy.md` | `0.0` | `<sha256_prefix>` |
| 发布文档 | `publish_kit/publish-manifest.json` | `0.0` | `<sha256_prefix>` |
| 发布文档 | `publish_kit/publish-manifest.md` | `0.0` | `<sha256_prefix>` |

## 3. QA 证据与归档素材统计
- **`qa/` 证据文件数**: `0`
- **`materials/script/`**: `0` 个
- **`materials/captions/`**: `0` 个
- **`materials/records/`**: `0` 个
- **`materials/audio/`**: `0` 个

## 4. 审核门禁状态（实测指标与人工观听分开记录）
- **G1–G5 门禁**: `G5_passed`
- **0–5 s 冷测 (`opening_hook`)**: `passed_cold_review`
- **双环境听音（耳机 + 手机外放）**: `headphones_and_phone_speaker_verified`
- **待确认 / 备注**: 无

## 5. 下一步标准命令
- 审核通过转入待发布：`python -X utf8 scripts/deliver_episode.py approve --slug <slug> --yes`
- 校验完整性：`python -X utf8 scripts/deliver_episode.py inspect --slug <slug> --tier review-pending`
