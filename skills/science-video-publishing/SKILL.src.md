---
name: science-video-publishing
description: Package accepted science videos for vertical feeds (native 9:16 or landscape-derived), prepare and submit authorized releases to Douyin (with native cross-posts and standing collections), standalone Toutiao backfills, Xiaohongshu, and YouTube, archive confirmed published files, and run post-publish platform data retrospectives. Do not use for topic discovery, scripting, voice synthesis, or video rendering.
---

# Science Video Publishing

Do only the commissioned work on a finished film. Treat preparation, public submission, live verification and archive transfer as separate actions. A saved preference or a ready package cannot grant permission. Use the [retrospective guide](references/platform-retrospective.md) only for requested analysis.

## 1. Entry & scope

Use the host's supported platform tools. Respect existing tabs, account boundaries and manual sign-in requirements. `<production-root>` below means the verified global `science-video-production` directory. No production guides are needed for publishing.

- **Direct release of an existing finished file:** When the user names an existing finished video for authorized publication, apply the platform handoff rules directly. Skip G1–G6 production records and the `publish_ready` check. For the first release of a vertical export or a changed vertical edition, verify the Section 2 release checks against the exact export before uploading. For a destination-only backfill of an already-published edition, use Section 3.2.
- **Production-managed release (`release_package`):** Expect creator-approved episodes in `<archive_root>/release-candidate/<slug>/` (direct release staging may skip the intermediate directory, never G5 or required sign-off. Verify complete independent explanation and expression evidence on this candidate, including any documented unchanged reuse. Diagnostic or partial coverage cannot sign delivery). A successful inspection of `review-pending` alone does not prove release readiness. Verify the standardized folder (`delivery-manifest.json`, `publish_kit/publish-manifest.json`, 16:9 master, optional `-feed916` / `-textless`, `3:4` & `4:3` covers, post copy, and SHA-256 hashes) before upload via:

    python -X utf8 "<production-root>/scripts/deliver_episode.py" inspect --slug <slug> --tier release-candidate
- Verify existing authority for the account, edition, destinations and timing. Check for a matching draft, submission or pending release before upload. Reuse current approvals. Halt immediately on wrong edition, wrong account, missing authorization, missing required disclosure, broken three-way opening alignment or stream corruption; batch minor copy or tag polish once before submission without reopening G5 media acceptance, re-encoding an unchanged verified export, or adding extra review loops.
- Use [publishing-profile.json](config/publishing-profile.json) for series copy limits and defaults within the authorized scope. Check actual platform limits. Keep the featured object in the Chinese title even after shortening. Read the title alone and the cover question across its break. Preserve the operator, action, conditions and outcome.
- Keep internal notes out of public copy. Preserve required attribution and AI disclosure. Let the first two lines introduce the observation without revealing the answer. Supply a pinned comment (`置顶评论`) draft or an invitation below those lines. Use one concrete observation, experience question or next-episode suggestion. Posting a comment requires its own authority.
- **Search findability & creative tags.** Use natural search terms and record the reviewed sharer line, hook pattern, format, narrative frame, emotional payoff, share motive, trust cue and search words in the handoff.

## 2. Video format routing & vertical feed packaging

- **Landscape platforms (Xiaohongshu & YouTube).** Use the accepted `1920×1080` `16:9` landscape master directly. Pair it with the finished `4:3` landscape cover `cover_4_3` for Xiaohongshu and an optional `16:9` cover for YouTube.
- **Vertical feed platform (Douyin composer group — 抖音 / 西瓜视频 / 今日头条 / 番茄小说):** Compose the `1080×1920` dark night-viewing derivative (`-feed916.mp4`) from one complete accepted textless master + formal `.srt` captions. Use native 9:16 for Douyin-primary work (full bleed, dark text zones, no zoom); otherwise use a permitted 16:9 source. Compose outside the sealed package using `science-video-production`'s shared script:

    python -X utf8 "<production-root>/scripts/feed_package.py" compose <textless-master.mp4> --captions <captions.srt> --topic <concrete-object-noun> --question <line1\nline2> --output <episode-feed916.mp4> --report <new-feed-report.json>

- **Pre-publish feed checks for first releases and changed editions (mandatory even for batch renders):** (1) `--topic` MUST name the **concrete everyday object or visible event** matching the cover (`钢化玻璃`, `饮料瓶盖`), never an abstract textbook discipline label (`材料力学`, `磁性物理`, `流体气压`); (2) verify exact **three-way alignment** across Douyin title, `-feed916` header question, and the film's actual `0–10 s` opening; (3) confirm the film ends cleanly (`<= 3.5 s` after the core mechanism answer, zero post-answer life-tip tail); (4) confirm `opening_hook.py` cold test is completed (never `pending`) and skim the rendered `-feed916.mp4` at phone scale for header legibility, caption line breaks, visible `0–1.5 s` action, zero mid-video black/blank clip-through frames, and safe framing (only a center-safe 16:9 input permits `--zoom` up to `1.333`). Packaging an unchanged accepted picture and soundtrack does not reopen G5. Include the verified derivative via `deliver_episode.py stage --feed916 <path>` with all applicable inputs and destination approval, then inspect the staged tier. If a package exists, restage the complete package with `--replace` only when replacement is authorized. Never add files by hand to a sealed directory.

## 3. Platform submission & handoff rules

Read standing defaults from [publishing-profile.json](config/publishing-profile.json). Always verify real UI toggle states before clicking submit — never assume a setting propagated.

### 3.1 Douyin Creator Center (single composer for 抖音 + 西瓜视频 + 今日头条 + 番茄小说)
Use ONE authenticated Douyin Creator Center form for Douyin and all authorized native cross-posts:
1. **Upload media & covers:** Upload the checked `-feed916.mp4` (or requested master) and current reviewed covers (`3:4` / `4:3`).
2. Enter the reviewed copy, select `科普` and relevant tags, then provide the comment draft separately.
3. Assign the one standing collection matching the primary mechanism under `douyin_collections` in [publishing-profile.json](config/publishing-profile.json). Exclude private or personal clips. Preserve order and never create a collection without authorization. For a commissioned collection cover use `scripts/compose_cover.py compose` at `--ratio 1:1` and verify the square export.
4. **Native cross-posts:** Select authorized destinations (`西瓜视频`, `今日头条`, `番茄小说`) in the same form.
5. Join only eligible activities covered by the request and current terms. Skip paid promotions or new agreements without explicit approval.
6. Apply authorized per-work revenue settings. Claim originality only when the rights and evidence support it. Report unavailable options. Never infer permission for new enrollment, identity or payout changes.
7. **Standing no-download preference:** Select **`不允许`** for Douyin save permission and disable download/save on every cross-post destination that exposes the control.
8. **AI-generated content declaration:** Enable **`内容由 AI 生成`** / **`AI 创作`** (or current equivalent) while keeping separate optional creation categories OFF per [publishing-profile.json](config/publishing-profile.json).
9. **Release timing:** Apply the creator's authorized timing. Use `publication_spacing.recommended_min_gap_hours` as editorial guidance. Create a scheduled post only when the creator explicitly authorizes the date and time. Read back the exact local date and time before submitting a scheduled post once.

### 3.2 Standalone Toutiao backfill
- When the creator authorizes a standalone backfill, confirm the exact account, work, and destination. Check Toutiao's Works list (all statuses) and drafts for that work before uploading. Verify the original publication and match the local file to its release record by SHA-256. Use that exact vertical edition and the corresponding 3:4 cover. Check title and cover text in Toutiao's crop preview.
- Reuse existing evidence for an exact-edition backfill. Record known review gaps without requiring a repeat cold test for the same already-published file. Apply Section 2 to any changed or previously unpublished vertical export.
- Use the Toutiao creator center's video composer. Verify `今日头条` is the only destination, select `AI生成` when applicable, and leave `生成图文` off unless requested. Apply the standing download and revenue defaults where the form exposes those controls. Record any unavailable controls and prepare the pinned-comment copy as a handoff.
- Submit once using the authorized timing. Use immediate publication when requested. Follow Section 3.6.

### 3.3 Xiaohongshu (Agent submission, 16:9 landscape video)

An authorized Xiaohongshu or all-platform release includes Agent submission by default (`xiaohongshu.mode = agent_submission`). Respect a narrower request for copy, a draft or manual submission. Older release packages marked `ready_for_user_handoff` describe prepared assets. Apply the current request and publishing profile to those packages.

1. Check the science account, published and pending notes, and drafts in the creator center. Skip an existing submission and continue a matching draft. Use the [video composer](https://creator.xiaohongshu.com/publish/publish?from=menu&target=video) for a new note.
2. Upload the verified `1920×1080` `16:9` landscape master and the finished `4:3` cover (`cover_4_3`). Keep `-feed916.mp4` for the vertical feed. Check upload completion and the cover preview.
3. Enter the adapted title and description, preserving the opening question. Place the engagement prompt below the first two lines. Attach `科普` and relevant subject topics in the live picker, or use `#科普` in the body when the picker is unavailable. Provide the pinned-comment draft separately.
4. Check the account, visibility, timing, AI disclosure (`笔记含AI合成内容` when applicable), download and other authorized controls. Read back the finished note and click `发布` once. Record unavailable controls and the outcome, then apply Section 3.6.
5. If login or verification requires the creator, retain the draft and resume that note after the creator completes the step. For a requested manual handoff, provide title, body, topics and both file paths together.

### 3.4 YouTube Studio
- Hand off the `1920×1080` 16:9 master (and `16:9` cover if commissioned).
- Set the audience designation from the actual work and applicable platform requirements. Resolve an ambiguous classification before submission. A series default alone cannot determine the audience.

### 3.5 File chooser handoff & local review links
Provide verified local links in the format supported by the host. If manual selection is genuinely required, identify the folder and filename for that step. Do not expose unrelated local paths.

### 3.6 Submission handoff

Submit or schedule once within the granted scope. Record the observed status and any uncertainty. A ready composer is a draft. A submission or schedule does not prove publication. Avoid automatic retries, polling or extra visits. When the creator has also requested live verification, inspect the authorized destination and record only observed evidence. Otherwise accept creator-supplied confirmation.

## 4. Verified archive lifecycle (`review-pending` → `release-candidate` → `archive`)

Resolve `archive_root` via `--archive-root`, then `SCIENCE_VIDEO_ARCHIVE_ROOT`, then gitignored `config/video-storage.local.json`:
- **Three-tier layout:** `review-pending/<slug>/` (`待评审`, awaiting creator sign-off) → `release-candidate/<slug>/` (`待发布`, creator-approved release bundle with `delivery-manifest.{json,md}` + `publish_kit/publish-manifest.{json,md}`) → `archive/<slug>/` (`已发布`, publication-confirmed long-term archive with `archive-manifest.{json,md}`). Scheduled or moderation-pending works stay in `release-candidate/<slug>/`.
- Record only confirmed destinations. Use `creator_confirmed` for the creator's evidence or `authorized_live_check` for a separately authorized observation. Reuse existing transfer authorization for this edition and destination. Request a missing decision only if an archive move is needed.
- **Verified archival (`scripts/deliver_episode.py archive`):** The command checks hashes by read-back, writes **Manifest #4: `archive-manifest.json` + `archive-manifest.md`**, updates the made-topics index to `已发布` and vacates the official source path. Report retained recovery paths; cleanup is separate and must not be automatic:

    python -X utf8 "<production-root>/scripts/deliver_episode.py" archive --slug <slug> --platforms <confirmed-platforms...> --confirmation-basis <creator_confirmed|authorized_live_check> --yes
    python -X utf8 "<production-root>/scripts/deliver_episode.py" inspect --slug <slug> --tier archive

  Without `--yes` the write returns `confirmation_required` and exits 2. Keep the source intact if storage or verification fails.
- To validate any moved final offline (standardized `<tier>/<slug>/<video.mp4>` or legacy flat `<tier>/<video.mp4>`) against an episode record, pass `--stored-video`:

    python -X utf8 "<production-root>/scripts/check_episode.py" <episode.json> --stage publish_ready --stored-video <absolute-stored-video> --report <new-receipt.json>

- **Made-topics index (`<archive_root>/已制作科普选题索引.md`):** `deliver_episode.py` keeps the index synced automatically; for manual inspection or legacy folder imports, use `topic_index.py`:

    python -X utf8 "<production-root>/scripts/topic_index.py" status
    python -X utf8 "<production-root>/scripts/topic_index.py" init-index

Keep release notes and the [handoff](assets/release-handoff-template.md) outside the sealed package. Read the generated `publish_kit/publish-manifest.{json,md}`; never edit hashed records in place.

## 5. Post-publish data retrospective (on demand)

When the user commissions a platform performance review or supplies exported backend analytics, load [platform-retrospective.md](references/platform-retrospective.md) (and optionally run `platform_evidence.py` for exact-time curve alignment and comment deduplication). Compare the same observed seconds on the exact released editions and separate early recognition, continued viewing, completion and useful takeaways. Close with a concise `next_production_brief` to feed back into `science-video-topic-selection` and `science-video-production`.
