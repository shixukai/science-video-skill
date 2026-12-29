# Production checkpoints from research to execution

Follow the single commissioned route under [SKILL.md's Route Isolation gate](../SKILL.md#route-isolation-load-only-the-active-route). This page owns explanation design, G1–G7 progression, storage moves, and platform release handoffs; [quality acceptance](quality-acceptance.md) owns actual review and rework. Execute only stages covered by the current commission.

## 1. Decide the one thing viewers should understand

Lock the original topic and audience under the [topic contract](topic-contract.md). Put three sentences in the brief: what viewers already encounter, what deserves a question, and what they can explain or judge afterward.

After topic confirmation, complete G1's six production planning groups inside the existing brief/storyboard (no second form): (1) main question and necessary sub-questions, (2) target audience and starting knowledge, (3) one-sentence answer and takeaway, (4) relations/changes the picture must show, (5) required vs out-of-scope boundaries, and (6) misconceptions and prohibited depictions.

Check every new concept: which step toward the answer it supports, where its prerequisites appear, and what visible object corresponds to it. Remove unused terms and explain necessary ones nearby in everyday speech.

For complete feed films, run the [hook lab](viral-appeal-and-packaging.md#run-the-hook-lab-at-g1) first, then write the opening's final sentence/image together with the body's first observation under [context and bridging](viewer-retention-design.md#connect-the-opening-to-the-first-body-observation). The separate [G1-A experiment](review-operations.md#private-g1-a-experiment) can precede the full plan. Before any production still, episode motion test or synthesis, [independently verify the complete script](voice-reference.md#check-the-meaning-at-each-pause) and check whole-film coherence under [whole-film direction](viewer-retention-design.md#direct-the-whole-film-before-polishing-its-parts): restate the question and answer using only what is in the script and fix any structural break first.

## 2. Make explanatory relationships visible

Choose the topic's relationship types below so every section advances understanding (observe, supply prerequisite, establish relation, rule out misconception, or test prediction). Remove repeated previews and dead branches, and answer promptly once explained.

For every cut or model switch, pair the preceding shot's final state with the following shot's initial state (conclusion carried forward, retained spatial anchor, changed viewpoint/scale/state). Establish location before magnifying and keep the return recognizable; a dissolve alone is not a bridge.

Hold other variables constant in single-variable comparisons. Show necessary intermediate processes before results; do not invent delays or rearrange the whole frame at once. Clear outgoing layers so old objects do not ghost.

Record the explanation storyboard in `topic_alignment.coverage[].explanation_steps` (`causal_steps` is legacy compatibility only): `id`, `relation_type`, `prerequisites` (`{knowledge, source}` where `source` is `audience_prior` or an earlier `step` with `step_id`), `key_relation`, `derivation`, `boundary`, `referent_mappings`, `handoff`, `shot_ids`, `requires_dynamic`, and `key_difficulty` (`still_reason` when static). A prerequisite step must precede or match actual presentation order; later steps or an opening summary cannot fill an earlier gap.

### Expression plan for each key difficulty

Record key difficulties in `topic_alignment.expression_cards`: `difficulty`, `prerequisites`, `visual_action` (exact fixed vs changed elements, display order, states compared, or retained anchor), `inferable_outcome`, `misconception`, `boundary`, `step_ids`, and `uncertain`. For `uncertain=true` difficulties only, compare at least two low-cost visual approaches (`variants` + `selection`) before full refinement.

Use a brief familiar analogy only when it avoids piling up unexplained terms: map parts to real mechanism, state what differs, and return immediately to the real physical process (e.g., building-floor channels introduce multilayer wiring geometry, then return to electrochemical copper deposition and planarization rather than poured molten copper).

| relation_type | Relationship fields to record |
| --- | --- |
| causal | `before`, `change`, `after` (+ necessary intermediate states) |
| spatial | `objects_positions`, `constraints`, `reference_frame`, `spatial_relation` |
| structure_function | `components`, `organization`, `structure`, `function`, `mechanism_link` |
| comparison | `compared_cases`, `controlled_conditions`, `difference`, `inference` |
| quantitative | `quantities`, `relationship`, `conditions`, `common_scale`, `denominator`, `sample_scope`, `uncertainty` |
| probability | `outcomes`, `distribution`, `interpretation`, `uncertainty`, `common_scale`, `denominator`, `sample_scope` |
| evidence | `evidence_basis`, `inference`, `limitations`, `alternative_explanations`, `inference_rule` |
| propagation | `carrier`, `path`, `transfer` |

Frameworks in [explanation recipes](../assets/explanation-recipes.json) may be adapted per topic; they never replace scientific sources or actual art/motion review.

### Match each section's picture, sound and in-picture text

Write each semantic section as: **narration sentence → object/relationship → visible action/state → necessary marker (3D: see [markers and built-in readouts](spatial-typography.md); other media follow their text rules) → actual audio time**.

| Narrated content | Picture implementation | Check & repair |
| --- | --- | --- |
| Object / component / “这里” | Make the referent identifiable first (framing, emphasis, or nearby marker) | Reframe if too small, ambiguous, or occluded; recheck audio timing |
| Change / comparison / evidence | Show actual process, controlled conditions, connections, or common scale | Rebuild states if only captions change or results appear prematurely |
| Position / orientation / viewpoint | Anchor axes and direction to physical objects before switching views | Restore locating cues if viewpoint shift breaks recognition |
| In-picture text | 3D permits only compact markers or authentic built-in diegetic instrument numeric readouts (`kind=instrument_readout`); non-3D uses concise needed labels only ([text purposes](visual-system.md#visible-text-purposes-and-production-excuses), [3D spatial typography](spatial-typography.md)) | Delete prohibited plaques/excuses while keeping synchronized captions |
| Cross-shot / scale / analogy joins | Keep a trackable anchor or explicit old→new mapping | Reorder adjacent beats together; connective words cannot bridge a visual gap |

Use muted locating only as a diagnostic after recording the cold 1× voiced impression. Fix broken explanations in the storyboard.

## 3. Stage progression and representative samples

Pass the original request, latest delivery scope, permitted changes, and retained items on every delegation or revision. Internal samples never narrow a full-film commission, and local repairs preserve valid assets/audio. Repairs follow [failure handling](quality-acceptance.md#handling-failures) and the **[Director Review System (导演看片制)](quality-acceptance.md#director-review-system-macro-three-questions-and-two-complete-gates)**.

Standard human/director review compresses into **two complete gates** mapped cleanly onto G1–G7 technical progression records:
- **Gate 1 (pre-final-render mid-review / 开正式精渲前唯一中审):** Watch and listen continuously at 1× to the full low-cost **voiced moving animatic** (working or final narration, aligned with G2) in full-film context for opening, pacing, mechanism and aesthetics under the Macro Three-Question Gate + Positive Aesthetic Rubric before committing to final high-quality renders. Abolish slicing the film into 2–4 s isolated silent short windows for three-tier "science + expression + director" ping-pong review.
- **Gate 2 (final master acceptance / 成片终审):** Continuous 1× watch-and-listen of the final render + final mixed audio + captions + phone-size covers (G5) to lock delivery. Ban routine forensic-audit theater and standalone local micro-recheck windows for non-P0 micro-defects.

Advance through [G1–G7](#actual-g1g7-progression-records) strictly to the commissioned depth: local delivery stops at G5; G6/G7 apply only to authorized platform release. Record actual version, status, next action, and unreviewed items honestly; cost or schedule never substitutes for quality.

## 4. Arrange understanding rhythm around actual narration

Under [continuous narration](voice-reference.md#continuous-narration-and-synthesis-units), finish the full script first, split by understanding tasks, and time shots from actual narration audio — never accelerate narration or delete necessary explanations to hit an arbitrary runtime. Keep observation holds clear while trimming dead branches under [viewer retention](viewer-retention-design.md).

### Prior episode permissions

Build from the active Skill, the present commission, scientific sources, independently acquired assets and current-episode trials. Never search the archive for a style example or choose another episode yourself. This covers drafts, stills, covers, scripts, prompts, assets, scene files, edits, sound and instructions to collaborators. Index lookups for duplicate topics, requested retrospective analysis and aggregate metrics stay separate from creative inputs. A user asking why another episode looked good authorizes that analysis only. An instruction such as “这期只参考第十二期的环境光” authorizes that episode's environmental lighting for this commission only. No instruction means independent production without a confirmation detour.

Before using an authorized episode, record the user's actual instruction privately. Put each evidence file's `{file, sha256}` in `design.prior_episode_permissions` (default `[]`). Each file is a UTF-8 JSON object with `kind=explicit_user_episode_reference`, `source_episode_id`, `target_episode_id` matching this commission's `episode_id`, `scope` (one of `visuals`, `cover`, `script`, `editing`, `sound`, `assets`), `allowed_aspects` and the verbatim `user_instruction`. Record only scopes explicitly covered by the request. A specific episode and clear permission to use it suffice, even if no particular aspect is singled out. Do not infer permission from popularity, praise, past approvals, availability, an analysis request or another project's authorization. Review the instruction itself. File checks cannot establish intent. Remove a revoked use from active inputs and reassess the affected work.

Declare `reference_source` on the film baseline, the cover baseline and `design.visual_intent.style_reference`. Use `current_episode` for original work in progress, `independent_asset` for a separate non-episode source, or `prior_episode` with the exact `source_episode_id` and matching permission. Extracting a frame, copying a file or labeling it an initial study does not change its origin. An `approved_finished_film` or `approved_cover` additionally needs its existing approval evidence. Never treat the old approval as a new instruction.

### Start lock and actual rendering entry

This entry governs assembled stage media (`roughcut`, `sample`, `full`). Intermediate silent assets (single frames, stems, model checks) keep source/task receipts without requiring a synthesized track or prior G3. Episode renders still require the independently verified script and cannot masquerade as voiced approvals.

- **Rule lock:** Create a write-once lock per session via `render_gate.py lock` (`execution.skill_lock`) invoking the [single global Skill](global-skill-installation.md); never copy executable Skill snapshots into projects. On resume, compare the changed rules against the work in use and retain trusted unaffected decisions. Retain internally consistent older locks as provenance. Tampering or same-version drift blocks reuse. Both live visual routes validate the frozen G1 packet against current rules regardless of receipt age. Use `visual_gate.py recheck <original-plan.json>` to record a separate current receipt if needed. Keep the original intact. For scoped G2 and G5 work apply the [current gate to both packets](review-operations.md).
- **Style baseline (`design.approved_film_reference`):** Default to a viewed original trial still made for this episode (`kind=initial_style_reference`, `reference_source=current_episode`, `actually_opened=true` and an observation). An approved finished film needs [separate explicit permission for this use](#prior-episode-permissions) before opening it. Keep `method=frame_samples` and `purpose=appearance_only` for visual-only inspection. G3 sample validation still applies.
- **Adapter & phase receipts (`execution.entrypoint` + `render_gate.py run`):** Use `render_gate.py run <episode.json>` (positional episode). The adapter receives `--episode`, `--phase roughcut|sample|full`, `--shot-ids`, `--output`. Stop on a nonzero exit. A successful run records `rendered_unreviewed` or `rendered_internal_only`. Neither confers approval.
  - `roughcut` (`execution.roughcut_receipt`, `contract_version=2`): full voiced rough cut after G1; apply [moving animatics](quality-acceptance.md#moving-animatics-and-user-review) before user review.
  - `sample` (`execution.sample_receipt`): when applicable, the representative segment (for feed films, first build the 0–5 s [hook sample](viral-appeal-and-packaging.md#produce-and-test-the-hook-first), measured via `opening_hook.py` and cold-tested before expansion, including when G3 is inapplicable).
  - `full` (`execution.full_receipt`) requires G2 and all applicable expansion checks. Require the G3 pass, matching sample receipt and style comparison when triggered. Never bypass a blocking failure, design approval, opening test or authorization.
- **Google Flow route:** Follow [Google Flow production](google-flow-production.md) directly (`gemini_api_cli` via `scripts/gemini_api_cli.py` or `google_flow_web`, disk prompt ledger, `>= 1080p` / `1080p Upscaled`, `24 fps` CFR, paired `zh`/`en` records, configured local Mandarin clone (IndexTTS-2.5 or Qwen3-TTS) with `#5` polish / Edge English whole-track mastering, `google_flow_audit.py` + `check_episode.py` on both sibling editions).
- **Failure discipline:** Diagnose concrete causes before rerunning; never blindly repeat identical failing runs or invent unsupported wrapper gates.

### Native pictures for creator review

**Two approved scene versions in one shot.** For a layered Blender revision keep the previous packet and the current joint design separate. See [reusing original ranges](#reusing-original-ranges) before freezing the new G1. A previous approval cannot authorize a revised camera, lighting, geometry or material.

This applies to `controlled_3d` and to 3D shots in mixed episodes. Select a purpose in `execution.picture_sources` before assembling each phase. Use the current global lock, a new output and a new receipt. Preserve historic records. A change of purpose requires a fresh guarded invocation.

- **Private only.** Set `roughcut` to `{"purpose":"internal_diagnostic"}` for technical timing experiments with drawings or placeholders. The result is `rendered_internal_only`. It cannot qualify for G2, an attachment, a feedback link, a sample, a master or a delivery package. Do not use this value for other phases.
- **Candidate.** For each of `roughcut`, `sample` and `full`, use `{"purpose":"review","manifest":{"file":"qa/native-rough.json","sha256":"?"}}` with a distinct phase-specific manifest and its actual digest. Keep paths relative to the episode. Supply real returned motion before invoking the assembly adapter. Run the existing scene and creator still review first. Reuse unchanged source footage within its approved scope.
- **Manifest.** Use UTF-8 JSON with `kind=native_picture_timeline`, `schema_version=1`, current `episode_id`, `phase`, numeric `fps`, integer `frame_count`, `shots`, `sources` and `frames`. The ordered shots each contain `shot_id`, zero-based inclusive `start_frame` and exclusive `end_frame`. Cover the entire output without gaps or overlaps. Match rough and full shotbook times. Use local times for a sample. Each output frame has one pair such as `["dock", 151.25]` in the frames array. Use actual Blender frame numbers, including zero when the source starts there. A fractional position blends only its two neighbors. Keep real motion and justify intentional holds in the motion review.
- **Source.** Each entry names a unique `id` (e.g. `dock`), the shot's model `asset_id` and a `kind`. For `colab_blender` include `receipt` and `media`. For `blender_batch` include `job`. Each is a file and SHA-256 reference to actual completed work. A blend on the asset list alone is insufficient. Decoder checks require FFmpeg, ffprobe and Pillow. The adapter must assemble these same pictures, including any retiming. Use a native camera render for a different angle.
- **Inserts.** Use JSON null only at separate non-3D shot positions. A 3D shot cannot claim an insert waiver. For a creator-authorized 2D insert use the existing per-shot realism exception. Its `user_evidence` must reference a JSON record with `approved=true`, `scope=creator_review_and_output`, `episode_id`, `shot_id`, `medium`, `shot_sha256` from `picture_guard.exception_scope(episode, shot)` and `authorization` pointing to the original instruction by path and hash. Verify the creator actually granted this precise use. Never infer permission from approval of a 3D design.
- **Before sharing production footage** bind the successful receipt under `execution.<phase>_receipt` and run `python -X utf8 scripts/render_gate.py present <episode.json> --phase roughcut` (or `sample` / `full`). Only share the exact returned file after [appearance comparison](quality-acceptance.md#moving-animatics-and-user-review). This also applies to direct chat links and Orca attachments. Stage each master with its episode JSON. Controlled 3D textless variants must match the verified full timeline. Include the matching feed_package.py JSON in the QA directory for a derived vertical package. The command checks current inputs and decodes the output against the timeline. It sends nothing and grants no viewing, quality or publication approval. Missing evidence, stale bytes or internal flags require repair by production.

## 5. Sole entry for quality judgments

Quality checks, unreviewed gates, and failure closure live solely in [quality acceptance](quality-acceptance.md); visual rules in [visual system](visual-system.md); voice rules in [voice reference](voice-reference.md). An explicit user comprehension failure requires structural rework and cannot be offset by technical checks.

## 6. Check from export through actual platform completion

Enter platform composers only with authorization under [manual-click handoff](#manual-clicks-and-publication-review-handoff). Check final title, complete description, [supported tags](../skills/science-video-publishing/SKILL.src.md#3-platform-submission--handoff-rules), overlay occlusion, dense captions, and motion extremes on the actual target account.

Record preview surface honestly in `qa.mobile_preview` (`actual_device` or `desktop_platform_preview` with `platform`, `account`, `review_scope=target_platform`, `note`, and `reviewed_metadata_sha256` from `check_episode.platform_metadata_sha256(data, preview)` after real inspection). A browser phone frame is not an actual device; recheck whenever video, copy, or destination changes.

### Reusing original ranges

The existing three-to-four frame presentation limit applies to each family. Budget for the opening and at most three changed body shots. A checked opening may itself cover a change only when the approved first frame is in the new interval. For a representative still from a two-pack shot, set the background review's `asset_id` and record the layers of the pack actually visible in that still. Retain both sets of observations for the moving shot. Each multi-frame span must use more than one native time.

Use this option when retaining parts of one approved packed scene and adding inserts from a second pack in the same controlled 3D episode. Keep both files, with distinct asset IDs and hashes. Retain each original shot, mounting reference, model and layer binding. For revised shots append aliases bound to the same collection paths and roles in the new pack. Keep prior layer observations and describe the additional layers separately. List only packs used in each shot. This narrow option supports layered shots with a contribution from the approved original in every shot. It does not chain multiple historical versions.

1. Before G1, set `design.native_scene_reuse` to a relative `file` and `sha256` reference to the schedule. Supply `schema_version=1`, `kind=native_scene_reuse`, `episode_id`, `fps`, `previous_asset_id`, `current_asset_id`, the exact `previous_review` file reference and ordered `spans`. Each span identifies `shot_id`, `asset_id`, zero-based output `start_frame` and exclusive `end_frame`, and inclusive integer `first_native` and `last_native`. Use a separate span for each continuous approved interval. Include both native neighbors of fractional samples. Cover the whole film exactly once.
2. Follow the [visual gate](visual-gate.md) again on the new pack. Keep the original approval unchanged. The current packet must cover the combined G1, including the two file hashes and schedule. In addition to its checked opening, inspect an exported still in each changed shot. Identify the shot and actual source frame number on each still. If the family cannot fit the review set, separate it before commissioning renders.
3. Use both exact packet references in `execution.visual_reviews`. Set `visual_review_sha256` on every native source, including local jobs, to its own approved packet file digest. Colab receipts must already match that digest. In a sample manifest also record `timeline_start_frame` on each shot range for its original zero-based output offset. Never blend across a scene change or a hard cut. A changed scope, unreviewed pack, stale receipt or out-of-range neighbor blocks use.

## Delivery package and publication receipts

Deliver strictly to `delivery_scope`:
- `release_package` (default): narrated captioned HD video (paired `zh` and `en` for complete Google Flow films), title/description/tags, independently composed 3:4 and 4:3 covers, provenance/rights statement, acceptance & pending list.
- `video_only`: record `delivery_scope_note`, omit delivery covers (not the required internal visual-review cover), still deliver provenance and full-film QA.
- Single cover: set `requested_cover_keys=["cover_3_4"]` or `["cover_4_3"]`.

For public copy and an existing file commission, use [publishing scope](../skills/science-video-publishing/SKILL.src.md#1-entry--scope). Keep internal production notes out of audience copy. Preserve required attribution and disclosures.

### Move accepted and published videos

Apply the [destination and authorization rules](delivery-and-manifests.md#2-destination-and-authorization). Use the [manifest commands](delivery-and-manifests.md) for managed storage. Keep local work available when no transfer is commissioned.

### Manual clicks and publication review handoff

Use the [publishing companion](../skills/science-video-publishing/SKILL.src.md#3-platform-submission--handoff-rules) for account, platform, timing and handoff checks. Preserve explicit draft-only scope. Report a submitted or scheduled work separately from a confirmed publication. Never retry an uncertain submission automatically.

### Assign every public video to its matching Douyin collection

Use `operations.douyin_collections` in the [series profile](../config/series-profile.json). Choose one standing collection by the primary mechanism of an authorized public science release. Exclude private and personal work. Keep ordering unchanged and record the selection. New collections require specific authority.

### Cross-platform association, monetization and download controls

Only select authorized destinations. Follow [platform settings](../skills/science-video-publishing/SKILL.src.md#3-platform-submission--handoff-rules) within the granted scope and verify each visible setting before submission.

### Declare AI-generated content at publication

Follow [generated-content disclosure](science-and-rights.md#actual-publication-steps-for-generated-content-declarations) and record the setting actually observed on each authorized destination.

## Actual G1–G7 progression records

Hard gates (`H`) and calibratable starting points (`D`) come solely from [production policy](../config/production-policy.json). Optional diagnostic scores never override failed or unknown hard gates. Assign owners in `brief.roles` (one person may hold multiple production roles; independent review requires a separate person or fresh independent context).

| Gate | Required output / check | Unlocks | Return on failure |
| --- | --- | --- | --- |
| G1 | Selected question and duplicate evidence or verified commission, sources, causal steps, planned visuals, applicable voice preflight and independent review of the complete script | First authorized visual checks for the selected route | Research, script or visual plan |
| G2 | **Gate 1 (voiced moving animatic mid-review):** Approved preview set, working/final narration, aligned captions, complete shotbook and continuously watched and heard 1× voiced moving animatic clearing the Macro Three-Question Gate and Positive Aesthetic Rubric in full context | Final render expansion (or optional risk sample when needed) | Script, audio or shot order |
| G3 | Conditional representative sample with sound, captions, three scales and the complete risky relation. Keep the opening test before expansion even without a representative sample. | Only verified scope with `next_action=expand` | Art, action or sample |
| G4 | Full film export, audio stems, captions, editable project, provenance & asset manifest | Formal G5 acceptance | Corresponding process |
| G5 | **Gate 2 (final master acceptance):** 1× continuous watch-and-listen of final export + final mix + captions + phone-size covers (independent explanation & expression reviews, at least one actual audio inspection environment, technical & viewing-safety checks; no routine forensic-audit theater) | Delivery / release queue | Corresponding process |
| G6 | Locked release package, platform preview, [covers](visual-system.md#series-cover-consistency-at-publication), [collection](#assign-every-public-video-to-its-matching-douyin-collection), [settings](#cross-platform-association-monetization-and-download-controls), rights, [AI declaration](#declare-ai-generated-content-at-publication) and authorization | Authorized submission | Release package or settings |
| G7 | Creator-supplied or separately authorized evidence of live status, identity, time and requested checks | Verified publication record | Mark unverified details pending |

`qa.gates.G1..G7` reference existing QA (`not_reviewed`, `needs_changes`, `passed`/`pass`, `cancelled`) with reviewer, timestamp, scope, evidence hashes, and context digest. Later gates cannot backfill failed prerequisites; `plan` checks never pass G2. Where a child inspection record (such as `qa.shotbook.viewing`) has explicitly passed, a stale outer template container status (`pending`) does not block on its own.

- **G1→G2 timing:** G1 may use a [relative-stage plan](shotbook.md#g1-paper-plan-without-audio); before G2 acquire real working audio, time shots from it, and inspect picture and audio across the full timeline to verify adjacent-shot joins (what carried over, what changed, whether the referent stays recognizable).
- **Art progression across stages:** G2 uses the [color/composition thumbnail strip](visual-system.md#whole-film-color-and-composition-thumbnail-strip) (placeholders remain internal technical drafts, never style proposals under [actual design implementation](visual-system.md#actual-implementation-of-approved-designs)); when applicable, G3 validates [high-risk representative samples](visual-system.md#representative-samples-and-l2l3-calibration) and [complete-scene finish](visual-system.md#from-cover-finish-to-controllable-dynamic-scenes) (with [visual anchors](visual-system.md#visual-anchors-of-the-approved-style) and [actual assets](visual-system.md#from-visual-anchors-to-actual-assets) for authorized 2D); G5 verifies L3 encoding detail; G6 checks prerelease platform preview. Evidence follows [stage evidence for art methods](quality-acceptance.md#stage-evidence-for-art-methods).

## Capacity, cost and retrospectives

**G3 applicability.** Use `scene_context_guard.sample_required` for stage, full-render and delivery checks. Record explicit risks in `brief.sample_risks` and commissions in `brief.sample_required`. Keep applicable `validation_triggers`, 3D inputs, layered composites, marker dependencies, active sample decisions, original holds, pending risks, required G3 feedback and receipts. A false flag cannot cancel them. If none apply, omit the representative record or leave the template untouched. The G3 command then checks expansion prerequisites only and gives no sample approval. The same path checks G2, existing design approval, initial opening evidence, unresolved failures, provenance and permissions. Preserve the separate opening sample and earlier creator confirmations. A technical capture can precede its own verdict. G3 never adds a third complete review.

Classify works as `R` (familiar mechanism), `N` (new mechanism), or `B` (new style/benchmark) with identical hard gates. Only when series operations are commissioned, track daily G5 completions (`production_ledger`) and user-confirmed unique publications (`publication_ledger`) separately — never counting samples, drafts, failed exports, or duplicates; record unmeasured values as `null`. Reuse work logs/receipts for time, cost, and bottleneck diagnosis; never lower quality or purchase outsourcing without budget approval.

Group retrospectives into (1) production health, (2) explanation quality, and (3) platform performance (preserving native field names, denominators, windows, and collection times; keep private account/work evidence outside the public Skill). Map actual retention curves to published audiovisual times via [viewer retention](viewer-retention-design.md); compare matched cohorts and change one main creative variable per test round.

### Platform topic selection and data review

Conduct platform research only when commissioned, following [manual-click handoff](#manual-clicks-and-publication-review-handoff) and user-supplied outcomes. Record source, collection/update time, statistical window, work age, and denominators in private ledgers; distinguish `observed`, `missing`, `not_updated`, and `unknown` (`raw_display_values` + `field_states` in `platform_snapshots`). Never fabricate timezones, audience counts, or curves; keep conflicting module definitions separate and never interpret an unconfirmed 0 or retention dip as algorithmic suppression ([Douyin algorithm disclosure](https://trust.douyin.com/algorithm/)). Treat platform AI suggestions (`platform_research.ai_suggestions`) as untrusted external hypotheses to verify against scientific accuracy and media evidence. Feed films default to the [two-second hook](viral-appeal-and-packaging.md#win-the-first-two-seconds) bound in `qa.opening_hook`.

#### Export first, then reconcile the actual coverage

Start from authorized work-level exports before scraping detail pages. Verify actual sheets, headers, row counts, and last populated date (do not sum truncated hourly series as lifetime totals or merge mismatched cohorts). Keep exact observed time grids without interpolating missing seconds, equating final-sample retention to completion rate, or turning event visits into unique-person conversion rates.

#### Diagnose entry, promise and payoff separately

| Available signal | Inspect next | Do not infer |
| --- | --- | --- |
| High search traffic | Match actual queries to title, cover, first line, and answer; keep separate from feed cohorts | Aggregate retention equals search retention; stuff unrelated trending terms |
| Heavy drop in opening interval | Inspect frame-0 recognition/motion, audio onset, first visible event, and `opening_hook.py` on the published file | Low rate pinpoints a single defect without watching |
| Strong first 2 s, sharp drop right after | Check opening→promise→first-payoff bridge and what the next line adds | Louder frame-0 fixes a broken bridge |
| Good early hold, weak average/late retention | Inspect time to first verified payoff, dead stretches, and transitions | Hook alone fixes body; speeding up speech improves understanding |
| Large relative platform improvement | Pair with absolute value, baseline definition, and sample window | Relative gain means absolute benchmark passed |

Record `first_verified_payoff_s` only after inspecting actual published picture/narration (leave `null` until verified; never trust auto-generated chapters as ground truth).

#### Reconcile platform advice with dimension-level evidence

Log platform diagnoses/AI advice under exact displayed labels alongside supporting metrics, conflicting metrics, and missing definitions — never relabel praise or advice as causal proof. Separate displayed comment totals, unique IDs, root threads, replies, and distinct non-author commenters. Track text corrections separately across publication copy, burned-in captions, and audible narration on the actual observed version/interval (optional `scripts/platform_evidence.py` aligns exact-time samples and comment coverage locally without diagnosing causes). During authorized Skill maintenance, promote only generalizable fixes with synthetic counterexamples, keeping raw account data private.

#### Turn each useful review into a next-production change

Close the private research record with a short `next_production_brief` (`experiment.production_action`, `responsible_role`, `review_segment`, one primary variable, metric/window, alternative explanations). Integrate before the next G1 script and verify actual implementation at G2/G5 (keeping cold-view pass first); media verification and later audience effect remain separate.

## Completion definition for a benchmark and repeatability

Validate repeatability against `adoption_validation` in [production policy](../config/production-policy.json) only when building a series system (single-episode commissions do not require extra replication episodes). Export all derivatives from one master project (never download/re-encode published copies), verify streams with `ffprobe`, keep `source_ids` as referenced ID lists, keep `qa.release.authorization_status` distinct from package readiness, and record `actual_commit` only after a real Git commit.

## Whole-film coverage and expansion boundaries

G2 shotbooks must continuously cover `0` through the full audio track end. Before expansion (including G3 `qa.visual_frames.animation.next_action="expand"` when applicable), every blocking failure scoped `whole_episode`, `series_style`, or `segment` must be closed by actual recheck — local repairs (`repair_sample`), technical passes, or renaming cannot lift expansion blocks.

## From learning a reference to actual improvement

Apply [prior episode permissions](#prior-episode-permissions) first. With a permitted reference, (1) actually watch/listen to the reference interval (checking science and rights separately), (2) map the transferable method to the exact defect without copying media or breaking locked style, (3) test on the affected G2/G3 sample (maintenance-only runs keep methods as unverified candidates), and (4) compare before/after under matched conditions in the [art record](../assets/art-direction-template.md).

## E02–E07: Explanation design before refinement

Complete E02–E07 in the same G1 brief and explanation storyboard (no extra forms):

| Item | Output & check |
| --- | --- |
| E02 Audience starting point | Separate assumed knowledge, newly established knowledge, and out-of-scope; bind prerequisite sources |
| E03 Structure | Order prerequisites, key relations, conclusions, and conditions by actual `relation_type` |
| E04 Reasoning | Verify every “therefore” already presented its required change, constraint, or evidence |
| E05 Segmentation | Segment by comprehension tasks; pair preceding final state with next initial state |
| E06 Integration | Ending reconnects original phenomenon, mechanism, and answer without new concepts |
| E07 Expression | `expression_cards` states fixed vs changed visual actions and outcome; compare 2 low-cost plans only if `uncertain=true` |

G2 checks the voiced rough cut; G5 checks E08–E12 in [quality acceptance](quality-acceptance.md#autonomous-explanation-and-expression-review).

## Precise control and efficient iteration

Applies to authorized prototyping and rendering. Silent intermediates keep versioned inputs/outputs; once assembled into stage media, full voiced review applies.

### Action states and visible success conditions

State initial state, transitions, final state, fixed anchors, contacts, and visible failure criteria per shot before rendering. Use verifiable scientific observations for research and self-created visuals or authorized user capture for production ([original visual provenance](science-and-rights.md#original-visual-provenance-contract)); AI environmental shots are not mechanism evidence.

### Fixed baselines and evidence-based hypotheses

Preserve a traceable baseline and exact inputs each round, changing only design variables stated in advance. List coordinated changes explicitly; evaluate at matched scale against visible criteria rather than guessing from prompt edits. Image-to-video constrains framing/initial state but cannot guarantee contact order, fluid mechanics, or higher quality; panning a still is not generated motion.

### Conditional reuse of static evidence and fresh dynamic checks

Reuse static environment/tool provenance only when original records bind checksums/versions and nothing changed; recheck immediately on any change or frozen-entry requirement. Scope ordinary checks to files actually used (authored scene/helpers, models, textures, caches, executor identity) — do not recursively hash Python/NumPy or OS DLLs on routine previews.

Use a stable verified executor with per-job immutable parameters (on Controlled 3D Blender routes, default to Colab GPU `scripts/colab_cli.py blender-render` with [permitted fallback](blender-execution.md) only within its supported scope, never as a substitute for Colab still evidence). Measured comparison is required before claiming time saved; collect dynamic resource observations afresh each time.

Bind executor identity locally via controlled launch/lock evidence (preserving full fractional-second UTC timestamps without losing precision). Refresh resource headroom, service identity, queue ownership, and execution budget immediately before launch. **GPU utilization is telemetry, not a launch blocker:** never stall, wait for idle, or force CPU from utilization metrics or invented VRAM ceilings; refusals must cite a real requirement/OOM/fault. When no real resource blocker exists, proceed within authorization without inventing another resource approval step.

### Record normalization and incremental review

Use [change evidence](review-operations.md#change-evidence) for file-bound, per-lane comparisons and the original error details behind grouped findings. Normalize declared text-channel coverage once with `scripts/review_delta.py normalize-text`, triage stage context diffs with `scripts/review_delta.py compare`, batch and prioritize review findings with `scripts/review_delta.py triage`, and scope localized revision rechecks with `scripts/review_delta.py recheck-plan` (triage and scoping only, never automatic approval). Follow [impact-based review triage and scoped rechecks](quality-acceptance.md#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks): stop affected dependencies for P0 and missing prerequisites, reserve P1 for scoped sample review within existing authority, close P2 without an extra pass, leave unchanged verified work closed for polish and preferences, and avoid routing silent intermediates through full G1–G3 gates or creating needless silent intermediate encodes.

### Single submission and minimum recovery record

Save a durable minimum recovery record (task/candidate ID, frozen inputs/entrypoint, single-submission marker, executor, timestamp) before submission, then record service task ID promptly. On timeout/disconnect/unknown outcome, inspect queue/history/output read-only first — **Do not blindly resubmit** or switch directories to reset one-time locks. Distinguish proven non-submission (`known noPOST`) from `unknown POST`, persisting raw failure samples before raising errors.

### Segmented timing and controlled service reuse

Time pure inference strictly from inference start/end timestamps (label broader ranges as `service-task duration`). Separately record static verification, queueing, loading, inference, encoding, checks, review, and archiving. Authorized batches may reuse a compliant unchanged service/loaded model under single-submission checks; **Do not stop services outside your authority** or clear others' queues.

### Prioritize output review/feedback and archive

On 3D routes, archive reused editable assets to the designated NAS under [engineering shared asset library](engineering-blender.md). After any render completes, verify stream/file integrity and complete full-range visual and audio inspection before archiving. **Applicable voiced stages still require actual listening and independent review.** **Save the minimum recovery record and current media identity first**; lengthy archiving may run asynchronously without blocking review (never claim backup complete while pending).

### Stop hard failures and substantiate optimization claims

State hard-failure stop conditions before each round and halt futile seed/prompt sweeps when hit; propose a next bounded candidate only with new causal evidence. For recurring motion defects, escalate through [complete repair cycle](blender-execution.md#complete-a-repair-cycle-before-expanding) without degrading requested motion into stills. **Without comparative measurements**, never claim speed or quality improvements.

## Choose a comparison that separates explanations

When a question hinges on a misconception or competing explanation, pick an observable difference that actually distinguishes the rivals while holding confounding conditions trackable (e.g., equal starting temperature when contrasting metal vs wood heat-transfer feel). Record in existing `expression_cards` (`misconception`, `boundary`, `visual_action`, `inferable_outcome`) without adding extra stages.
