# science-video-skill

A science-video production Skill for nature, daily life, engineering and industrial manufacturing. See the [series profile](config/series-profile.json) for its version and the Git commit for the exact revision.

- **Design visually, verify the script, then render.** Plan the silent causal sequence in a recognizable host and [layered 2.5D environment](references/visual-system.md#layered-environment). Independently [review and verify the complete script](references/voice-reference.md#check-the-meaning-at-each-pause) before any episode still, motion test or synthesis. For mechanical 3D, pass the [intact opening check](references/visual-gate.md#first-frame-host-check) before the other stills. The cover is separate from the 3–4 story frames.

- **Topic selection** checks only for duplicates in the series and current list. [Confirm the researched topic with the creator](skills/science-video-topic-selection/SKILL.src.md#creator-confirmation-before-production) before starting production.
- **Standing Douyin collections & publish-time assignment.** Every authorized public science release in the Douyin composer is assigned to its single matching standing collection (`operations.douyin_collections` in `config/series-profile.json`: `透视日常造物`, `解码巅峰工程`, `丈量天地寰宇`, `探秘生命法则`) by primary mechanism, excluding private/personal clips and supporting `1:1` (`1080×1080`) collection covers in `scripts/compose_cover.py`. See [Douyin collection assignment](references/production-checkpoints.md#assign-every-public-video-to-its-matching-douyin-collection).

- **Choose one production route.** Follow the explicit commission, then the [physics-based routing rules](SKILL.md#route-isolation-load-only-the-active-route). MoneyPrinterTurbo assembles local realistic films, not all realistic films. Supporting passes are not substitutes for controlled 3D evidence.
- **Controlled 3D.** Use verified high-poly hosts, physically connected mechanisms and causal framing. See [industrial modeling](references/engineering-blender.md#high-poly-industrial-modeling-standard-for-colab-3d), [Colab-first execution](references/tool-routing.md#colab-cli-and-remote-gpu-integration) and [visual evidence](references/visual-gate.md). A compute fallback cannot waive review.
- **Narration.** Verify the configured local Mandarin clone at G1 (IndexTTS-2.5 or Qwen3-TTS) and apply `#5` polish. Missing clone assets stop the job. Edge is for paired English unless the creator explicitly authorizes a one-off [Mandarin exception](references/voice-reference.md#invocation-location-and-hard-stop-on-missing-clone-assets).
- **Google Flow.** Use the [cloud production guide](references/google-flow-production.md) for the Gemini API CLI or Flow Web, text-free shots, physical foley, paired language editions and `24 fps` CFR review.
- **Realistic direction craft and audit.** Assign each shot a truth register and verified time scale, write physical shot cards before prompts, layer event-accurate sound, and screen exports with `realistic_audit.py` and `google_flow_audit.py`. See [realistic direction](references/realistic-direction.md).
- **Final video handoff.** [Confirm the destination](references/delivery-and-manifests.md) after G5. Stage only as authorized; archive only after verified publication and archival authorization.
- **Potentially disturbing footage.** Use proportional treatment for blood, exposed organs and injuries while preserving explanatory structure, and review the actual opening, covers and exports. See [visual treatment](references/visual-system.md#handle-potentially-disturbing-imagery).
- **One global production installation.** Projects retain data and rule-hash locks, without Skill copies. The installed Skill is also the Git working tree; maintenance happens directly in that directory. On continuation, read global changes, migrate explicitly and retain old execution records.
- **Open with context and a reason to watch.** Work backward from the first body observation; design the opening's final sentence/frame together with the body's first sentence/frame and continuously review through that observation. Topic and route may flow naturally in one sentence; do not split them merely for time fields.
- **Carry viewers to the end, then stop cleanly.** Follow the hook with a concrete viewing promise by about 8 s, keep the main question open through the `payoff_steps` open-loop ledger until a late final answer, and end cleanly right after explaining the mechanism without tacking on a trailing question or outro filler. `retention_timeline.py` locates payoff gaps, empty-question intervals and long tails on actual cuts without adding a gate. See [keep a reason to stay](references/viral-appeal-and-packaging.md#keep-a-reason-to-stay).
- **Vertical feed package.** Plan a native 9:16 pass at G1 for Douyin-primary films. Use the accepted 16:9 master directly for Xiaohongshu and YouTube. See [vertical feeds](references/viral-appeal-and-packaging.md#package-the-landscape-master-for-vertical-feeds) for the two textless inputs, framing checks and exceptions.
- **No mandatory video duration; tell the story clearly.** Organize the requested explanation and causal chain cleanly by topic scope. Clarity, complete reasoning and observation determine duration — never pad or cut necessary steps to hit a fixed length.
- **Sample before expanding.** Verify subject, action, voice and joins at actual playback rhythm. Low-frame-rate layout proxies remain internal; the complete film still needs full viewing/listening.
- **Precision annotation and strictly uniform covers.** Distinguish location, direction and range. Arrow heads/shafts are continuous, tips sharp, with no shaft overshoot. Compose each commissioned cover ratio independently with a [realistic background](references/visual-system.md#realistic-backgrounds-for-every-cover) and typeset strictly through `scripts/compose_cover.py` using the locked `Noto Sans SC` font (`850`/`740`), exact per-ratio pixel sizes (zero auto-shrink) and closed background-matched color presets (`cover_typography` in `config/production-policy.json`, validated by `scripts/cover_guard.py`), then inspect the phone thumbnails.
- **Repairable, verifiable sound.** Reuse accepted voice, audition opening/difficult phrases, and repair misreads, sluggishness, phrasing and joins by cause. Listen separately to source and final mix.
- **Current-series original visual provenance.** Use self-generation, scene/animation rendering, self-design or verified authorized user capture. Suitable open-licensed 3D models may be used directly, retaining external authorship/license and actual adaptation records. Third-party finished footage/stills and paper imagery remain research only.
- **English maintenance language.** Skill instructions, normative references, templates and role definitions use English. Actual Chinese narration/captions/copy examples, language-sensitive fixtures and approved model-input payloads retain their intended language.

Structural checks do not certify the picture, sound or explanation. Review the actual exports.

<a id="使用入口"></a>
## Entry

Start at [SKILL.md](SKILL.md) and read responsibility bodies for the actual commission. New work defaults to 1920×1080; explicitly scoped 2D or portrait work follows its own requirements. Local video delivery ends at G5; platform preparation/publication enters G6/G7 only when commissioned.

| Need | Body |
| --- | --- |
| Research and select a topic before scripting | [Standalone Topic Selection Skill](skills/science-video-topic-selection/SKILL.src.md) (`science-video-topic-selection`) |
| Produce, voice, edit, cover, and verify the video | [Production Skill](SKILL.md) (`science-video-production`) |
| Vertical feed packaging, platform release, archive & data retrospective | [Standalone Publishing Skill](skills/science-video-publishing/SKILL.src.md) (`science-video-publishing`) |
| Sync top-level companion skills & custom agents | `scripts/sync_companion_skills.py`, `scripts/sync_video_agents.py` |
| Original topic, complete chain and opening | [Topic contract](references/topic-contract.md), [opening/transitions](references/viewer-retention-design.md) |
| Actual tools and execution stages (Controlled 3D / Local Realistic only) | [Tool routing](references/tool-routing.md), [production checkpoints](references/production-checkpoints.md) |
| Realistic craft & Google Flow (route-isolated) | [Realistic direction](references/realistic-direction.md), [Google Flow production](references/google-flow-production.md) |
| Picture, annotations and covers | [Visual system](references/visual-system.md), [precision annotation](references/annotation-style.md) |
| Sound & warm conversational narration | [Voice and actual listening](references/voice-reference.md) |
| Failures and acceptance | [Quality acceptance](references/quality-acceptance.md) |
| 3D asset reuse | [Blender and asset library](references/engineering-blender.md) |
| Subagent ownership, installation and invocation | [Six roles and parent direction](references/subagent-orchestration.md), [installable TOML definitions](agents) |

Run scripts from the global installation. `render_gate.py lock/run` rejects non-global production entry; `roughcut` serves G2, `sample` produces the review-pending representative sequence, and `full` requires G3. Use new receipt filenames; do not refresh old hashes to pretend an earlier approval covers a new version. Keep private media, accounts and review records out of this repository.

<a id="子代理"></a>
## Subagents

The parent retains direction/integration and invokes research, visual art, animation, audio/editing, local execution and independent review roles as needed. Six definitions do not require six concurrent workers. Roles read standards from the unique global Skill and inherit the host's model/permissions. See [orchestration](references/subagent-orchestration.md#installation-and-invocation) for installation and natural-language invocation examples.

<a id="维护检查"></a>
## Maintenance checks

From the installed Skill/repository root, use Python 3.11+. Media-related tests require FFmpeg/ffprobe and Pillow. Select regressions appropriate to the change.

```bash
python -X utf8 scripts/rebuild_standard_index.py
python -X utf8 scripts/check_reference_system.py .
python -X utf8 -m unittest discover -s tests -t .
python -X utf8 -m unittest discover -s scripts/tests
```

Edit and validate in the installed `science-video-production` directory. Fetch and reconcile `origin/main` there before changing files, then commit and push when authorized. Do not create temporary editing directories, candidate trees, separate maintenance clones or worktrees. See [in-place maintenance](references/global-skill-installation.md#maintain-the-installed-git-working-tree) and [repository instructions](AGENTS.md).

The section index maintains body links, hashes and anchors only. Historical structural test fixtures in `examples/blue-sky/` remain strictly for offline schema testing, not current production permission or passing evidence. Git history retains prior revisions.
