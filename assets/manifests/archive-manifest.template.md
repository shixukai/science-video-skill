# 已发布归档回执清单（Archive Manifest）— `<slug>`

- **清单类型**: `archive_manifest` (v1)
- **剧集标识 (`slug`)**: `YYYYMMDD-topic-slug`
- **归档时间 (UTC)**: `YYYY-MM-DDTHH:MM:SS+00:00`
- **确认依据**: `creator_confirmed` | `authorized_live_check`
- **发布日期**: `YYYY-MM-DD`
- **已确认发布平台**: `douyin, toutiao, xigua, fanqie_novel, xiaohongshu`
- **源目录**: `<archive_root>/release-candidate/<slug>`
- **归档目标目录**: `<archive_root>/archive/<slug>`
- **选题索引同步 (`已制作科普选题索引.md`)**: `updated`

## 搬迁与 SHA-256 回读校验清单

| 相对路径 | 大小 (Bytes) | 搬迁前 SHA-256（前 16 位） | 搬迁后 SHA-256（前 16 位） | 校验 |
| --- | ---: | --- | --- | --- |
| `<slug>-zh.mp4` | `0` | `<sha256_prefix>` | `<sha256_prefix>` | PASS |
