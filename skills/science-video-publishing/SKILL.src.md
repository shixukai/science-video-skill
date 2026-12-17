---
name: science-video-publishing
description: Package accepted science videos for vertical feeds (native 9:16 or landscape-derived), prepare and submit authorized releases to Douyin (with native cross-posts and standing collections), standalone Toutiao backfills, Xiaohongshu, and YouTube, archive confirmed published files, and run post-publish platform data retrospectives. Do not use for topic discovery, scripting, voice synthesis, or video rendering.
---

# Science Video Publishing

Own everything **after** a finished video exists: vertical-feed derivative packaging, platform release preparation/submission, verified file archival (`release-candidate` → `archive`), and post-publish performance retrospectives feeding back a `next_production_brief`.

> **Strict isolation:** Do NOT load `science-video-production` scripting, voice-synthesis, video-generation, or 3D-rendering guides during publishing or retrospective tasks. Load [platform-retrospective.md](references/platform-retrospective.md) ONLY when doing platform data review.

## 1. Entry & scope

For the shared scripts below, `<production-root>` is the verified active global `science-video-production` installation. Do not use a stale project copy.
**Browser tabs (all platforms):** Do not create browser tab groups at any point in a video publishing task. Publish from ungrouped tabs only. In Chrome extension sessions, opening links from a managed tab, including Ctrl-click, can auto-group the new tab after it loads. Use an existing ungrouped publishing tab or a browser interface that opens plain tabs. Check the group state after the composer loads and before uploading; if the current interface can only create grouped tabs, switch interfaces. If a publishing tab was grouped, remove only that tab from the group and verify it before continuing.

- **Direct release of an existing finished file:** When the user names an existing finished video for authorized publication, apply the platform handoff rules directly. Skip G1–G6 production records and the `publish_ready` ceremony. For the first release of a vertical export or a changed vertical edition, verify the Section 2 release checks against the exact export before uploading. For a destination-only backfill of an already-published edition, use Section 3.2.
- **Production-managed release (`release_package`):** Expect creator-approved episodes in `<archive_root>/release-candidate/<slug>/` (direct release staging may skip the intermediate directory, never G5 or required sign-off). A successful inspection of `review-pending` alone does not prove release readiness. Verify the standardized folder (`delivery-manifest.json`, `publish_kit/publish-manifest.json`, 16:9 master, optional `-feed916` / `-textless`, `3:4` & `4:3` covers, post copy, and SHA-256 hashes) before upload via:

    python -X utf8 "<production-root>/scripts/deliver_episode.py" inspect --slug <slug> --tier release-candidate
- **Authorization & duplicate guard:** Verify existing specific authorization covers the exact account, version, and destinations (reuse still-valid authorization; never ask repeatedly for standing defaults in [publishing-profile.json](config/publishing-profile.json)). Check local release records or user-supplied evidence for duplicate/pending submissions before uploading.
- **Public copy hygiene, anti-spoiler rule & off-video engagement CTA (mandatory):** Keep title (`<= 30` codepoints), description (`<= 1000` codepoints, zero `@` friend mentions), tags, and pinned comments strictly audience-focused. Strip software/render credits or generic “原理示意” disclaimers from public copy; use platform AI disclosure controls instead. **Never spoil the complete mechanism answer in the first two lines of a vertical-feed post description** (mobile players overlay those lines over the playing video, letting viewers read the answer and swipe away); write the opening lines as curiosity-preserving everyday resonance + observation cues. To protect in-video completion rate (`<= 3.5 s` clean ending with zero video-tail questions or CTAs), **every public feed release MUST package one ready-to-use engagement / continuation prompt inside the pinned comment (`置顶评论`) and/or description closing line (below line 2)** using one concrete, natural move:
  1. **Experience-based extension question:** invite viewers to share a real observation or related everyday snag (`你平时有没有遇到过……？评论区聊聊你的观察`),
  2. **Same-collection next-episode teaser:** create anticipation tied to the video's standing collection (`下一条拆解……，想先看哪一个可以在评论区点题`), or
  3. **Bonus everyday takeaway / observation tip** (strictly in the pinned comment, never tacked onto the video tail).
  The pinned comment may also carry the episode's **sharer line** from the reviewed production copy — the one sentence a viewer would send a friend with the link — so forwarding takes no effort; phrase it to name the surprise without spelling out the full mechanism, since comments are often opened mid-video.
- **Read the final Chinese title on its own.** After any shortening, keyword edit or platform adaptation, hide the picture, topic label, description and tags. Find the name of the featured object or phenomenon from `public_copy.title_subject` in the actual title field. If the episode is about a bicycle, naming only the chain or shifter fails. Keep `自行车` in the sentence, for example `骑自行车换挡，链条为什么有时不能马上挂上大齿盘？`. Refuse wording that assigns the operator's action to the equipment, hides what changes or confuses use with replacement. For example, rewrite `电梯按了关门键，门怎么还没关？` as `按了关门键，电梯门为什么没马上关上？`. Read each cover and feed question across its line break, keeping the noun label separate. Correct the wording while preserving the film's exact scope and qualifiers.
- **Search findability & creative tags:** Use familiar search words where they fit naturally. Move only secondary keywords to relevant description text or tags. Record the episode's creative tags (`hook.pattern`, `hook.format.id`, `narrative_frame`, dominant emotional payoff, `share_motive`, trust-cue type, timing tie-in, search words) in the release handoff so later retrospectives can compare patterns.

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
2. **Public copy, mandatory tag & pinned-comment draft:** Fill final title and curiosity-preserving description (never spoiling the mechanism in lines 1–2; optional extension question or same-collection next-episode teaser below line 2), select the exact **`科普`** tag in “添加标签” (plus a few relevant mechanism tags within limits), and deliver a copy-ready **pinned comment (`置顶评论`)** with one concrete experience question or next-episode teaser for the creator to post after publication (keeping the video itself clean `<= 3.5 s` after the answer).
3. **Mandatory standing Douyin collection (`添加到合集` / `选择合集`):** Classify strictly by the video's **primary physical or scientific mechanism** and select ONE standing collection for every authorized public science video (exclude private/personal clips; never create ad-hoc collections or change order without creator authorization):

| Order | Standing collection | Primary mechanism scope | Typical subjects |
| --- | --- | --- | --- |
| 1 | `透视日常造物` | Everyday objects, packaging, appliances, food/kitchen physics, daily mechanical/safety devices | Fuel nozzles, tamper caps, dry pasta, QR codes, seatbelts, pressure cookers, RCD breakers, pull-tabs, soap bubbles, popcorn |
| 2 | `解码巅峰工程` | Heavy machinery, rail/transit, aviation/aerospace, industrial manufacturing/3D printing, precision scientific/medical instruments | MRI, electron microscopes, elevator safety gears, pantographs/welded rails, SLA 3D printing, turbine blades, neutrino detectors, rockets, spacesuits |
| 3 | `丈量天地寰宇` | Weather, atmospheric optics, phase-change natural physics, geology/volcanology, space/astronomy | Petrichor, clouds, lightning, frost, hurricanes, snowflakes, geysers, supercooled water, rainbows, dew, auroras, coronal rain, lava, tidal locking |
| 4 | `探秘生命法则` | Animal/plant biomechanics, evolutionary physical limits, biological structures/behaviors, human sensory/perceptual mechanisms | Camouflage, beaver teeth, wombat feces, coconut octopus, sea slugs, capsaicin heat, high-altitude birds, redwoods, hadal fish, owl flight, optical illusions |

   *(If creating or updating a `1:1` square collection cover, compose `1080×1080 <= 5 MB` via `compose_cover.py --ratio 1:1`.)*
4. **Native cross-posts:** Select authorized destinations (`西瓜视频`, `今日头条`, `番茄小说`) in the same form.
5. **Eligible Douyin activities:** Inspect displayed options (including “more”); join compatible activities whose terms match what the video actually teaches (prefer narrow subject fit if capped; verify hashtags coexist; never enroll in separate agreements or paid promos).
6. **Monetization & originality:** Enable eligible per-work revenue controls (`广告分成` on Toutiao, Xigua options) and select **`原创`** where provenance qualifies.
7. **Standing no-download preference:** Select **`不允许`** for Douyin save permission and disable download/save on every cross-post destination that exposes the control.
8. **AI-generated content declaration:** Enable **`内容由 AI 生成`** / **`AI 创作`** (or current equivalent) while keeping separate optional creation categories OFF per [publishing-profile.json](config/publishing-profile.json).
9. **Release timing:** Apply the creator's authorized timing. Use `publication_spacing.recommended_min_gap_hours` as editorial guidance. Create a scheduled post only when the creator explicitly authorizes the date and time. Read back the exact local date and time before submitting a scheduled post once.

### 3.2 Standalone Toutiao backfill
- When the creator authorizes a standalone backfill, confirm the exact account, work, and destination. Check Toutiao's Works list (all statuses) and drafts for that work before uploading. Verify the original publication and match the local file to its release record by SHA-256. Use that exact vertical edition and the corresponding 3:4 cover. Check title and cover text in Toutiao's crop preview.
- Reuse existing evidence for an exact-edition backfill. Record known review gaps without requiring a repeat cold test for the same already-published file. Apply Section 2 to any changed or previously unpublished vertical export.
- Use the Toutiao creator center's video composer. Verify `今日头条` is the only destination, select `AI生成` when applicable, and leave `生成图文` off unless requested. Apply the standing download and revenue defaults where the form exposes those controls. Record any unavailable controls and prepare the pinned-comment copy as a handoff.
- Submit once using the authorized timing. Use immediate publication when requested. Apply the submission stop in Section 3.6.

### 3.3 Xiaohongshu (Agent submission, 16:9 landscape video)

An authorized Xiaohongshu or all-platform release includes Agent submission by default (`xiaohongshu.mode = agent_submission`). Respect a narrower request for copy, a draft or manual submission. Older release packages marked `ready_for_user_handoff` describe prepared assets. Apply the current request and publishing profile to those packages.

1. Check the science account, published and pending notes, and drafts in the creator center. Skip an existing submission and continue a matching draft. Use the [video composer](https://creator.xiaohongshu.com/publish/publish?from=menu&target=video) for a new note.
2. Upload the verified `1920×1080` `16:9` landscape master and the finished `4:3` cover (`cover_4_3`). Keep `-feed916.mp4` for the vertical feed. Check upload completion and the cover preview.
3. Enter the adapted title and description, preserving the opening question. Place the engagement prompt below the first two lines. Attach `科普` and relevant subject topics in the live picker, or use `#科普` in the body when the picker is unavailable. Provide the pinned-comment draft separately.
4. Check the account, visibility, timing, AI disclosure (`笔记含AI合成内容` when applicable), download and other authorized controls. Read back the finished note and click `发布` once. Record unavailable controls and the outcome, then apply Section 3.6.
5. If login or verification requires the creator, retain the draft and resume that note after the creator completes the step. For a requested manual handoff, provide title, body, topics and both file paths together.

### 3.4 YouTube Studio
- Hand off the `1920×1080` 16:9 master (and `16:9` cover if commissioned).
- Apply standing `youtube_made_for_kids = false` unless explicitly overridden for that video.

### 3.5 File chooser handoff & local review links
- Before operating any file picker, output the verified absolute directory in one standalone code block and exact filename/full path in a second code block using native OS separators (`C:\...`).
- For user preview of local files, return verified clickable Markdown links (`[label](file:///...)`) — never bare unclickable paths or redundant uploads.

### 3.6 HARD STOP after submission (ALL platforms)
Once an authorized submit/schedule click is dispatched — or a ready composer is handed to the creator — **STOP interacting with that destination for the submitted work immediately**:
- **Do NOT** reload result pages, browse published posts to verify them, poll creator dashboards, take post-publish screenshots, or retry an uncertain submission.
- Record status as `submitted, creator review pending` or `ready for user submission` (or report uncertainty for the creator to decide).
- Record final published URLs, work IDs, or G7 offline receipts ONLY from evidence supplied by the creator when asked.

## 4. Verified archive lifecycle (`review-pending` → `release-candidate` → `archive`)

Resolve `archive_root` via `--archive-root`, then `SCIENCE_VIDEO_ARCHIVE_ROOT`, then gitignored `config/video-storage.local.json`:
- **Three-tier layout:** `review-pending/<slug>/` (`待评审`, awaiting creator sign-off) → `release-candidate/<slug>/` (`待发布`, creator-approved release bundle with `delivery-manifest.{json,md}` + `publish_kit/publish-manifest.{json,md}`) → `archive/<slug>/` (`已发布`, publication-confirmed long-term archive with `archive-manifest.{json,md}`). Scheduled or moderation-pending works stay in `release-candidate/<slug>/`.
- **Confirm archival:** Record the actual confirmed destinations. The submit handoff stops all automatic checks. Use `creator_confirmed` for creator-supplied confirmation or `authorized_live_check` for evidence from a separately authorized live check, never an automatic follow-up. Confirm the archive move via native interactive Q&A unless already explicitly authorized for this transfer. Submission alone is not publication.
- **Verified archival (`scripts/deliver_episode.py archive`):** The command checks hashes by read-back, writes **Manifest #4: `archive-manifest.json` + `archive-manifest.md`**, updates the made-topics index to `已发布` and vacates the official source path. Report retained recovery paths; cleanup is separate and must not be automatic:

    python -X utf8 "<production-root>/scripts/deliver_episode.py" archive --slug <slug> --platforms <confirmed-platforms...> --confirmation-basis <creator_confirmed|authorized_live_check> --yes
    python -X utf8 "<production-root>/scripts/deliver_episode.py" inspect --slug <slug> --tier archive

  If `archive` is run without `--yes`, it safely exits `2` (`status="confirmation_required"`) with a structured `native_qa_prompt`. If storage is unavailable or verification fails, keep the source intact and log a pending move.
- To validate any moved final offline (standardized `<tier>/<slug>/<video.mp4>` or legacy flat `<tier>/<video.mp4>`) against an episode record, pass `--stored-video`:

    python -X utf8 "<production-root>/scripts/check_episode.py" <episode.json> --stage publish_ready --stored-video <absolute-stored-video> --report <new-receipt.json>

- **Made-topics index (`<archive_root>/已制作科普选题索引.md`):** `deliver_episode.py` keeps the index synced automatically; for manual inspection or legacy folder imports, use `topic_index.py`:

    python -X utf8 "<production-root>/scripts/topic_index.py" status
    python -X utf8 "<production-root>/scripts/topic_index.py" init-index

Keep release notes and the [handoff](assets/release-handoff-template.md) outside the sealed package. Read the generated `publish_kit/publish-manifest.{json,md}`; never edit hashed records in place.

## 5. Post-publish data retrospective (on demand)

When the user commissions a platform performance review or supplies exported backend analytics, load [platform-retrospective.md](references/platform-retrospective.md) (and optionally run `platform_evidence.py` for exact-time curve alignment and comment deduplication). Compare the same observed seconds on the exact released editions and separate early recognition, continued viewing, completion and useful takeaways. Close with a concise `next_production_brief` to feed back into `science-video-topic-selection` and `science-video-production`.
