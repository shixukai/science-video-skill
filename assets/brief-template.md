# Episode Production Brief

> Compact working sheet. Fill only fields applicable to this commission; keep canonical schema/hashes in `episode.json` without duplicating prose.

## 1. Commission & Route
- **Episode / version / stage**:
- **Class (`R/N/B`) & delivery scope**: `release_package` | `video_only` | requested covers (`3:4`, `4:3`, `1:1`) | platform actions (`yes/no`)
- **Production route**: `google_flow` (`24 fps` CFR, paired `zh`/`en`) | `controlled_3d` (Blender/Colab; record supporting passes separately) | `local_realistic`
- **Voice setup**: [Verify the configured local Mandarin clone at G1](../references/voice-reference.md#invocation-location-and-hard-stop-on-missing-clone-assets) (IndexTTS-2.5 or Qwen3-TTS + `#5` polish). Stop if missing. Edge for paired English; Mandarin override only with explicit one-off authorization and matching evidence. Warm conversational tone; no harsh imperatives or sarcastic openings.
- **Owners (`brief.roles`)**: producer / science / director / art / audio / independent reviewer / publisher (if releasing)

Optional [G1-A](../references/review-operations.md#private-g1-a-experiment) record, kept separate from production. Identify the local visual question, scoped rights, science and engineering checks, display evidence and unreviewed work.

## 2. Topic, Audience & Science (G1)
- **Original topic & origin**: `user_requested` | `editorial`
- **Three-sentence anchor** — Use the [selected observation](../references/viewer-retention-design.md#follow-one-subject-through-the-proof). What do viewers encounter? Which subject and reference make the puzzle visible? What can viewers now explain or predict when the situation recurs?
- **One-sentence answer & required scope (`R1..Rn`)**:
- **Out-of-scope & prohibited depictions / misconceptions**:
- **Primary factual sources (`S1..Sn`) & claim boundaries**:
- **Visual provenance (`self_created_visuals`)**: planned self-produced visuals; verified user capture only if `real_footage` is used; zero third-party filler.

## 3. Appeal, Opening Hook & Retention Plan
- **Winning angle vs strongest losing angle**:
- **Title candidates (3–5) & selected title**:
- **Cover concept**: 1 large recognizable subject + topic-specific [realistic background](../references/visual-system.md#realistic-backgrounds-for-every-cover) + upper-left 1-line topic title & 2-line question (composed via `scripts/compose_cover.py`).
- **Narrative frame (`narrative_frame`)**: `everyday_problem_solving` | `verified_historical_incident` | `what_if_counterfactual` | `direct_mechanism_discovery` (concrete story/problem arc instead of lecture delivery)
- **Appeal plan** ([emotional payoff & share triggers](../references/viral-appeal-and-packaging.md#engineer-the-emotional-payoff-aha-frame-and-share-triggers)): dominant emotion (`awe` | `surprise` | `satisfaction` | `relief_or_usefulness`) / aha frame & its time (~60–85%) / one-sentence retell line / share motive (`in_the_know` | `helpful_tip` | `thats_us` | `wow_together`) + sharer line / viewer stake (top why-ladder rung) / save tip for pinned comment / sensory signature sound / loop-friendly last frame echoing Frame 0 / title search words
- **Hook lab (0–5 s, `topic_alignment.opening.hook`)**:
  - `host_relation`: `standalone` | `part_of_host` (`host_system` + `whole_to_part_bridge` if inside a larger host)
  - [Format shell](../references/viral-appeal-and-packaging.md#familiar-format-shell-unpredictable-variable) (`hook.format`: `id` / `familiar_shell` / `unpredictable_variable`) and [honest trust cue](../references/viral-appeal-and-packaging.md#honest-trust-cue) (`hook.trust_cue`, zero fabricated authority)
  - 3+ candidates across 2+ patterns (e.g., counter-intuitive contradiction, `everyday_pain_point`, `overlooked_detail`, visible consequence — zero opening definitions/formulas or clickbait percentages; record why losers lost)
  - Selected Frame 0 (already moving) / first sound / first spoken line + payload clause (`<= 3.5 s`, priming shared intuition, relatable friction, or an overlooked physical detail; visual-verbal counterpoint — never narrate visible pixels) / muted & phone read
  - ~8 s concrete **non-spoiling** viewing promise kept in **the same opening `\n\n` TTS paragraph** as the hook (physical puzzle/clue named without prematurely revealing the core answer)
  - Opening-to-body handoff (final opening line + first body observation written together; enter the first active test/action immediately at 8–15 s with zero static parts list)
- **Body payoff map (`payoff_steps`), breathing-point cadence & ending return (`answer_time_s`)**: chain beats via "Therefore / But" causal pivots, one-new-entity-per-breath pacing, and escalating obstacles (False Summits) instead of flat additive lists; control information density by landing a concrete **breathing-point micro-climax** every ~15–25 s (never `> 30 s`: animated visual reveal + `0.25–0.45 s` foley micro-breath, mini controlled experiment/comparison, or gentle 0.5 s micro-prediction question) where **pictures replace prose** for every abstract mechanism; deliver final answer late (`>= 75%`), ban premature ending signals (`总结一下`/`所以说到底`/`in conclusion`), land the closing sentence on an everyday reframing takeaway within `<= 3.5 s`, and draft 1 off-video **pinned-comment / copy engagement seed** (experience extension question or same-collection next-episode teaser) for `science-video-publishing`.
- **[Setup–payoff ledger](../references/viral-appeal-and-packaging.md#pay-off-every-setup-every-shot-adds-information) (`topic_alignment.opening.setups[]`)**: every prominently shown element (`element` / `shot_id` / `shown_at_s`) with its payoff (`paid_off_at_s` / `payoff_scope_id`); cut unpaid setups and shots that add no new information; eyes-closed narration picture test noted beside the muted read.

## 4. Silent Visual Storyboard, Script & Route Execution
- [ ] [Layered 2.5D environment](../references/visual-system.md#layered-environment): near/far setting IDs and roles, camera and occlusion test by shot, actual verification. Any exception: affected IDs and private user grant, limits and visible loss.
- **Silent causal plan** — subject, driver, active contact, result, host landmark, `camera_move` and `timing_arc` by shot. Pair the opening comparison with its closing view. In between, identify what each close-up reveals about the tracked subject and how viewers will find it again. For Flow use the [timed shot guide](../references/google-flow-production.md).
- **[Mechanical production](../references/engineering-blender.md#mechanical-production), when applicable** — working cycle and reference, modelled / staged / unknown, coupling rows, release and re-engagement events, shared mechanical event clock & matched foley, view choice, closest passage, visual constants (palette/finish roles, closest working field width and clearance risks). Identify the proof frame and planned return. Reuse the scene notes and shotbook.
- **Script & audio master**: Independently [review and verify the complete script](../references/voice-reference.md#check-the-meaning-at-each-pause) before any episode still, render or TTS. Record path / hash. After visual approval, synthesize the verified text and time shots to the actual audio. Recheck local changes, dependencies and joins against the verified base. Never patch unreadable visuals with prose.
- **Key expression difficulties (`expression_cards`):** fixed vs changed variables, visible outcome, low-cost comparison if `uncertain=true`
- **Route artifacts:**
  - *Google Flow*: cloud backend (`gemini_api_cli` via `scripts/gemini_api_cli.py` | `google_flow_web`), disk prompt ledger (with `response_id` or card index), `>= 1080p` clip probes, paired `episode.zh.json` & `episode.en.json` (`max(span_zh, span_en)`), `48 kHz` audio disposition (`keep foley` vs `mute`), `google_flow_audit.py` report
  - *Controlled 3D*: [commissioned identity and reference scope](../references/review-operations.md#original-engineering-references), [project-built, reused or mixed host](../references/engineering-blender.md#model-sources-and-industrial-hosts), verified silhouette and [actual input rights](../references/science-and-rights.md#original-visual-provenance-contract), frozen G1, strict audit, [opening-only then follow-up stills and visual sign-off](../references/visual-gate.md), beat-board and phase receipts
  - *Local realistic*: locked assembly project and version, authorized assets and actual composite evidence; retain applicable phase receipts.
- **Text deletion test (`presentation_text`):** list only kept in-picture items and required notices (default AI disclosure off-frame / platform control).

## 5. Review, Packaging & Delivery

Use [review records](../references/review-operations.md#change-evidence) to retain raw findings, show the creator permitted samples during review and map rechecks by version, lane, owner, cause, affected range and dependencies.
- **Hook sample (0–5 s) & applicable G3 representative sample**: file, `opening_hook.py` report, cold 2 s test, continuous audiovisual notes
- **Final candidate (G5)**: full-resolution `1920×1080` inspection, actual final audio inspection (optional headphones + phone speaker human check), independent explanation & expression review, [vertical feed](../references/viral-appeal-and-packaging.md#package-the-landscape-master-for-vertical-feeds) where commissioned (native 9:16 planned at G1 for Douyin-primary), `compose_cover.py` covers (`3:4` / `4:3`)
- **Delivery & release handoff (G6/G7)**: `check_episode.py` receipt, archive move (`release-candidate` → `archive` after user confirms publish), Douyin standing collection (`透视日常造物` / `解码巅峰工程` / `丈量天地寰宇` / `探秘生命法则`), `#科普` tag, no-download toggle, AI disclosure.
- **Unresolved gaps / pending items**:
