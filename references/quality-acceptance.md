# Quality Acceptance: References, Behavior, Evidence, and Return Conditions

Check project and execution records against the single active route under [SKILL.md's Route Isolation gate](../SKILL.md#route-isolation-load-only-the-active-route), then review applicable items below. Conclusions must point to current media/evidence; record technical checks and actual perceptual reviews separately.

## Director Review System: Macro Three Questions and Two Complete Gates

All science-video reviews operate under the **Director Review System (导演看片制, [current policy](../config/production-policy.json))**, preserving the four non-negotiable baselines (**real visual quality**, **scientific correctness**, **audio clarity and readable captions**, and **copyright/privacy/spend/offsite/publication authorization + private-voice local-only isolation + anti-forgery**):

1. **Macro Three-Question Gate first (宏观 3 问一票前置).** Start at normal speed with the actual phenomenon. Limit still and paper review to what can be seen or read.
   - ① **质感关 (`texture_and_finish`)** Compare the same scene with approved art and benchmarks. Check exposed interiors, section faces and local illumination at overhead, cutaway and through-window angles. A dark material or justified shadow can be correct. Whole-frame brightness cannot decide this.
   - ② **真动关 (`real_3d_motion`)** Follow the subject at 1×. For mechanisms name what drives what, where contact occurs and what changes. Reject substitute text, arrows, cuts or camera travel. Allow intentional holds that clarify the result. For other subjects test the phenomenon shown. Frame difference alone cannot establish action.
   - ③ **看懂关 (`layperson_comprehension`)** Can a first-time viewer identify the object and puzzle by 2 s? Would they stay by 3 s? After the explanation, can they retell the cause, conditions and result from the film? Verify the explanation against the evidence.
   - **Veto & anti-microscope rule:** Immediately report hard failures and stop only affected work. Once all three macro gates pass, **forbid** using a single-frame magnifying glass or frame-by-frame numerical curve hunting to invent new blocking defects.
2. **Compress standard review to two complete gates; abolish isolated short-window three-tier ping-pong and routine forensic-audit theater (两道完整关口，废除孤立短窗三层叠审与例行法证审计):**
   - **Gate 1 (`gate_1_voiced_animatic` — pre-final-render mid-review / 开正式精渲前唯一中审):** Continuously watch and listen at 1× to the complete low-cost **voiced moving animatic** (with working or final narration) once in full-film context — clearing opening, pacing, causal mechanism, and aesthetic direction in one pass before committing to final renders. Explicitly abolish slicing the film into 2–4 s isolated silent short windows for three-tier "science + expression + director" ping-pong review.
   - **Gate 2 (`gate_2_final_master` — final master acceptance / 成片终审):** 1× continuous watch-and-listen of the final render + final mixed audio + captions + phone-size covers once to lock delivery (mapped to G5 acceptance).
   - **Ban routine forensic-audit theater:** Do NOT demand that reviewers recompute full-directory 64-character SHA-256 manifests, compile HTML link inventories, enforce blind-review isolation timestamp locks, verify codec-level `canonical_yuv420p_md5`, or force dual-lane isolated blind reviews for localized minor edits. Routine review simply confirms the target media plays normally and matches the expected revision/project (keeping CLI integrity checks, private-voice local-only isolation, copyright/privacy/spend/release authorization, and backward-compatible regression scripts intact).
3. **Narrow P0 strictly to four 1× layperson hard failures (严收 P0 到普通观众 1 倍速肉眼 4 类硬伤):** Only 4 defect classes may be graded **P0** and block progress:
   - ① Obvious visual downgrade / cheap look / severe clipping-interpenetration / violent jitter / long static-PPT stretches (`visual_degradation_or_fake_motion`);
   - ② Fundamental scientific causality error that teaches the viewer a wrong cause-and-effect (`scientific_causality_error`);
   - ③ Core action unreadable, severe AV desync or essential speech masked to the point of incomprehension (`core_action_unreadable_or_severe_av_desync`).
   - ④ Copyright, privacy, or unauthorized spend/offsite transfer/publication (`rights_privacy_spend_or_release_violation`).
   - **Explicit non-P0 micro-defects (batch-only, zero standalone recheck windows):** Micro-defects such as a **0.3 s 1–2 px seam gap**, **non-focal peripheral edge nick**, **slightly fast local speed curve**, **temporary preview caption offset**, or **non-critical internal simplification** **must never** be graded P0 and **must never** open a standalone local recheck window — record them only as `batch_fix` polish folded directly into the next complete gate or final acceptance.
4. **Positive Aesthetic Rubric (审美正项标尺):** Guide primary review attention toward raising the finished film's viewing ceiling rather than local parameter attrition by checking four positive aesthetic pillars:
   - ① **First-3-second suspense hook (`opening_3s_suspense_hook` / 前 3 秒悬念钩子)**
   - ② **Core Aha slow-motion vs. fast-transition contrast (`aha_slow_fast_cadence_contrast` / 核心 Aha 慢镜快转反差)**
   - ③ **Composition & camera impact (`composition_and_camera_impact` / 构图机位冲击力)**
   - ④ **Premium material & lighting craft (`premium_material_and_lighting_craft` / 材质光影高级感)**

## Establish Traceable References First

**P0 veto on confirmed substitution.** Apply the [same industrial host checks](engineering-blender.md#model-sources-and-industrial-hosts) to project-built, reused and mixed assemblies, including neighboring hosts. Reject a confirmed toy or misleading proxy regardless of origin. A modeling method or absence of external models is no defect. Check the defining features visible in this view. Compare frame zero against the real photograph or the scoped [original engineering references](review-operations.md#original-engineering-references) for silhouette, construction, materials and scale. Missing evidence blocks acceptance even after a clean audit.

Pick structural, appearance, and motion references actually opened for this film's medium (recording source/version, purpose, and viewed intervals; keep rights separate and never impose legacy 2D painting on realistic/3D work). Compare exports side by side at comparable shot sizes for contours, proportions, contacts, and function; resolve unsupported claims and visible substitutions. Stop research once the key relationship, its limits and rights are adequately established.

With an approved style, verify the [actual complete composite against the design board](visual-system.md#actual-implementation-of-approved-designs) and [layer separation](visual-system.md#three-scale-form-and-production-detail) where applicable, plus [G2 delivery scope](production-checkpoints.md#actual-g1g7-progression-records). On Controlled 3D Blender routes, also check [scene background and spatial finish](engineering-blender.md#blender-backgrounds-and-spatial-completion).

## User-Viewing Versions and Internal Proxies

Internal rough cuts and stills locate issues only; user-facing samples for judging opening, rhythm, detail, and motion must run at target frame rate with genuinely continuous subject states. Check frame rate, dimensions, and unique motion frames separately — never disguise repeated stills as continuous animation. Fix known opening defocus, crude assets, or obvious stutter before asking the user to judge open choices, and report any missing viewing/listening capability honestly.

## HD Video Output

Formal renders, G3 samples, G4 candidates, and G5 deliveries require an HD target matching `design.output` (default `1920×1080` landscape, `1080×1920` when portrait is commissioned; short edge `>= 1080` on every route including Google Flow; honor higher explicit targets). Never silently downscale for speed or treat `native_720p_scene` as an exemption — 720p outputs remain internal proxies or export blockers only. Enlarging low-res pixels does not restore HD detail; verify native stream dimensions, SAR, rotation, and cadence via `ffprobe`, inspect master vs final encoding under [detail retention](visual-system.md#detail-retention-in-the-final-encoding), and deliver user-review files via [verified local links](../SKILL.md#local-review-links-and-bandwidth-conservation).

## Inspectable Items

Apply the medium's standards ([realistic](realistic-production.md#observable-standards-for-realistic-imagery), [Blender](engineering-blender.md), or [authorized 2D/covers](visual-system.md#visual-anchors-of-the-approved-style)). Independent reviewers inspect actual new media; unchanged in-scope assets may be reused.

| Item | Required check & evidence | Return conditions |
| --- | --- | --- |
| Real-video anchor (`real_footage` only) | Continuously watch source interval & export; verify user capture, authorization, phenomenon visibility, and rights | Still photo, AI clip, or third-party footage passed off as live action |
| Form & key structure | Compare sourced contours, proportions, connections, and detail across overview + close-up | Missing/wrong structure or placeholders in final picture |
| Orientation & structural logic | Map object left/right to frame left/right across front/side/back/section views | Flipped/mirrored/confused views that alter function or causal direction |
| Arrows & leader lines | Check sharp tip, continuous head/shaft, target, scaling, and motion extremes under [precision annotations](annotation-style.md) | Protruding shaft, cropped/blunt tip, tracking drift, or misread leader |
| Scene space & function | Check scale, support/contact, occlusion, and [audiovisual correspondence](production-checkpoints.md#match-each-sections-picture-sound-and-in-picture-text) | Floating/unsupported objects, occluded key event, or lost location |
| Lines & edges | Inspect hierarchy, joins, masks, and curves at native, zoomed, and phone scale | Ragged edges, broken seams, or abrupt line-weight jumps |
| Brightness & material finish | Check subject illumination, readable dark structure, light hierarchy, and material separation under [art direction](art-direction.md); on 3D routes enforce [general material standard](material-rendering.md) (`purpose=appearance`, never Workbench proxies, grouped lookdev) and [industrial studio standard](visual-system.md#industrial-product-studio-material-standard) | Underlit subject, lost dark detail, uniform plastic look, clipped highlights, stuck reflections, shimmer, or encode graying |
| Color & layers | Check value contrast, scientific color semantics, transparency, and cross-shot consistency | Subject/background confusion, lighting distorting variable meaning |
| Composition & hierarchy | Check full frame and phone scale for focus, framing, host anchors, and readable text under [non-text visual pointing and widescreen framing](animation-scene-design.md#non-text-visual-pointing-grammar-and-widescreen-aspect-ratio-framing) | Purposeless dead zones, `< 25%`-wide vertical "telephone-pole" framing in empty void, cropped actuator/key parts, repeated identical cutaway angles, or whole-frame shrink hacks |
| 3D spatial text (**3D routes only**) | Permit ONLY necessary compact spatial markers or authentic built-in diegetic instrument numeric readouts (`kind=instrument_readout`, `representation=physical_surface`) under [spatial typography](spatial-typography.md); verify non-text visual pointing carries identification cleanly; keep synchronized captions 2D | Any explanatory Chinese/English words, plaques, floating callout numbers, split-word letters, second caption strip, or unidentified same-metal CAD clutter where spoken parts cannot be pointed to |
| Text necessity & duration | Apply deletion test & readable hold under [body text rules](visual-system.md#body-auxiliary-text-use-and-hold); check attribution/disclosure placement separately | Corner scene headings, unreadable flashes, production excuses, or unfulfilled obligations |
| Cross-shot continuity | Watch with continuous sound for question/answer handoffs, anchors, and scale bridges | Broken orientation, reversed causal order, unintroduced visual teleports/mystery props, or premature results |
| Animation finish & boundaries | Watch normal-speed playback against narration: real state development, clean contacts, visible flow/gate action, outgoing layer cleanup, scientific limits | Stills/Ken Burns replacing process, invisible gas fog, occluded valve gates, decorative floating glowing rings/halos, ghosting, visible or causally impossible intersections, floating, or simulation sold as data |
| Narration explanatory role | Watch/listen end-to-end without script notes (and inspect the pre-render captioned beat board on 3D routes); restate answer and run the 1-second layperson pointing test per spoken beat | Self-talk over unidentified visuals, missing fixed-vs-moving reference frame, physics-subject mismatch (camera on stationary part while speech describes moving part), local details clear while main question/premises fail; ASR/tone/clean automated flags cannot excuse broken comprehension |

Static backgrounds and purposeful holds are valid; never add random filler motion to inflate movement.

## Subject Motion and Long Static Holds

The video must visibly advance the observation or mechanism over real playback time. Caption swaps, particles, Ken Burns pans/zooms, and hard cuts between stills are NOT subject progression.

**Optional diagnostic tool (`config/production-policy.json subject_motion.required_stages: []`):** Real visual motion, stutter, and hold quality are governed by independent full-range audiovisual review at G2, applicable G3 and G5 rather than a mandatory 9-field JSON form. When a team chooses to run `scripts/subject_motion.py <media> --regions <regions.json> --report <new-screen.json>` to locate low-change intervals (`3.0 s` no-progress / `1.6 s` reading review triggers), bind any submitted `subject_motion` record cleanly (and when submitted, `subject_motion` validates its fields and rejects confirmed whole-unit slideshows). Omitted or pending `subject_motion` tables emit only a non-blocking advisory warning and never block G2, G3, or G5.

Check active gate, viewing, audio continuity and presentation records before applying a sample exemption or reusing a pass. An explicit failure, unresolved blocker, missing evidence or inability to perceive the media takes precedence over positive flags. This includes G3 audio and text reviews even when no sample file is selected. Leave unused templates neutral and preserve verified historical resolutions. Distinguish a reviewer who did not listen (未听) from one who listened and heard no noise (未听见杂音).

Confirm the channels separately from actual playback. Use `capability: "audiovisual playback"` (or `实看实听`) for AV and `audio playback` for listening. A viewing may instead declare `visual_review_capable=true` and `audio_review_capable=true`. An explicit capability description must identify the required channels unambiguously. Keep findings such as “未听到旁白爆音” in the observation. A parent cannot contradict its own child about the version, scope, playback or capability. An inherited lane may report no new viewing or listening only under verified `unchanged_reuse`. Run the [same current gate](review-operations.md) on the preserved source and the candidate. Only a passing original full review can support unchanged ranges. A prior pass alone cannot close missing evidence. Keep historical reviews read-only outside the scope of reuse.

Bind `qa.*.viewing` to the real file and SHA-256, reviewer, capability, date and observation. For a complete pass record `method=continuous_playback`, `playback_speed=1`, `watched=true`, `heard=true` and one complete `ranges` interval starting at zero. Full aggregate coverage from separate segments or tracks cannot establish continuity. An audio stream establishes presence only. Verify actual audible narration and mix with at least one real listening environment. Dual devices are optional. Watch an intentional silent visual tail through the end. Listening may end at the actual embedded audio end if speech finishes cleanly and the remaining silent picture lasts at most 5.0 s. A shorter narration stem cannot shorten a longer final mix.

### Moving animatics and user review

Distinguish internal narrated storyboards from user-facing moving rough cuts. A rough cut sent for rhythm, motion, or viewing feedback must represent required subject actions and joins across the timeline (simplifying geometry/materials is fine; prolonged still boards or loop hacks are not). Inspect actual source coverage (native frames vs held frames/loops) before handoff; keep intentional comparison freezes purposeful and return known missing action to its owner before asking the user again.

For `controlled_3d`, simplify subdivision, light samples or render resolution within the stage rules while retaining the actual modeled subject, its setting, material cues, depth, contacts and camera. Software-drawn motion studies, flat sections, stills on planes and projected contours stay `internal_diagnostic`. Captions, an approved layered background and local indicators may support the rendered subject. They cannot take its place, including inside a cutaway.

Before a creator sees any production motion candidate, use [the native timeline](production-checkpoints.md#native-pictures-for-creator-review) and `render_gate.py present`. Compare each shot of the returned file with the actual approved stills at comparable scale. Check the first and last state of each action, intermediate geometry, depth order, contact, material and setting. Record the file hash, frame numbers, differences and remaining limits. A receipt, a plan marked 3D or optical similarity cannot approve the look. Repair a mismatch internally. Never request creator approval of a diagnostic to fill a missing production review. Keep G2 pending if actual full-range visual and audio inspection is unavailable.

During the existing muted hook and rough-cut checks, follow one subject from use through the reveal and back. Pause at the first point where the viewer loses the place, the tracked edge or the cause. Compare frames on both sides of the cut. A clear opening and closing cannot rescue an explanation that floats against a gradient. For the risk sample and final [composite review](visual-system.md#layered-environment), inspect the start, largest reveal or tightest crop, end and adjacent cuts in each applicable output. Look for sliding contact, exposed seams, rotating light, implausible glass, detail shimmer or an unexplained direction flip. Check a fixed insert for registration and readable change. Recheck repairs across actual motion frames and sound. Keep existing approval scope and triage by actual impact.

### Cadence review

For new animated explanations, use the full voiced rough cut at G2 ([target-fps animatic for controlled 3D](blender-execution.md#rendering-cost-and-scheduling)). Inspect the full cut cold before reading the plan (continuous 1× watch and listen). Repeat on affected samples and the final export.

1. Mark the first rushed or confusing interval. Can the viewer follow the driver through contact and read the result before the next move? Check secondary stops for drift, transition blur for spill and resets for impossible substitutions.
2. Reconcile every major action against [shotbook rows](shotbook.md#cadence-records), `timing.json` and [tier limits](animation-scene-design.md#variable-cadence-motion-choreography). Record timecodes and actual rates showing 4×–5× contrast, each post-action Dwell Hold and each secondary viewing interval. Verify the one or two speech gaps against dry voice and synchronized material sound in the mix.
3. Keep the commissioned slow explanation, fast transitions, holds, braking and designated speech-free Foley. Repair unmet mandatory conditions in scope and recheck the affected sequence and joins. Missing records stay pending. Timing or Foley deviations alone do not establish P0. Use category 3 if the decisive action becomes unreadable or masking prevents comprehension.

## Orientation Mapping and Graphic Reuse

Fix object identity, viewpoint, and left/right mapping first; recheck after mirroring, sectioning, or pose reuse. Reuse versioned annotation components under [tips and head–shaft joins](annotation-style.md#arrow-tips-and-headshaft-joins), verifying scale, occlusion, and extremes.

## Reviewers and Viewing Safety

Record actual capability and coverage. Offline methods (`frame_and_audio_inspection`, `separated_av_inspection`, `segmented_av_inspection`), isolated frames, waveforms, stream scans, silent inspections and incomplete playback can locate defects only. Mark unperceived work 未审 and retain the valid part without a qualified sign-off. Keep [review links private](../SKILL.md#local-review-links-and-bandwidth-conservation).

- **Flash / luminance safety:** Eliminate unnecessary rapid high-contrast flashes and inspect the full composited timeline; leave unverified if full-timeline inspection is unavailable (never make medical safety guarantees).
- **Potentially disturbing imagery:** Review affected intervals, adjoining cuts, hook, covers, and thumbnails at normal speed + frame-step at cuts/masks under [disturbing-imagery rules](visual-system.md#handle-potentially-disturbing-imagery) to ensure zero unintended exposure (including zero peeled/carved human skin) and readable scientific cues.
- **User review evidence:** Genuine user review on exact current media/ranges counts for its reviewed scope; never fabricate assistant listening when audio perception is unavailable.

## Risk-Based Rechecks and Evidence Reuse

Keep checks proportionate to the commissioned explanation, stage, shot scale, and concrete risks. **Do NOT invent engineering-simulation tolerances, microscopic gap/zero-intersection demands, arbitrary part-count rules, or per-shot manual frame quotas.** Judge scientific accuracy and visible readability at intended display scale; use tolerances only when explicitly commissioned or tied to a sourced quantitative claim.

- Maintain ONE canonical timeline and observation set per responsibility/version: one genuine full-range audiovisual inspection can satisfy multiple QA items within that responsibility/version, and derived views (`spans`, `semantic_units`, `object_result_review.units`) do not require reinspecting the film per form field. Consolidate defects into one prioritized repair packet.
- Run standard review at the **two complete gates** (Gate 1: full voiced moving animatic before final renders; Gate 2: final render + final mix + captions + phone-size covers). Never slice the film into 2–4 s isolated silent short windows for three-tier ping-pong review, and never open standalone local micro-recheck windows for non-P0 micro-defects. Use pausing or a 2×2 chronological motion-transition contact strip only when verifying a genuine P0 repair (such as broken destructive physics or severe clipping) — never as a single-frame magnifying-glass hunt to invent new blockers after the Macro Three-Question Gate has passed.
- Run technical checks at the deepest applicable entry (`delivery` for local delivery; `publish_ready` only for release) and avoid redundant silent intermediate encodes, repeated probes of unchanged verified files, or routine forensic-audit theater (no full-directory 64-char SHA-256 recomputation, HTML link inventories, blind-isolation timestamp locks, or codec-level `canonical_yuv420p_md5` demands during routine review).

### Impact-Based Review Triage, Minor-Defect Batching, and Scoped Rechecks

Use the [review records](review-operations.md#change-evidence) for P3 advice, pending evidence, pending samples, error details, two-round root cause analysis and actual component comparisons. Show permitted evidence during review under the [creator display rules](../SKILL.md#local-review-links-and-bandwidth-conservation).

Always answer the **[Macro Three-Question Gate](#director-review-system-macro-three-questions-and-two-complete-gates)** (质感关 / 真动关 / 看懂关) at 1× whole-film view first, and evaluate the **Positive Aesthetic Rubric** (前 3 秒悬念钩子, 核心 Aha 慢镜快转反差, 构图机位冲击力, 材质光影高级感). If all three pass, all applicable requirements are met and no evidence gaps or actual hard failures remain, pass cleanly without magnifying-glass or curve-hunting blockers. Ordinary shorthand, natural overlap and taste alone need no correction or grade. Do not search for hypothetical defects, alternate readings or extra sources to fill a report. For a concrete concern use the existing shot, time or clause, observation and dependency. Answer **yes**, **no** or **unknown**.

1. Could the audience infer a false scientific relationship, direction, cause or limit?
2. Is the defect visible or audible at normal speed at delivery width or on a phone? Check the actual composition, including captions and sound where relevant.
3. Does it make the central action impossible, conceal the decisive cue or break understanding?
4. Do the materials actually used, their provenance, permissions or release conditions put this use at risk?

**P0 — strictly limited to four 1× layperson hard failures (stop only affected work).** Only these 4 classes may be graded P0: ① obvious visual downgrade / cheap look / severe clipping / violent jitter / long static-PPT stretches; ② fundamental scientific causality error that teaches the viewer a wrong cause-and-effect; ③ core action completely unreadable or severe audio-visual desync or core speech masked beyond comprehension; ④ copyright, privacy, or unauthorized spend/offsite transfer/publication. Give the location and evidence, and state exactly which of the four hard failures occurs. Track wrong versions and unmet hard conditions as requirement holds. Keep missing required evidence pending for the affected use. An unlocated opinion or magnifying-glass micro-defect cannot justify P0 or a whole-film repair.

**P1 — fold into the next planned complete gate or authorized sample.** Name a specific cue at risk and its range. Carry that question into the next planned complete gate (Gate 1 voiced animatic or Gate 2 final master) or already-scheduled authorized sample — never add an isolated 2–4 s silent short-window review round, standalone local micro-recheck window, or speculative fix. Check the actual media at delivery width and phone size with applicable sound before accepting or expanding the affected material. Record gaps honestly. Escalate demonstrated hard P0 harm or close the question on that evidence.

**P2 — close directly or batch into the next complete gate (`batch_fix`).** Micro-defects that fall outside the four P0 hard failures — including a 0.3 s 1–2 px seam gap, non-focal peripheral edge nick, slightly fast local speed curve, temporary preview caption offset, or non-critical internal simplification — **must never** be graded P0 and **must never** trigger a standalone local recheck window. Keep a concise `batch_fix` note if helpful so the team folds it effortlessly into the next complete gate or final acceptance, or close harmless observations directly with no extra measurement, evidence hunt, or resubmission. Existing P3 aesthetic/polish advice stays optional.

| Scope | What to do |
| --- | --- |
| Escalator | Skip unshown, unclaimed maintenance access and cover fabrication. A naturally passing post needs no action if the roller stays trackable. If tracking is genuinely uncertain, check the scheduled motion sample. A plate cutting through the roller's working path breaks the step motion even under a cover (P0). |
| Metro plug door | Correct a reversed force or a missing causal link where it changes the answer. Keep clear spoken shorthand such as “门往里收了一点”. Recheck the changed explanation, dependent outcome and joins only. |
| Keyless propeller | A view of the stern, shaft and hub can establish the installed assembly with a blade partly hidden. Compare the overall form and mounting against the real reference. Only the later explanation needs to show the claimed interface clearly. An unreadable decisive action there is P0. |

**Handoff and batching.** Report P0 immediately. Continue independent ranges and mark unreachable portions `unreviewed` with a `resume_breakpoint`. Reviewers never edit the work. Keep initial reviews isolated until complete. Then combine the two reports once by cause, owner and affected scope. Send each necessary fix once. Existing `batch_fix` notes may accompany an already planned edit. Neither recurrence nor optional advice opens a repair. Escalate only demonstrated cumulative harm.

**Scoped rechecks, verified evidence reuse and retries**
   - Use `scripts/story_gate.py draft <new> --base <prior>` and `scripts/review_delta.py recheck-plan` for local edits. Independently recheck changed clauses or ranges, affected dependents and adjacent joins in the relevant lane only. A version label or Skill update alone never restarts a cold read or an approval.
   - Reuse unchanged segments/pauses only when their exact hashes and prior independent review evidence remain verifiable; never reopen an unchanged verified version + scope or start a new round for optional preferences, and never copy prior conclusions into an unverified fake full review.
   - If the same defect remains unresolved on recheck (`halt_blind_retry`), consolidate the root cause and concrete method/owner change and stop blind retries—never auto-pass or loop without a causal change.
   - For local edits reuse only verified unchanged evidence mapped to the candidate. Independently recheck affected responsibilities, intervals, dependencies and joins at 1×. Identify old and new versions, actual observations and inherited ranges. Require complete evidence for both final responsibilities. Recheck the entire work for timing changes, global remix, major revisions or uncertain continuity. See [change evidence](review-operations.md#change-evidence). Preserve approvals within their original authority.

## Evidence from Samples to the Whole Film

Standalone 3D asset tasks follow [asset-task scope](engineering-blender.md#scope-of-asset-only-tasks) (no forced narration or G3). When [applicable](production-checkpoints.md#actual-g1g7-progression-records), G3 representative samples cover whole-object orientation, key detail, a complete high-risk relationship (`selection_mode=risk_relation` binding full `expression_card_ids` + `step_ids` + `scope_note`, or legacy `full_chain`), and neighboring continuity with real narration/captions. Full films still require complete full-range watching/listening and risk-based detail checks (minimum record: export version, shot/time, item, reference, observed gap, repair/recheck). Resolve known blockers and required checks before formal handoff; if the user says the whole film is incomprehensible, retain the failure and repair the full script/premises first.

## Records and Technical Checks

Applicability follows task scope (`video_only` skips delivery covers, not the internal visual-review cover; local `delivery` skips platform checks). Keep `qa.visual_frames`, `qa.audio`/`narration` (`final_export` vs `short_sample` vs `pending`), `qa.comprehension` (`editor_reviewed` vs genuine `audience_checked`), `qa.topic_alignment`, `qa.shotbook`, `qa.mobile_preview`, and `qa.reviewed_sha256` honest and current; never refresh hashes to fake re-review.

- `scripts/check_episode.py` (`--stage plan|G1..G7|covers|delivery|publish_ready --report <new.json>`) validates structure, stream decode, dimensions, copy limits, and digests offline (exit `0` pass / `1` blocked / `2` error) without certifying science, art, or voice quality.
- `scripts/check_reference_system.py` checks Skill structure/config/links only.

## Handling Failures

When defects appear, return to the responsible stage, revoke stale passes on that version, and preserve pre/post-repair evidence. Whole-film expression failures return to storyboarding + representative verification; whole-batch user rejections freeze deliverability until root causes are repaired across dimensions.

Work through defects cleanly:
1. **Locate:** Bind exact feedback, version, and interval; check other actual uses of the same failing input when relevant.
2. **Repair.** Resolve P0 faults and missing prerequisites before dependent work. Test P1 risks in scope before prescribing repair. Close P2 and leave preferences optional. Keep approved inputs and versions. Respect [commission scope](production-checkpoints.md#3-stage-progression-and-representative-samples).
3. **Recheck.** Follow [impact-based triage and scoped rechecks](#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks): compare old and new at the same event, timecode, and display size; state the cause and visible change as fixed, improved, unchanged, or worse; and recheck modified intervals, affected dependencies, sound cues, and adjacent joins without re-reviewing unaffected verified ranges on intermediate candidates. Consolidate minor fixes onto the designated final G5 export, which still requires full-duration visual/audio inspection and at least one actual audio inspection environment (physical headphones + phone speaker dual listening remains an optional recommended human check). If an issue remains unresolved across attempts, halt blind retries and escalate root cause and method change; partial improvement never clears a blocker.
4. **Retain lesson:** Promote generalizable rules + regression tests to the Skill while keeping private feedback/media in the project.

### Register User Feedback Item by Item and Keep Dimensions Separate

Reconcile every creator comment, correction and reproducible self-check against its private source in the original issue, using [review operations](review-operations.md#change-evidence). Preserve failed dimensions, affected version and repair history. Keep understanding, science, art, animation, sound and layout independent.

- Use `contract_version=1`, `origin=user` or `origin=self_check`: bind `source_ref`, `original_feedback`, `media_version/media_sha256`, `scope`, `scope_kind` (`segment`/`whole_episode`/`series_style`/`static_direction`), `time_range_s`, `applies_to_gates`, itemized `dimensions`, `what_changes`, `repair_time_range_s`, `repair_artifacts`, `retest_evidence`, and `skill_update` (`rule_change`/`execution_fix`/`pending` + regression receipt when rules changed).
- `retest_evidence` binds `feedback_id`, `media_sha256`, `feedback_context_sha256` (`scripts/feedback_guard.py`), `scope_mapping`, actual covered `ranges` (`whole_episode`/`series_style` requires continuous whole-media 1× playback; only `static_direction` may close with a decodable repaired still covering static visual dimensions `art/static_art/layout/composition/color/lighting/material/detail/style` and `ranges=[]`), `reviewer`, `independent=true`, `actual_viewed=true`, and for motion `heard=true`, `method=continuous_playback`, `playback_speed=1`, and per-dimension `dimension_results`.
- Migrating legacy `visual_frames.failures` rows uses `resolution.binding_version=2`, matching `feedback_id`, and `stage_checks.legacy_failure_sha256(original_failure)`. G3 repair rechecks (`representative_repair`) lift expansion blocks only; G5 still requires full-episode review. Keep Skill commits, sync, and media validation reported separately.

## Full-Quality Diagnostic Scores and Internal Explanation Review

Optional 0–5 five-dimensional diagnostic scoring (`production-policy.json`: Understanding 30, Art 25, Action/Camera 25, Sound 15, Captions/Packaging 5) helps locate gaps only — no minimum score threshold exists and empty scorecards never block stages.

Internal explanation review separates two responsibilities under [autonomous explanation and expression review](#autonomous-explanation-and-expression-review):
- **Explanation review:** `qa.explanation_logic` (G1 paper logic) and `qa.explanation_review` (G5 final export — question, premises, reasoning, boundaries, integration).
- **Expression review:** `qa.expression_plan` (optional G2 paper planning reference; omitted/pending plans emit an advisory note while actual shotbook/roughcut review governs) and `qa.expression_review` (G5 final export — whether those relations actually appear in picture, action, and sound).

At G5 both bind `actual_information_only=true`, `independent_of_generation_context=true`, `media_sha256`, reviewer capabilities, `understanding_goals` (`answer`, `relationships`, `transfer`, `boundaries`), per-step `steps[]` evidence across all mandatory scope, and empty `unpresented_assumptions` on pass. The two G5 reviewers must NOT inherit each other's viewing or first impressions. Record first confusion during cold first inspection. Apply the [four impact checks](#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks). Apply category 3 to masking that makes core speech unintelligible. Creator rejection stays binding. No outstanding risk or evidence gap can pass G5.

### Human comprehension and mandatory return conditions

**Automated screening passes carry ZERO weight toward human watchability, comprehension, or cinematography.** Passing `colab_cli.py audit-blend` (high triangle counts, clean bevels, zero blocking issues), `opening_hook.py` (`flags=[]`), `retention_timeline.py` (`flags=[]`), `check_episode.py`, or noise-free Cycles lighting checks ONLY confirms minimum technical hygiene—never that a real human viewer can understand the story or follow what is happening on screen. Never rationalize shipping an incomprehensible or poorly framed film because technical flags are empty.

Use the four impact checks above. A wrong version or unmet creator requirement holds the affected delivery independently of its grade. Production thresholds alone do not establish audience harm.

1. **Self-talk / unidentified CAD clutter:** Voiceover names components, passages, or state changes while the picture shows a crowded same-metal cutaway (e.g., brass-on-brass or steel-on-steel) with no active-part spotlighting, ghosting, or role color/finish contrast—failing the [1-Second Layperson Pointing Test](viewer-retention-design.md#explain-like-a-human-two-part-mental-model-and-strict-referent-lock).
2. **Frame-of-reference or physics-subject mismatch:** The film dives into internal forces/pressures without establishing *what stays fixed vs. what moves*, OR the camera focuses on a stationary component while narration describes a different moving surface.
3. **Telephone-pole / empty-void 16:9 framing:** A slender vertical mechanism occupies `< 25%` of a 16:9 widescreen frame stranded in empty blank void across consecutive shots without recognizable host anchors, diagonal framing, horizontal comparisons, or genuine shot-scale variety ([widescreen aspect-ratio framing](animation-scene-design.md#non-text-visual-pointing-grammar-and-widescreen-aspect-ratio-framing)).
4. **Cropped actuator, occluded port gap, or invisible flow direction:** Narration describes pulling a lever, pressing a pedal, turning a dial, shutting a port, or gas/liquid rushing through a passage, while the driver is cropped off-screen, transparent walls blur out the gap, or flow is invisible faint fog instead of discrete directional motion.
5. **Decorative sci-fi crutch or unintroduced mystery prop:** Arbitrary floating glowing toruses/rings, neon energy halos, or sudden teleported white/abstract comparison blocks appear without physical motivation or visual introduction.
6. **Lost spatial context.** Reject a toy set, single flat card or vanishing support masquerading as a [layered 2.5D environment](visual-system.md#layered-environment). A supported precision studio may be dark. Verify both setting layers and the readable subject.
7. **Unintelligible macro.** Reject a disorienting crop, a staged separation presented as working transmission, a contact hidden by blur, a camera crossing solid geometry or a missing handoff to the result. Judge the frame and its neighbors regardless of focal length.
8. **Crude Primitive, Toy-Appliance, or Solid-Noodle Field Substitution (`积木家电 / 白鸡蛋人头 / 塑料面条声波`):** Forcing fluids, weather, acoustic waves, heat streams, humans, or consumer-appliance exteriors into procedural Blender primitives — e.g., blue trapezoids with matchstick lines for car windshields, white soap-bars for printers/AC units, egg-head mannequins (`toy_mannequin_standin_detected`), or solid plastic noodles/bars for sound waves and airflow (`solid_field_noodle_detected`) — instead of routing Type-B/C physics to `google_flow` realism + CG optical/particle/2D field layers.
9. **Bypassed Human Sample-Frame Gate or Blocked-G5 Promotion (`盲跑批产 / 带病入库`):** Dispatching multi-episode parallel renders without creator visual sign-off on 3–4 full-resolution `1920×1080` key sample stills + unified dark cover, or promoting an episode with a `blocked` G5 receipt or unauthorized light-palette cover into `release-candidate`.
10. **Truncated ending (`收尾戛然而止`):** The last spoken word lands `< 1.0 s` before the cut (measured from the audio by `retention_timeline.py` as `abrupt_ending_tail`, with `--narration` when music or foley runs to the end), or the final shot cuts mid-action (key still turning, camera still travelling). A typed `ending.answer_time_s` that yields a passing `answer_to_end` never clears this; watch the last 5 s at normal speed before handoff.
11. **Self-declared timing used as proof:** Any QA verdict whose only evidence is a value the producer typed into the ledger (answer time, setup payoff time, cut time) rather than a measurement of the export. Ledger values locate review points; measurements and normal-speed viewing decide them.
12. **Silent Mandarin voice downgrade (`中文旁白擅自降级为非克隆音色`):** Any Mandarin episode synthesized or promoted using `edge-tts` (`zh-CN-YunxiNeural`) or any other non-clone TTS instead of the creator's local `#5` voice clone (`local_indextts2` or `local_qwen3_tts_clone`) without an explicit user-authorized `narration.voice_override` blocks G2, G5, and `release-candidate` promotion (`check_episode.py`, `google_flow_audit.py`, `deliver_episode.py`).
13. **Disjointed Discourse / Visual-Driven Fake Question.** Adjacent lines skip the solution, switch the central problem or force a question just to introduce the next shot or part.

## Using Stage-Evidence Checks and Their Limits

`check_episode.py` stages: `plan` (structure only), `G1`–`G7` (gate + prerequisite digests), `delivery` (local completion through G5 + full decode), `publish_ready` (adds G6 previews/declarations/authorization). Record actual ranges in seconds, exact file/hash and [continuous playback or verified scoped reuse](review-operations.md#change-evidence). Require at least one [actual listening environment](voice-reference.md#listen-separately-to-source-audio-and-the-final-mix). Real-footage anchors apply only to shots using `real_footage`; human audience feedback is strictly optional (`not_run` by default, zero synthetic participants).

## Levels of Fine Finish and Itemized Evidence

Target finish is `L3` (`production-policy.json quality.finesse`): `L0` broken, `L1` crude, `L2` solid with reference gaps, `L3` matches approved reference finish across static (`A01`–`A10`), motion (`D01`–`D08`), and integration (`I01`–`I05`) under [positive standards](visual-system.md#positive-completion-standards-for-finely-finished-2d). All three dimensions must independently reach `L3` (no averaging); mark `not_applicable` only with genuine reason (`A07`, `D06`, `I05` depend on film needs). Unverified items stay `pending`. Benchmark qualification requires L3 + repeatability under [benchmark completion](production-checkpoints.md#completion-definition-for-a-benchmark-and-repeatability).

## Stage Evidence for Art Methods

Connect visual checks to existing stages without new gates or duplicate approvals (record notes in [art record](../assets/art-direction-template.md) and bind every referenced image/strip/manifest individually as `{file, sha256}` in `qa.gates.<stage>.evidence`):

| Stage | Evidence & scope | Existing QA binding |
| --- | --- | --- |
| G2 | Whole-film color/composition thumbnail strip + complete voiced rough cut | `qa.expression_plan.evidence`, `qa.shotbook.note`, `qa.gates.G2.evidence` |
| G3 | When applicable, high-risk representative sample + three-scale stills (`whole_scene`/`object_midshot`/`mechanism_closeup`) + continuous action | `design.keyframe_scales`, `qa.visual_frames.animation.scope_note`, G3 evidence |
| G5 | Complete final encode vs master & covers (at full size + phone scale), itemized A/D/I evidence | `qa.visual_frames.finesse`, G5 evidence |
| G6 | Authorized target-platform prerelease preview (occlusion + detail) | `qa.mobile_preview.note`, G6 evidence |

Save new per-stage snapshots (`art-G2-v1.md`, `art-G3-v1.md`, `art-G5-v1.md`) rather than mutating earlier passed snapshots.

## Autonomous Explanation and Expression Review

Both G5 responsibilities cover the designated export independently of generation context. Use only what the viewer knows at each point, recording the first breakdown and any inherited scope.

| Check | What to verify | Repair on failure |
| --- | --- | --- |
| E01 Goal & E06 closure | Restate the question and answer from the film alone under [whole-film direction](viewer-retention-design.md#direct-the-whole-film-before-polishing-its-parts). For a [visual puzzle](viewer-retention-design.md#follow-one-subject-through-the-proof), can you identify what you followed, which action changed the outcome and how that explains the opening? | Locate the first lost reference, missing cause or unresolved comparison and repair the affected span under the existing review rules |
| Opening hook (0–5 s) | Frame 0 moving & recognizable, 2 s object + tension, payload within [canonical timing](viral-appeal-and-packaging.md#the-opening-beat-sheet), natural entry | Return to [hook lab](viral-appeal-and-packaging.md#run-the-hook-lab-at-g1); fix shot/line, never speed speech |
| Opening→body bridge | Normal-speed watch through first body payoff: why looking here, scale/object link, advancing rather than restarting | Repair adjacent shots/bridge; dissolves/music cannot fix broken logic |
| Animated cadence | Independently locate the change, pause and audible material cue on cold playback, then verify [rates, holds and gaps](#cadence-review) against the cut | Log the first failure by timecode and return the affected passage for retiming |
| Narration continuity | During the assigned viewing, can a newcomer follow the problem, action and outcome in context? | Restore a missing link that changes meaning. Leave understandable phrasing alone. |
| E02–E05 Premises & reasoning | Prerequisites precede use; no leaps; continuous progress toward answer | Add missing link/premise; remove dead branches rather than adding “所以” |
| E07–E09 Key picture & path | Core picture carries the visible change/comparison; viewpoint/scale changes preserve orientation | Show real state change and anchors; teaching scans must not fake event order |
| E10–E12 Channels & limits | Narration guides, picture proves, captions match accurately; analogies/models state boundaries and avoid core misconceptions | Align timing, state limits clearly, resolve ambiguity visually |

Complete new films also run the [scroll-viewer appeal check](viral-appeal-and-packaging.md#scroll-viewer-appeal-check) (frame 0/1 s/2 s muted & voiced, ~8 s promise, swipe-risk timestamps, late answer + clean fast ending, promise honesty) with the bound cold 2 s test in `qa.opening_hook` (G3 sample, G5 final). Text purposes follow [visual system](visual-system.md#visible-text-purposes-and-production-excuses); whole-episode voice tone and continuity follow [voice reference](voice-reference.md#whole-episode-narration-continuity).

## Probe understanding without inventing an audience test

When a conclusion could be parroted without understanding, apply a brief nearby-condition diagnostic inside `understanding_goals.transfer` / `boundaries` using only premises the film presented (e.g., larger shoe area alone cannot establish lower pressure without knowing load). Optional when unhelpful; never an audience test, quiz, or extra gate.

## Declared independent-review identity checks

Use distinct actual reviewer identities for both G5 responsibilities, including human and mixed reviews. Match each viewing to that reviewer. Preserve task and session IDs where available. Never rename a reviewer, share one playback record across lanes, or relabel historical receipts to force a pass.
