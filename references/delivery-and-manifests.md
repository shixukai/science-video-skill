# Delivery and manifests

## 1. Scope

Use `scripts/deliver_episode.py` for managed bundles. Match the [commissioned deliverables](production-checkpoints.md#delivery-package-and-publication-receipts). A local video commission ends at G5. Staging is separate from publication. For a finished file outside the managed workflow, use the [publishing companion](../skills/science-video-publishing/SKILL.src.md).

## 2. Destination and authorization

For an existing finished file accepted by the creator under [direct release](../skills/science-video-publishing/SKILL.src.md), use `stage --target release-candidate --direct-release --creator-acceptance "<acceptance and authorization evidence>" --title "<final title>"` with the actual media and destination. If the topic label differs from the name in the title, supply that name via `--title-subject`. Preview with `--dry-run` before the authorized `--yes` transfer. The delivery pair records `direct_release: true`, `creator_acceptance` and `qa_summary.gate_status=creator_accepted_direct`. Optional episode packets are historical records only. This path skips production checks and makes no G5 claim. Title, file, hash, inventory, index and publication confirmation checks still apply. Keep scheduled releases in the candidate tier. After confirmation, include only confirmed platforms, e.g. `--platforms bilibili --work-id bilibili=<BV-id>`.

The following production receipt requirements apply to managed episodes, including managed staging straight to the candidate tier.

1. Share the reviewed exports and a concise account of checks and remaining limits using the host's supported file links or previews. Honor a valid destination decision from the conversation. Without transfer authority, keep the work local. If a destination choice is needed, use the available question interface and offer only eligible destinations. A preselection or silence grants nothing.
2. Pass `--yes` only for the authorized operation, version and destination. Without it, a managed write returns `confirmation_required` with exit code 2. `--dry-run` previews a plan and `stage --local-only --local-out-dir <parent>` writes a local bundle. Neither option authorizes a later transfer. Stage into `review-pending` for review, or into `release-candidate` after creator approval and successful G5 checks. Use `approve` to promote a staged review. Archive only a confirmed publication with permission to transfer.
3. **Do not publish a managed review draft.** `--source review-pending --allow-skip-review --yes` is an archive-only exception for an already published version, not an upload or QA waiver. Require explicit approval for that source and move, successful current G5 evidence and verified files. Record only confirmed platforms. Use `--confirmation-basis creator_confirmed` for the creator's confirmation or `--confirmation-basis authorized_live_check` for separate, independently authorized live evidence. Submission does not authorize polling.
4. **Bind the actual release files:** Run `python -X utf8 scripts/check_episode.py <episode.json> --stage G5 --report <qa-dir>/<new-file>.json`. Stage with `--qa-dir` and one `--episode-json` per `--master`, paired in argument order with distinct filenames. A packet path, packet SHA-256 or master SHA-256 cannot serve two versions; renaming a copy does not create an independent review. Direct `release-candidate` staging, `approve`, `archive` and `inspect` of either released tier require the latest G5, `delivery` or `publish_ready` receipt for each exact packet to report `local_checks_pass`, exit 0, no errors, current rule hashes, and the packet’s `qa.reviewed_sha256.video` matching the actual master. The first pair supplies the publish kit. Bind every supplied cover by ratio to that episode’s reviewed export SHA-256; use only palette receipts for those exact bytes. Conflicting current receipts require a new review; absent covers remain pending. For every ready voice, including human and accepted reuse, bind the actual narration audio and current script to its final-QA `voice_sources` receipt. Synthetic generation also binds its applicable mastering, segment, concatenation and cloud evidence. Verify every included item before and after copying. Optional materials can stay omitted; they cannot travel as untracked files. A packaged child record must retain its authenticated parent linkage. Preserve the unique mapping from source-relative paths to tracked package entries even if files are flattened. Use the source filesystem's actual file identity and preserve the destination spelling; merge differently cased references only when the source filesystem proves they identify the one file and the hashes agree. Do not match by basename or conflate distinct files. Only a [previously accepted script and narration pair](voice-reference.md#run-records-and-audio-binding) qualifies as reuse. This is local verification, not human review or publishing permission.
   Select the current packet explicitly with `--episode-json`. Give `--records-dir` a separate directory containing only shareable JSON and Markdown supplements. Keep feedback source indexes and inherited review packets in their private workspaces. Never select them through another input role, a link or a renamed copy. Stage screens the selected files before copying. Inspection, approval and archival check the packaged records again without following original paths. Restage a contaminated historical bundle from clean inputs. A voice or palette exception cannot authorize private records. Review free text and other materials for confidentiality before handoff.
5. **Missing or stale evidence:** Local and review-pending packages may be `unverified` or `blocked`. Rerun checks and restage before promotion. `--gate-status` only asserts the computed value. Staging checks it on the inputs (including `--dry-run`) and again on the copied files. Neither `--force` (explicit voice/palette exceptions only) nor `--allow-skip-review` waives file or receipt checks. Reject structurally invalid QA JSON before packaging or promotion, including duplicate keys at any depth and non-finite numbers. A valid receipt reporting a failed check is not malformed; review-pending may still hold it without claiming approval.
6. **Scope creator exceptions to this version:** Only after specific creator authorization, use `--force` on direct release staging or promotion from review. The delivery manifest records only the required light palette/receipt or voice/packet scopes in `qa_summary.creator_override`, bound to the slug and hashed video, cover, QA and material records. A dry run or pending stage grants nothing. Only a draft that passes every other check may carry `qa_summary.pending_override`. Promotion requires the same input hashes and the exact authorized scopes. Restage a blocked historical draft if this binding is absent. For local edits, stage reruns the current G5 check against live evidence before copying and saves only a `local_source_sha256` binding for each affected master. Keep private evidence at source. Missing or invalid sources block staging even with `--force`. Restage historical local edits without this binding from verified sources. Inspection and archival recheck the exact exception and fresh G5 evidence, not a blanket flag. Changed files or missing authorization require restaging and renewed approval. This is a local audit record, not a signature.
7. **Keep handoff files in sync:** Validate and copy the same tracked payload inventory. Reject untracked payloads regardless of extension, excluding only defined bookkeeping and system metadata. Reject conflicting destination paths, including case-only aliases between different files. Promotion refreshes both publish manifests and their tracked sizes and hashes before exposing the destination. Xiaohongshu remains `needs_4_3_cover` without a 4:3 cover; `ready_for_agent_submission` is not permission to publish. Archive transfer rows marked `regenerated` record the final destination digest after manifest updates. Write and verify the complete archive manifest pair before exposing a new archive directory. Inspect checks each transferred file's final bytes and both canonical Markdown manifests against their JSON. A known failed transaction must not leave an incomplete official bundle or require `--replace` to retry.

   For `stage`, pin the original destination identity or absence before copying, build and verify in a private sibling, and publish with an atomic no-replace rename. Never substitute an existence check and an overwrite-capable rename on unsupported storage. A newly occupied destination is a conflict, even if empty; `--replace` only authorizes the original confirmed target. Stage and verify index updates privately under the existing index lock; on observed failure, undo only this operation’s changes and retain conflicts for recovery. Once an ordinary index failure is fixed, retry the same command without adding `--replace`.
   Verify the actual source identities, bytes and hashes across approval or archive, not only its filenames. Isolate the original directory reversibly before commit. Report retained recovery paths; do not automatically delete these copies, because unrelated writers may still hold open files. Each retained copy takes space until separately reviewed and authorized for cleanup; approval followed by archiving normally retains two recovery copies. The topic-index lock only coordinates cooperating writers, and failure recovery is not a multi-host or power-loss guarantee.

## 3. Standardized three-tier storage directory layout

Delivery, stored-video verification, inventory and duplicate checks use the same directories. A CLI `--archive-root` or, next, `SCIENCE_VIDEO_ARCHIVE_ROOT` selects the default three subdirectories under that root. Otherwise use `--config` or the gitignored `config/video-storage.local.json`: `archive_root` holds the index, and optional absolute `review_dir`, `release_candidate_dir` and `archive_dir` override individual tiers. Never hardcode private paths.

```text
<archive_root>/
├── review-pending/                  # 待评审：pending review, including explicitly blocked or unverified drafts
│   └── <YYYYMMDD-topic-slug>/
├── release-candidate/               # 待发布：创作者已放行，等待多平台发布
│   └── <YYYYMMDD-topic-slug>/
├── archive/                         # 已发布：发布已确认并完成 SHA-256 核验归档
│   └── <YYYYMMDD-topic-slug>/
└── 已制作科普选题索引.md             # 跨三层目录统一同步的选题索引与防重总表
```

### Standard per-episode folder tree

Every standardized episode folder `<YYYYMMDD-topic-slug>/` uses the exact same internal structure across all three tiers so moving between tiers preserves every relative path and SHA-256 reference:

```text
<YYYYMMDD-topic-slug>/
├── <slug>-zh.mp4                    # 16:9 横屏成品主视频（小红书 / YouTube / 归档母版）
├── <slug>-zh-feed916.mp4            # 9:16 竖屏信息流版（抖音系一键同步；如已生成）
├── <slug>-zh-textless.mp4           # 16:9 无字幕母版（可选）
├── delivery-manifest.json           # 【标准清单 #2】审核交付清单（机读 JSON，含全文件 SHA-256）
├── delivery-manifest.md             # 【标准清单 #2】审核交付清单（人读 Markdown）
├── archive-manifest.json            # 【标准清单 #4】归档回执清单（仅 archive/ 层生成）
├── archive-manifest.md              # 【标准清单 #4】归档回执清单（仅 archive/ 层生成）
├── publish_kit/                     # 发布直用包
│   ├── cover_3x4.png                # 3:4 竖版封面（抖音 / 头条）
│   ├── cover_4x3.png                # 4:3 横版封面（小红书）
│   ├── publish_copy.md              # 如已提供，保留实际文案文件名
│   ├── publish-manifest.json        # 【标准清单 #3】发布包清单（机读 JSON）
│   └── publish-manifest.md          # 【标准清单 #3】发布包清单（人读 Markdown）
├── qa/                              # QA 实测与审核证据
│   ├── opening-review.json          # 0–5 s 冷测与 opening_hook 报告
│   ├── beat-board.png / frames/     # 视觉评审图板 / 关键帧抽检
│   └── ...                          # audit-blend / google_flow_audit / retention_timeline 报告
└── materials/                       # 过程可追溯归档素材（不污染根目录）
    ├── script/                      # topic-decision.json + topic-decision.md【标准清单 #1】+ 脚本
    ├── captions/                    # 正式 .srt / .ass 字幕
    ├── records/                     # episode.json / topic-anchor.json / 门禁回执
    └── audio/                       # 可选：成片旁白母带 / 混音轨
```

### Folder ownership & anti-corruption rules

| Directory | Sole write owner | Allowed transition | Forbidden action |
| --- | --- | --- | --- |
| `review-pending/<slug>/` | `scripts/deliver_episode.py stage --target review-pending --yes` | Promoted via `approve` or refreshed via `stage --replace` | Manual copy/drag without manifests; publishing directly from a managed review package |
| `release-candidate/<slug>/` | `scripts/deliver_episode.py approve --yes` (or `stage --target release-candidate --yes`) | Archived via `archive` after publication confirmation | Deleting the source by hand or automatically removing recovery copies |
| `archive/<slug>/` | `scripts/deliver_episode.py archive --yes` | Read-only long-term archive (verified via `inspect`) | Silent overwrites or ad-hoc editing of archived media |
| `已制作科普选题索引.md` | `scripts/topic_index.py` (invoked automatically by `deliver_episode.py`) | Atomic locked upsert across 4 status tables | Unsynchronized manual status drift |

- **Legacy compatibility:** `scripts/video_storage.py` can verify a supplied flat video (`<tier>/<video.mp4>`). `scripts/topic_index.py` reads index rows and scans episode folders, not loose videos. Check unindexed loose files separately before ruling out duplicates. Never auto-relocate legacy NAS content without explicit user instruction.
- **No stray top-level media:** Only declared final masters, `-feed916`, and `-textless` files belong at `<slug>/` root. Drafts, intermediates, and raw clips stay in local workspaces; `inspect` flags any untracked top-level video file.

## 4. Four standardized manifest artifacts (dual `.json` + `.md`)

Every manifest type is emitted in **both** machine-readable `.json` (`schema_version: 1`, `manifest_type`) and creator-readable `.md` formats. Never emit only one format or improvise ad-hoc field names.

| # | Manifest type | Standard filenames | Stage & location | Canonical templates | Primary contents |
| --- | --- | --- | --- | --- | --- |
| **1** | **选题立项清单 (`topic_decision`)** | `topic-decision.json` + `topic-decision.md` | Topic selection sign-off → copied into `materials/script/` at staging | [topic-decision.template.json](../assets/manifests/topic-decision.template.json), [topic-decision.template.md](../assets/manifests/topic-decision.template.md) | `topic`, `title`, optional `mechanisms`, `duplicate_check` |
| **2** | **审核交付清单 (`delivery_manifest`)** | `delivery-manifest.json` + `delivery-manifest.md` | Post-G5 staging → `<tier>/<slug>/` root (updated on `approve` & `archive`) | [delivery-manifest.template.json](../assets/manifests/delivery-manifest.template.json), [delivery-manifest.template.md](../assets/manifests/delivery-manifest.template.md) | Lifecycle `tier` / `stage`, `staged_at_utc`, `approved_at_utc`, video specs (`ffprobe`) & SHA-256 for masters / `-feed916` / `-textless`, `publish_kit` inventory, `qa_files` & `materials` counts, separate automated vs human G1–G5 QA status, next CLI actions |
| **3** | **发布包清单 (`publish_manifest`)** | `publish_kit/publish-manifest.json` + `publish_kit/publish-manifest.md` | Post-G5 staging → `<tier>/<slug>/publish_kit/` | [publish-manifest.template.json](../assets/manifests/publish-manifest.template.json), [publish-manifest.template.md](../assets/manifests/publish-manifest.template.md) | Platform-to-video bindings (16:9 master vs 9:16 feed) with SHA-256, cover ratio bindings (`3:4` / `4:3`), title (`<= 30`), non-spoiling lines 1–2 check, `pinned_comment`, creative tags (`hook.pattern`, `hook.format`, `narrative_frame`, `dominant_emotion`, `share_motive`, `trust_cue`, `search_words`), Douyin collection & cross-post toggles, Xiaohongshu & YouTube checklists |
| **4** | **归档回执清单 (`archive_manifest`)** | `archive-manifest.json` + `archive-manifest.md` | Post-publication archival → `archive/<slug>/` root | [archive-manifest.template.json](../assets/manifests/archive-manifest.template.json), [archive-manifest.template.md](../assets/manifests/archive-manifest.template.md) | `archived_at_utc`, `confirmation_basis`, `published_date`, `published_platforms`, optional creator-supplied G7 `work_ids`, `source_dir` → `destination_dir`, full per-file source vs destination read-back SHA-256 table, `已制作科普选题索引.md` sync receipt |

**Public copy in Manifest #3.** Use the reviewed `stage --title`, otherwise the first episode packet's `title` (the platform preview field), then its `topic.current.title` if the top-level title is absent or blank. Only `--local-only` may fall back to the topic decision's working label. Blocked or unverified review drafts may lack a title; a cleared handoff cannot. An override does not update the signed packet or grant approval. Before uploading, verify the exact final title and version against the approved platform preview.

Only `--publish-copy` supplies a tracked `public_copy.copy_file`; without it the value is `null`. Packaging does not read for spoilers: `lines_1_2_non_spoiling` stays `null` even with a file. Verify the actual opening lines and record the result in the existing release handoff outside the sealed package before publication. A historical automatic `true` is not evidence: inspection leaves the original pair intact; the next verified transfer clears that default and any absent-file placeholder.

## 5. Standard CLI workflow (`scripts/deliver_episode.py`)

Run all storage queries, manifest generation, staging, promotion, archival, and integrity audits through one CLI:

    # 1. Inspect resolved 3-tier folders and topic index counts (read-only)
    python -X utf8 scripts/deliver_episode.py status

    # 2. Emit Manifest #1 (Topic Decision Manifest .json + .md)
    python -X utf8 scripts/deliver_episode.py topic-manifest --slug <slug> --out-dir <episode-dir> --input-json <topic-input.json>

    # 3. Preview the staging plan without moving files
    python -X utf8 scripts/deliver_episode.py stage --slug <slug> --target review-pending --title <reviewed-final-title> --master <16x9.mp4> --feed916 <9x16.mp4> --cover <cover_3x4.png> --cover <cover_4x3.png> --publish-copy <publish_copy.md> --qa-dir <qa-dir> --episode-json <episode.json> --topic-decision <topic-decision.json> --dry-run

    # 4. Stage the exact bundle when this transfer is authorized
    python -X utf8 scripts/deliver_episode.py stage --slug <slug> --target review-pending --title <reviewed-final-title> --master <16x9.mp4> --feed916 <9x16.mp4> --cover <cover_3x4.png> --cover <cover_4x3.png> --publish-copy <publish_copy.md> --qa-dir <qa-dir> --episode-json <episode.json> --topic-decision <topic-decision.json> --yes

    # 4b. Keep a standardized bundle local
    python -X utf8 scripts/deliver_episode.py stage --slug <slug> --master <16x9.mp4> --local-only --local-out-dir <local-delivery-root>

    # 5. Promote after creator review sign-off (review-pending/<slug>/ -> release-candidate/<slug>/)
    python -X utf8 scripts/deliver_episode.py approve --slug <slug> --yes

    # 6. Pre-publish or post-archive read-only integrity check (verifies all manifest SHA-256 hashes)
    python -X utf8 scripts/deliver_episode.py inspect --slug <slug> --tier <release-candidate|archive>

    # 7. Archive after confirmed publication (release-candidate/<slug>/ -> archive/<slug>/ + Manifest #4)
    python -X utf8 scripts/deliver_episode.py archive --slug <slug> --platforms <confirmed-platforms...> --confirmation-basis <creator_confirmed|authorized_live_check> --yes

    # 8. Validate any moved video across review-pending, release-candidate, or archive against episode.json
    python -X utf8 scripts/check_episode.py <episode.json> --stage publish_ready --stored-video <absolute-stored-video> --report <new-receipt.json>
