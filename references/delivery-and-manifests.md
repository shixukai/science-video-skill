# Standardized Delivery, Directory Layout, Manifests & Interactive Confirmation

This reference standardizes the end-to-end science video lifecycle from topic sign-off through post-G5 creator confirmation, three-tier storage moves, publishing handoff, and verified archival. Every transition runs through `scripts/deliver_episode.py` and emits paired machine-readable (`.json`) and creator-readable (`.md`) manifest artifacts.

## 1. Streamlined end-to-end science workflow

Learn from clean stage-gated pipelines: every stage has one clear entry gate, one single-owner tool, and one standardized output manifest so work never stalls in scattered temporary folders.

| Stage | Owner skill | Entry & mandatory gate | Standard output artifact |
| --- | --- | --- | --- |
| **S0. Topic & Dedup** | `science-video-topic-selection` | Run `scripts/topic_index.py check-duplicate` across `已制作科普选题索引.md`, `archive/`, `release-candidate/`, and `review-pending/` | **Manifest #1:** `topic-decision.json` + `topic-decision.md` |
| **S1. Physics-Morphology Route & Human Sample-Frame Gate (G1)** | `science-video-production` | Lock route by physical morphology (Type-A rigid mechanics → `controlled_3d`; Type-B fluids/weather/everyday realism → `google_flow` + 2D vector overlays; Type-C invisible fields → `google_flow` host + CG optical field layers) and independently verify the complete script before rendering. On controlled 3D, pass the [intact opening check](visual-gate.md#first-frame-host-check) before other stills. Obtain **creator visual approval on 3–4 full-res `1920×1080` key sample stills + unified dark cover** before full-sequence rendering or batch runs | Verified storyboard, route assets, creator-approved sample stills & dark cover |
| **S2. Voice, Beat-Board & Hook Sample (G2–G3)** | `science-video-production` | Continuous whole-script voice master + `captions.srt`; pass 1-Second Layperson Pointing Test + `1920×1080` `0–5 s` hook sample (`opening_hook.py` cold test), then pass G2 voiced rough cut and G3 representative sample | Voiced rough cut, verified hook sample & G3 receipt |
| **S3. Full Render & Independent Review (G4–G5)** | `science-video-production` | Full `1920×1080` render (`24 fps` CFR on Google Flow; Colab GPU default on 3D), independent G5 explanation + expression review, dual listening (headphones + phone speaker), `compose_cover.py` covers (`3:4` / `4:3`), optional `feed_package.py` `9:16` derivative | G5-accepted local deliverables + `qa/` receipts |
| **S4. Mandatory Destination Confirmation** | `science-video-production` | **MANDATORY after every finished G5 video.** Present a concise summary + clickable local preview links, unless the creator already specified the destination explicitly in this turn, invoke the host's native interactive multiple-choice Q&A (`ask_question` / `request_user_input`) to confirm target directory (`review-pending/`, `release-candidate/`, `archive/`, or local-only) before moving ANY file | Confirmed creator choice (authorizes `--yes`) |
| **S5. Review Staging (`review-pending/<slug>/`)** | `science-video-production` | Run `scripts/deliver_episode.py stage --slug <slug> --target review-pending ... --yes` (SMB-safe temp copy + SHA-256 read-back + `已制作科普选题索引.md` sync) | **Manifest #2:** `delivery-manifest.{json,md}` + **Manifest #3:** `publish_kit/publish-manifest.{json,md}` |
| **S6. Review Sign-Off & Promotion (`release-candidate/<slug>/`)** | `science-video-production` | After creator approves the staged video (confirmed via native Q&A or explicit approval), run `scripts/deliver_episode.py approve --slug <slug> --yes` (requires bound successful final checks and compliant covers) | Verified move to `release-candidate/<slug>/`, updated `delivery-manifest.{json,md}`, index status → `待发布` |
| **S7. Authorized Publish & Verified Archival (`archive/<slug>/`)** | `science-video-publishing` | Run `scripts/deliver_episode.py inspect --slug <slug> --tier release-candidate` before submission; after publication confirmation (and native Q&A confirmation unless explicitly pre-authorized), run `scripts/deliver_episode.py archive --slug <slug> --platforms ... --confirmation-basis <basis> --yes` | **Manifest #4:** `archive-manifest.{json,md}`, verified move to `archive/<slug>/`, index status → `已发布` |

## 2. Mandatory post-completion native interactive Q&A confirmation

**NEVER silently copy or move a finished video into `review-pending/`, `release-candidate/`, or `archive/`.**

1. **When to ask:** Immediately after an episode passes G5 (or whenever the user finishes reviewing/publishing an episode and a lifecycle move is due):
   - First deliver clickable local Markdown preview links (`[label](file:///...)`) to the final video(s), covers, and QA summary so the creator can inspect them directly.
   - Unless the creator specified the exact destination in the current turn, invoke the host's **native interactive Q&A tool** (`ask_question` / `request_user_input`, NOT buried plain-text questions) with clear multiple-choice options:
     1. **移入待评审目录（`review-pending/<slug>/`）并生成审核交付清单 + 发布包清单** *(Recommended default right after G5)*
     2. **直接转入待发布目录（`release-candidate/<slug>/`）并生成标准清单** *(when the creator has already reviewed and approved it)*
     3. **确认已发布并归档至 `archive/<slug>/`，生成归档回执清单** *(only when publication is confirmed)*
     4. **暂留本地工作目录，仅在本地输出标准清单** *(runs `stage --local-only` without touching `archive_root`)*
2. **CLI enforcement safeguard:** `scripts/deliver_episode.py` enforces this rule at the tool boundary. Calling `stage`, `approve`, or `archive` without `--yes` (and without `--dry-run` or `--local-only`) exits with code `2` and prints JSON containing `"status": "confirmation_required"` plus a structured `native_qa_prompt` payload. Pass `--yes` ONLY after the creator confirms the destination via native interactive Q&A or an explicit destination command in the current turn.
3. **Do not publish a managed review draft.** `--source review-pending --allow-skip-review --yes` is an archive-only exception for an already published version, not an upload or QA waiver. Require explicit approval for that source and move, successful current G5 evidence and verified files. Record only confirmed platforms. Use `--confirmation-basis creator_confirmed` for the creator's confirmation or `--confirmation-basis authorized_live_check` for separate, independently authorized live evidence. Submission does not authorize polling.
4. **Bind the actual release files:** Run `python -X utf8 scripts/check_episode.py <episode.json> --stage G5 --report <qa-dir>/<new-file>.json`. Stage with `--qa-dir` and one `--episode-json` per `--master`, paired in argument order with distinct filenames. A packet path, packet SHA-256 or master SHA-256 cannot serve two versions; renaming a copy does not create an independent review. Direct `release-candidate` staging, `approve`, `archive` and `inspect` of either released tier require the latest G5, `delivery` or `publish_ready` receipt for each exact packet to report `local_checks_pass`, exit 0, no errors, current rule hashes, and the packet’s `qa.reviewed_sha256.video` matching the actual master. The first pair supplies the publish kit. Bind every supplied cover by ratio to that episode’s reviewed export SHA-256; use only palette receipts for those exact bytes. Conflicting current receipts require a new review; absent covers remain pending. For every ready voice, including human and accepted reuse, bind the actual narration audio and current script to its final-QA `voice_sources` receipt. Synthetic generation also binds its applicable mastering, segment, concatenation and cloud evidence. Verify every included item before and after copying. Optional materials can stay omitted; they cannot travel as untracked files. A packaged child record must retain its authenticated parent linkage. Preserve the unique mapping from source-relative paths to tracked package entries even if files are flattened. Use the source filesystem's actual file identity and preserve the destination spelling; merge differently cased references only when the source filesystem proves they identify the one file and the hashes agree. Do not match by basename or conflate distinct files. Only a [previously accepted script and narration pair](voice-reference.md#run-records-and-audio-binding) qualifies as reuse. This is local verification, not human review or publishing permission.
5. **Missing or stale evidence:** Local and review-pending packages may be `unverified` or `blocked`. Rerun checks and restage before promotion. `--gate-status` only asserts the computed value. Staging checks it on the inputs (including `--dry-run`) and again on the copied files. Neither `--force` (explicit voice/palette exceptions only) nor `--allow-skip-review` waives file or receipt checks. Reject structurally invalid QA JSON before packaging or promotion, including duplicate keys at any depth and non-finite numbers. A valid receipt reporting a failed check is not malformed; review-pending may still hold it without claiming approval.
6. **Scope creator exceptions to this version:** Only after specific creator authorization, use `--force` on direct release staging or promotion from review. The delivery manifest records only the required light palette/receipt or voice/packet scopes in `qa_summary.creator_override`, bound to the slug and hashed video, cover, QA and material records. A dry run or pending stage grants nothing. Inspection and archival recheck the exact exception and fresh G5 evidence, not a blanket flag. Changed files or missing authorization require restaging and renewed approval. This is a local audit record, not a signature.
7. **Keep handoff files in sync:** Validate and copy the same tracked payload inventory. Reject untracked payloads regardless of extension, excluding only defined bookkeeping and system metadata. Reject conflicting destination paths, including case-only aliases between different files. Promotion refreshes both publish manifests and their tracked sizes and hashes before exposing the destination. Xiaohongshu remains `needs_4_3_cover` without a 4:3 cover; `ready_for_agent_submission` is not permission to publish. Archive transfer rows marked `regenerated` record the final destination digest after manifest updates. Write and verify the complete archive manifest pair before exposing a new archive directory. Inspect checks each transferred file's final bytes and both canonical Markdown manifests against their JSON. A known failed transaction must not leave an incomplete official bundle or require `--replace` to retry.

   For `stage`, pin the original destination identity or absence before copying, build and verify in a private sibling, and publish with an atomic no-replace rename. Never substitute an existence check and an overwrite-capable rename on unsupported storage. A newly occupied destination is a conflict, even if empty; `--replace` only authorizes the original confirmed target. Stage and verify index updates privately under the existing index lock; on observed failure, undo only this operation’s changes and retain conflicts for recovery. Once an ordinary index failure is fixed, retry the same command without adding `--replace`.
   Verify the actual source identities, bytes and hashes across approval or archive, not only its filenames. Isolate the original directory reversibly before commit. Report retained recovery paths; do not automatically delete these copies, because unrelated writers may still hold open files. Each retained copy takes space until separately reviewed and authorized for cleanup; approval followed by archiving normally retains two recovery copies. The topic-index lock only coordinates cooperating writers, and failure recovery is not a multi-host or power-loss guarantee.

## 3. Standardized three-tier storage directory layout

Delivery, inventory and duplicate checks use the same directories. A CLI `--archive-root` or, next, `SCIENCE_VIDEO_ARCHIVE_ROOT` selects the default three subdirectories under that root. Otherwise use `--config` or the gitignored `config/video-storage.local.json`: `archive_root` holds the index, and optional absolute `review_dir`, `release_candidate_dir` and `archive_dir` override individual tiers. Never hardcode private paths.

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

    # 3. Preview staging plan or obtain native-Q&A confirmation payload (safe without --yes)
    python -X utf8 scripts/deliver_episode.py stage --slug <slug> --target review-pending --title <reviewed-final-title> --master <16x9.mp4> --feed916 <9x16.mp4> --cover <cover_3x4.png> --cover <cover_4x3.png> --publish-copy <publish_copy.md> --qa-dir <qa-dir> --episode-json <episode.json> --topic-decision <topic-decision.json> --dry-run

    # 4. Stage AFTER creator confirms via native Q&A or an explicit current-turn destination (--yes required for NAS writes)
    python -X utf8 scripts/deliver_episode.py stage --slug <slug> --target review-pending --title <reviewed-final-title> --master <16x9.mp4> --feed916 <9x16.mp4> --cover <cover_3x4.png> --cover <cover_4x3.png> --publish-copy <publish_copy.md> --qa-dir <qa-dir> --episode-json <episode.json> --topic-decision <topic-decision.json> --yes

    # 4b. Or emit standardized bundle & manifests locally only (when creator chooses local-only)
    python -X utf8 scripts/deliver_episode.py stage --slug <slug> --master <16x9.mp4> --local-only --local-out-dir <local-delivery-root>

    # 5. Promote after creator review sign-off (review-pending/<slug>/ -> release-candidate/<slug>/)
    python -X utf8 scripts/deliver_episode.py approve --slug <slug> --yes

    # 6. Pre-publish or post-archive read-only integrity check (verifies all manifest SHA-256 hashes)
    python -X utf8 scripts/deliver_episode.py inspect --slug <slug> --tier <release-candidate|archive>

    # 7. Archive after confirmed publication (release-candidate/<slug>/ -> archive/<slug>/ + Manifest #4)
    python -X utf8 scripts/deliver_episode.py archive --slug <slug> --platforms <confirmed-platforms...> --confirmation-basis <creator_confirmed|authorized_live_check> --yes

    # 8. Validate any moved video across review-pending, release-candidate, or archive against episode.json
    python -X utf8 scripts/check_episode.py <episode.json> --stage publish_ready --stored-video <absolute-stored-video> --report <new-receipt.json>
