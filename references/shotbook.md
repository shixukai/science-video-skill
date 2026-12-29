# From finished audio to verifiable per-shot records

Record per-shot structure in `shots[].shotbook`. For controlled 3D, use the action and proof already recorded here to [plan rendering across connected shots](blender-execution.md#rendering-cost-and-scheduling). Gaps are fine during G1 planning; complete and bind actual media before delivery.

## Audio first without sacrificing the picture

Start from the continuous explanation in `narration.script_file`, split by comprehension task, and time shots from actual recorded narration (never guesses or fixed 4–6 s cuts). Each shot's `narration_exact_text` must concatenate in shot order to reconstruct the full script (ignoring whitespace; `""` for wordless observation shots with `silence_reason` and `beats: []`). Record `start`/`end`/`beats[].at` in finished-timeline seconds, `subject`, `action`, `framing`, `claim_support`, `motion_purpose`, and current `narration.audio_sha256` (realigning beats and re-listening after any audio edit).

## Cadence records

For each new animated explanation, tag every major shot and action using the [three tiers](animation-scene-design.md#variable-cadence-motion-choreography). At G1 include tier, planned motion, dwell and speech gap in relative phases and script notes. Once audio is timed, use ordered `shots[].shotbook.cadence` rows in finished seconds. Carry the same event times into `timing.json` by shot ID and row order. Keep the supporting 1× reference and sound cue on the action card.

- Each row has `tier`, `start` and `end` for the active interval. Split a shot into multiple rows when the tier changes. Keep rows and their holds inside the shot without overlap.
- For fast travel add `speed_x` and `shutter_deg`. For a secondary brake record only the settled viewing interval after travel.
- For slow proof add `speed_x` and `dwell_s` beginning at `end`. On the one or two principal reveals also add `foley_s` as the absolute speech-free interval inside the action.

For example, this single take finishes the hold at 4.0 s.

```json
[
  {"tier":"TRANSITION_FAST","start":0,"end":0.7,"speed_x":1.5,"shutter_deg":180},
  {"tier":"HERO_SLOW","start":0.7,"end":3.2,"speed_x":0.3,"dwell_s":0.8,"foley_s":[2.4,3.2]}
]
```

Before G2 run `python -X utf8 scripts/retention_timeline.py cadence <episode.json>` on the timed plan. It checks the declared rows and looks for a neighboring fast/slow pair within the contrast band. It does not read `timing.json`, infer omitted actions or inspect media. Compare the timeline with the [actual cut](quality-acceptance.md#cadence-review). Existing commands and legacy shotbooks need no migration.

## Design states before refining key states and layered motion

Establish state changes and anchors under [animation scene design](animation-scene-design.md#work-order-action-intent-before-detailed-art) before polishing frames, following the single commissioned route under [SKILL.md's Route Isolation gate](../SKILL.md#route-isolation-load-only-the-active-route) and [visual system](visual-system.md). Pair each cut's preceding `final_state` with the next `initial_state` (`transition_reason`, `object_ids`, `spatial_anchor`), bind `keyframe_review {file, sha256}`, and update `qa.shotbook` (`reviewed_sha256 = shotbook_sha256(data)`).

For a [scene-led explanation](viewer-retention-design.md#follow-one-subject-through-the-proof), put the user's sightline and comparison into `framing` and `action`. For every step inward, name the mounting point or landmark in `spatial_anchor` and the newly visible cause in `transition_reason`. Match the tracked edge, direction and phase into the next scale. If crossing the action axis, show the crossing, use a neutral view with both landmarks or re-establish their relation before the next comparison. Never mirror the mechanism to save a cut. Pay off the original action on the way out. Reuse existing fields and honor approved designs.

## Full-film frame extraction helper

When static inspection helps and `shotbook.start/end` match exported media, optionally run [build_visual_review.py](../scripts/build_visual_review.py):

    python -X utf8 scripts/build_visual_review.py <episode.json> --media renders/candidate.mp4 --output reviews/G5-v1

Outputs `index.html`, shot sample PNGs, `manifest.json` (`timeline_sha256`), and `gate-evidence.json` into a new episode-local folder (optional technical aid — never a per-shot manual quota or substitute for continuous playback). Bind only files actually used for review individually in `qa.gates.<stage>.evidence` under [stage evidence](quality-acceptance.md#stage-evidence-for-art-methods).

## Bind design and asset references

Fill `design.visual_intent` and `shots[].shotbook.realism` truthfully for realistic work, bind `design.board_reference/board_sha256`, register used assets with SHA-256 in `assets[]`, and reference them via `shots[].asset_ids`, `design.render_asset_ids`, `design.font_asset_id`, and `deliverable_asset_ids`. First-sample and render receipts follow [start lock and rendering entry](production-checkpoints.md#start-lock-and-actual-rendering-entry).

## Per-shot structure and directional-graphics records

Record actual-export checks in `shotbook.visual_logic` (`review_scope=final_export` only after viewing the final export):
- `orientation`: Boolean `applicable` (`status`, `reference`, `frame_mapping`, `structures`, `transforms`, `evidence`; or honest `reason` when `false`).
- `graphics`: register every exported arrow or leader (`id`, `kind=arrow|leader`, `asset_id`, `component_reference`, `license_evidence`, and `checks`: arrows check `tip`, `shaft_join`, `visibility`, `direction`, `endpoints`, `motion_extrema`; leaders check `visibility`, `endpoints`, `motion_extrema`). Use `[]` + `no_graphics_reason` when none exist.
- Per-shot provenance binds through `shotbook.origin` and `assets[].origin` under [per-shot provenance](science-and-rights.md#per-shot-provenance-evidence).

## Make asset selection verifiable

Inspect actual candidate intervals (never thumbnails alone) and record `candidates` (`asset_id`, `source_interval`, `viewing_note`, selection reason; `alternatives_note` if only one lawful candidate exists). Only static originals use `still/full`; panned photos never count as live footage.

## Optional working methods

Claim editable project delivery only after opening/verifying the real project. Assign clear per-reference roles for generated inputs and consult [external skills curation](video-skills-curation.md) only within the locked route.

## Motion cards, shot recipes and event review

For process shots, fill core motion-card details in `shotbook` (anchor, `initial_state`, `trigger`, `key_states`, `final_state`, trajectory, observation pauses, `viewer_takeaway`, physical conditions/simplifications). Semantic audio–visual offsets `> 150 ms` trigger review (anticipatory setups remain valid when observed and motivated). Re-check [affected dependencies](quality-acceptance.md#handling-failures) after edits and read domain guides on demand via [SKILL.md](../SKILL.md#read-responsibility-bodies-on-demand).

For controlled mechanical shots use the same card to link [coupling and sound events](mechanical-kinematics.md#motion-and-sound-share-events) and [camera marks](mechanical-cinematography.md#camera-marks). Preserve shot IDs, event order and frame origin through edits. Keep numerical diagnostics in the project.

### Add information by action class

Fill `shotbook.action_class` and `action_class_details` only for classes used (`localization_and_label`, `scale_transition`, `deformation`, `propagation_and_change`, `observation`). Record `timing_basis.mode` (`real_audio` vs `relative_plan`) and `design.library_reference` / `design.new_asset_ids` accurately.

### G1 paper plan without audio

Before working audio exists, G1/plan may use `timing_basis.mode=relative_plan` (`relative_phases`, `note`, `start/end=null`, `beats[].at=null`, `candidates=[]` + `alternatives_note`, planned `assets[]` with `file=""` and `rights.status=pending`). Convert to real audio timings before G2; `relative_plan` never passes G2+.

## Bind explanation design to actual shots

Bind `topic_alignment.coverage[].explanation_steps` (`relation_type` across the 8 types in [episode-template.json](../assets/episode-template.json), plus `prerequisites` with `audience_prior` or prior `step` IDs) to shot IDs under [E02–E07](production-checkpoints.md#e02e07-explanation-design-before-refinement). Map G1 logic (`qa.explanation_logic`) and G5 independent reviews (`qa.explanation_review` / `qa.expression_review`) to the same step IDs, linking motion checks to [subject motion](quality-acceptance.md#subject-motion-and-long-static-holds), text checks to [text purposes](visual-system.md#visible-text-purposes-and-production-excuses), and voice continuity to [voice reference](voice-reference.md#whole-episode-narration-continuity).
