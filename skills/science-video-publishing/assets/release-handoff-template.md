# Release & Archive Handoff Sheet

## 1. Release Bundle & Verification
- **Episode / Version / Language (`zh` | `en`)**:
- **16:9 Landscape Master Path & SHA-256** (Xiaohongshu / YouTube / Archive):
- **9:16 Feed Package (`-feed916`) Path & SHA-256** (Douyin composer group):
- **Covers (`3:4` / `4:3` / `16:9` / `1:1`) Paths & SHA-256**:
- **Final Title (`<= 30` codepoints)** (find `title_subject` in the final title without the cover, check who acts and preserve qualifiers after edits):
- **Final Description & Tags (`<= 1000` codepoints, `#科普` included, lines 1–2 non-spoiling, optional extension question / teaser below line 2, zero production credits/mentions)**:
- **Pinned Comment (`置顶评论`, required for feed releases — 1 concrete experience extension question, same-collection next-episode teaser, or bonus everyday tip; kept off the video tail to protect completion rate; may also offer the episode's ready-to-forward sharer line)**:
- **Creative Tags (for later retrospective comparison)**: `hook.pattern` / `hook.format.id` / `narrative_frame` / dominant emotional payoff / `share_motive` / `hook.trust_cue` type / timing tie-in / title search words

- **Private editorial notes for later comparison** — audience entry, tracked subject, observable opening difference, first verified change and time in this edition, strongest simple explanation and its failure, decisive frame, main answer time and any following branch. Reuse existing edit and QA notes. Keep these out of public copy.

## 2. Destination Controls Checked Pre-Submit
- **Douyin Creator Center**:
  - Cross-posts selected: `抖音` / `西瓜视频` / `今日头条` / `番茄小说`
  - Standing collection selected: `透视日常造物` | `解码巅峰工程` | `丈量天地寰宇` | `探秘生命法则`
  - Required tag `科普` verified: `yes / unavailable`
  - Eligible activities joined:
  - Monetization (`广告分成` / Xigua) & `原创`:
  - Save / Download disabled (`不允许`): `verified / unavailable`
  - AI disclosure (`内容由 AI 生成`, optional category OFF): `verified`
  - Scheduled local time (honor explicit timing; otherwise recommend at least 6 hours between releases):
  - Action taken: `submitted, creator review pending` | `ready for user submission`
- **Xiaohongshu** (only within the authorized release)
  - Account, duplicate check, `16:9` master and `4:3` cover preview
  - Final title, body, `科普` and attached topics
  - AI disclosure, visibility, timing, download preference and unavailable controls
  - Outcome — `submitted, creator review pending` | `manual handoff requested` | `skipped duplicate` | `blocked` | `uncertain` | `n/a`
- **YouTube**:
  - Audience designation checked for this work (`true / false / pending / n/a`)
  - 16:9 master handoff (`done / pending / n/a`)

## 3. Storage, Standard Manifests & Archive Move (`config/video-storage.local.json`)
- **Pre-publish verified folder (`release-candidate/<slug>/`) & `deliver_episode.py inspect` result**:
- **Publish-Kit Manifest (`publish_kit/publish-manifest.json` + `.md`) SHA-256**:
- **Creator publication & archival confirmation received (identify the evidence and transfer scope)**: `yes` / `pending`
- **Post-confirmation `archive/<slug>/` path & `archive-manifest.json` + `.md` receipt**:
- **Topic Index (`已制作科普选题索引.md`) sync status**: `updated` / `pending`
- **User-supplied G7 work ID / URL (recorded ONLY when user supplies evidence)**:
