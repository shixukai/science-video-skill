# science-video-skill

A science-video production Skill for nature, daily life, engineering and industrial manufacturing. The current version is 2.0.0. The Git commit identifies the exact revision.

- **v2.0.0 Visual-First Overhaul (`先用画面讲懂原理，真实场景全程在场，真高面工业风`):** Every episode starts with a silent 4–6 beat causal visual storyboard inside ONE persistent, bright, authentic real-world environment and true physical host (zero hidden environments, zero flat gray/black backdrop cards like `Stage_MacroBackdrop`). On 3D routes, import verified open-licensed high-poly glTF/CAD hosts FIRST, forbid rectangular box substitutes for curved/cast hardware, enforce causal context-preserving `28–60 mm` framing (banning blind `> 75 mm` 2 cm macro slivers), ban legacy failed episode template reuse, and gate every scene with multi-frame `scripts/colab_cli.py audit-blend --strict` + muted `1920×1080` Colab preflight stills BEFORE locking narration or batch renders.

- **Topic selection** checks only for duplicates in the series and current list. Production and publishing checks apply at their own stages.
- **Standing Douyin collections & publish-time assignment.** Every authorized public science release in the Douyin composer is assigned to its single matching standing collection (`operations.douyin_collections` in `config/series-profile.json`: `透视日常造物`, `解码巅峰工程`, `丈量天地寰宇`, `探秘生命法则`) by primary mechanism, excluding private/personal clips and supporting `1:1` (`1080×1080`) collection covers in `scripts/compose_cover.py`. See [Douyin collection assignment](references/production-checkpoints.md#assign-every-public-video-to-its-matching-douyin-collection).

- **Realistic → MoneyPrinterTurbo; 3D animation → Blender or `vork` (agent-selected).** Finished visual style selects the route, and the agent automatically decides whether to use `vork` for full 3D episodes, 3D shots or supporting field/simulation/VFX passes based on mechanism and hardware fit.
- **Colab-first GPU compute defaults → `google-colab-cli` access + High-Poly Industrial 3D modeling standard (`high_poly_industrial_3d`).** 3D Blender Cycles rendering (`scripts/colab_cli.py blender-render`) and heavy ComfyUI models default to authorized Colab GPU compute via `google-colab-cli` (`colab_first`, with non-TTY safety, `--timeout 0` progress heartbeats, local `audit-blend` preflight, OIDN `RGB_ALBEDO_NORMAL` + `0.015` adaptive threshold, on-VM MP4 encoding, `OPTIX`/`CUDA` parity and guaranteed `colab stop` teardown), reserving the authenticated HTTPS tunnel strictly as fallback before local GPU workers. Colab 3D scenes default to **high-poly industrial style (`high_poly_industrial_3d` / `high_poly_industrial_v1`)** across whole assemblies, cutaways, exploded views, macro close-ups and grounded industrial workbenches: verified open-source high-poly CAD + multi-part CNC hard-surface geometry (`>= 64`-segment hero curves, real `0.15–0.8 mm` machined chamfers/angle-limited bevels, `WeightedNormal`/`EdgeSplit`, real wall thickness, `0.15–0.5 mm` panel shadow gaps, applied `(1,1,1)` scale, authentic ISO fasteners/knurling/fittings), neural 3D reserved strictly for organic/soft/matte props, true optical refraction without backlight glare bars, and deterministic quaternion-baked Blender physics. See [High-poly industrial modeling standard](references/engineering-blender.md#high-poly-industrial-modeling-standard-for-colab-3d) and [Colab CLI and remote GPU integration](references/tool-routing.md#colab-cli-and-remote-gpu-integration).
- **Default Mandarin voice across all routes → local IndexTTS-2.5 voice clone (`#5`, `mandarin-indextts25-clone-polished-v1`).** Synthesize cohesive Mandarin narration paragraphs via `scripts/synthesize_indextts2.py` (private `<=15 s` prompt from `CODEX_HOME/data/science-video-production/voice-baseline.json`, `use_emo_text=False`) and apply `#5` speech polish (`mandarin-clone-polish-v1`, zero echo) via `scripts/prepare_voice_master.py --polish`. Microsoft Edge `edge-tts` (`scripts/synthesize_edge_tts.py`) handles paired English (`en-US-AndrewMultilingualNeural` `+4%`) and cloud Mandarin fallback (`zh-CN-YunxiNeural` `+4%`) with linear mastering via `prepare_voice_master.py`.
- **Google Flow cloud production (with `gemini-api-cli` support).** Generate video visuals, keyframes/covers, and physical foley either headlessly via [`gemini-api-cli`](https://github.com/google-gemini/gemini-api-cli) (`scripts/gemini_api_cli.py`, enforcing `--resolution 1080p`/`4k`, `-i/--input` conditioning, `--previous-interaction-id`, `--async`/`resume`, and disk prompt ledger) or in Google Flow Web UI (`>= 1440×900` desktop viewport, `1080p Upscaled` staging, serial queue ledger), maintaining `24 fps` CFR cadence and complete causal explanation without fixed duration quotas; pair Mandarin narration (`scripts/synthesize_indextts2.py` + `prepare_voice_master.py --polish`, or cloud `edge-tts` `zh-CN-YunxiNeural` `+4%` / optional `gemini-api tts` fallback) with English `edge-tts` (`en-US-AndrewMultilingualNeural` `+4%`), and composite cleanly into `1920×1080` `24 fps` bilingual editions. See [Google Flow production](references/google-flow-production.md).
- **Realistic direction craft and audit.** Assign each shot a truth register and verified time scale, write physical shot cards before prompts, layer event-accurate sound, and screen exports with `realistic_audit.py` and `google_flow_audit.py`. See [realistic direction](references/realistic-direction.md).
- **Final video handoff.** Move accepted videos to the configured NAS release queue and archive each confirmed publication. See [accepted and published video storage](references/production-checkpoints.md#move-accepted-and-published-videos).
- **Potentially disturbing footage.** Use proportional treatment for blood, exposed organs and injuries while preserving explanatory structure, and review the actual opening, covers and exports. See [visual treatment](references/visual-system.md#handle-potentially-disturbing-imagery).
- **One global production installation.** Projects retain data and rule-hash locks, without Skill copies. The installed Skill is also the Git working tree; maintenance happens directly in that directory. On continuation, read global changes, migrate explicitly and retain old execution records.
- **Open with context and a reason to watch.** Work backward from the first body observation; design the opening's final sentence/frame together with the body's first sentence/frame and continuously review through that observation. Topic and route may flow naturally in one sentence; do not split them merely for time fields.
- **Carry viewers to the end, then stop cleanly.** Follow the hook with a concrete viewing promise by about 8 s, keep the main question open through the `payoff_steps` open-loop ledger until a late final answer, and end cleanly right after explaining the mechanism without tacking on a trailing question or outro filler. `retention_timeline.py` locates payoff gaps, empty-question intervals and long tails on actual cuts without adding a gate. See [keep a reason to stay](references/viral-appeal-and-packaging.md#keep-a-reason-to-stay).
- **Vertical feed package.** Keep the 1920×1080 master (used directly for Xiaohongshu and YouTube); `feed_package.py` derives a 1080×1920 upload for the Douyin composer group on a dark, glare-checked band, with a persistent topic/question header above the picture and larger re-wrapped captions below it. See [vertical feeds](references/viral-appeal-and-packaging.md#package-the-landscape-master-for-vertical-feeds).
- **No mandatory video duration; tell the story clearly.** Organize the requested explanation and causal chain cleanly by topic scope. Clarity, complete reasoning and observation determine duration — never pad or cut necessary steps to hit a fixed length.
- **Sample before expanding.** Verify subject, action, voice and joins at actual playback rhythm. Low-frame-rate layout proxies remain internal; the complete film still needs full viewing/listening.
- **Precision annotation and strictly uniform covers.** Distinguish location, direction and range. Arrow heads/shafts are continuous, tips sharp, with no shaft overshoot. Compose each commissioned cover ratio independently with a [realistic background](references/visual-system.md#realistic-backgrounds-for-every-cover) and typeset strictly through `scripts/compose_cover.py` using the locked `Noto Sans SC` font (`850`/`740`), exact per-ratio pixel sizes (zero auto-shrink) and closed background-matched color presets (`cover_typography` in `config/production-policy.json`, validated by `scripts/cover_guard.py`), then inspect the phone thumbnails.
- **Repairable, verifiable sound.** Reuse accepted voice, audition opening/difficult phrases, and repair misreads, sluggishness, phrasing and joins by cause. Listen separately to source and final mix.
- **Current-series original visual provenance.** Use self-generation, scene/animation rendering, self-design or verified authorized user capture. Suitable open-licensed 3D models may be used directly, retaining external authorship/license and actual adaptation records. Third-party finished footage/stills and paper imagery remain research only.
- **English maintenance language.** Skill instructions, normative references, templates and role definitions use English. Actual Chinese narration/captions/copy examples, language-sensitive fixtures and approved model-input payloads retain their intended language.

The production bodies unify executable opening, transition, picture and sound actions and return conditions, removing repetition, tool encyclopedias and unusable prose. They correct legacy 2D/frozen-version/topic biases. Written and executable contracts remain aligned; actual media outcomes still require corresponding viewing/listening records.

<a id="使用入口"></a>
## Entry

Start at [SKILL.md](SKILL.md) and read responsibility bodies for the actual commission. New work defaults to 1920×1080; historical 2D/portrait parameters apply only within their explicit scope. Local video delivery ends at G5; platform preparation/publication enters G6/G7 only when commissioned.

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
