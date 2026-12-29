# Visual Design System

This page owns visual craft, lighting/materials, disturbing-imagery safety, in-picture text rules, covers (`scripts/compose_cover.py`), A/D/I L3 standards, and connection topology. Follow the single active route under [SKILL.md's Route Isolation gate](../SKILL.md#route-isolation-load-only-the-active-route). See [quality acceptance](quality-acceptance.md) for acceptance and [science and rights](science-and-rights.md) for provenance.

## Bright Style and Premium Materials

“Bright” describes readable form, finish and working edges at phone size. A dark environment is compatible with a well-lit subject. Keep the [layered 2.5D environment](#layered-environment) on every route. Ground realistic footage in its actual setting. For controlled 3D, choose an in-place view or a supported [precision studio](precision-product-rendering.md#precision-studio) when the setting is not itself the evidence. Keep [art direction](art-direction.md) and the separate cover palette independent of scene brightness. Share review media via [verified local links](../SKILL.md#local-review-links-and-bandwidth-conservation).

### Industrial Product Studio Material Standard

Keep the host and working edges identifiable at phone size. On controlled 3D shots follow [industrial modeling](engineering-blender.md#high-poly-industrial-modeling-standard-for-colab-3d), [Cycles look development](engineering-blender.md#lighting-and-materials-in-cycles) and the [material baseline](material-rendering.md). Verify changing reflections during continuous playback.

For advanced `controlled_3d`, try a [grounded tabletop and selective macro detail](precision-product-rendering.md#grounded-studio-floor) with a [continuous move](mechanical-cinematography.md#continuous-focal-journey) into the working interface. Let material contrast, edge highlights and directional grain explain motion first. Only add fine engineering lines when scale or force direction remains ambiguous and [marking permission](#in-picture-markings-require-specific-consent) covers them. Check the mechanism with arrows hidden.

## Current Baseline and References

### Layered environment

**Default: build a 2.5D setting for every body shot**, including openings, explanations, full-screen inserts and returns. Keep the prescribed subject: real geometry on 3D shots, identifiable generated action on Flow, original footage for an observation. A cover or an overlay is not a body shot. A split screen is not two depth layers: keep each independent space grounded, and preserve the host when enlarging a detail.

**Design for the question.** What would become unclear if the setting were swapped? Give the near/contact layer real support, a scale cue or a moving occluder; give the far layer a legible direction, viewpoint or comparison. Show the actor, acted-on object and changed condition together or through an unmistakable handoff. In a macro or cutaway, retain a recognizable host landmark. Never repaint an observation as proof: keep its pixels intact in a contextual inset, or request approval for an untouched full-screen alternative.

**Keep the place legible through the explanation.** Two layer IDs can still yield a featureless gradient at phone size. At each scale, identify what the viewer can actually place relative to the tracked object. Preserve a working stretch of rail, jamb, counter edge or floor contact against a recognizable second depth. Keep the light and material response consistent through the cut. If defocus, darkness or a crop erases those cues, open the framing, restore contrast or build the missing surroundings. A gradient can grade the light. It cannot locate an action. Keep an approved studio, fixed comparison or evidence insert within its scope.

A tight macro may lose the distant skyline. Carry a host edge through a matched entrance and exit and use nearer setting depths that fit the view. Hold the camera when motion would spoil the measurement. Consistent light helps a match but cannot supply a missing layer. A true loss of the required layers still follows the scoped downgrade below. For controlled 3D, see [panoramas and physical sets](engineering-blender.md#panoramas-and-physical-sets).

1. Build at least two independently inspectable **environment** layers at distinct depths, ordered near to far. Use masked plates with filled reveal margins, projected cards, or separately composited scene passes. Check each solo and switched off against the final view: both must visibly contribute. A single beauty render (even all-3D), panorama, depth map, decorative blur, light, shadow catcher, label, duplicate crop or subject is not a pair of layers.
2. Register to a common camera, scale, horizon, support, light direction, focus and grain. For a translating perspective camera check relative motion, newly exposed edges, sliding and holes. For a locked view, rotation about the optical center, orthographic translation or lens-only change, verify layer contribution and contact/occlusion instead of faking parallax. Inspect holdouts and moving edges through glass, water, hair, smoke and motion blur; depth alone is not a matte. See [camera projection](https://docs.blender.org/manual/en/latest/render/cameras.html) and [render passes](https://docs.blender.org/manual/en/latest/render/layers/passes.html).
3. Before generation, repair a failing setup by extending a plate, reprojecting, limiting travel or splitting a move with a matched handoff. Never auto-flatten because of resources, a tool limitation or a deadline. Asset-generation commands are not shot approvals.

**G1 plan.** Keep the existing `design.cinematic_2d_background` key. Set `use:true`, `reason`, `shot_scope`, `treatment`, authorized `source` and `depth_and_occlusion`. Key `composite_shots` by **every shot ID**. For each default row:

- Set `mode:layered`, `shared_landmarks` for registration, `editorial_function` for the visible contribution and `plate_layers` to the ordered setting IDs. Set `depth_plan.layers` to a map of those same IDs to distinct spatial roles. Set `depth_plan.camera` to `perspective_move`, `locked`, `rotation_only`, `orthographic` or `optical_only`, and `depth_plan.check` to the specific relationship to verify.
- List the real `model_objects` on 3D shots. On other routes use `model_objects:[]` and separate direct `subject_assets` for the actual host (including `realism.source_asset_id` for a recording); do not invent a proxy model. Neither may count toward the setting.
- Check both directions: each object or layer resolves to an actual `shot.asset_ids` source, and each visual input in a 3D shot or plate-only insert needs a role. Use stable shot and asset IDs, never placeholders. Within one shot, aliases or copies of the same file (resolved path or SHA-256) do not count as separate sources. For packed scenes, give **every** object and layer its own `asset_bindings` entry with the source `asset_id` and a distinct normalized scene `path`. Reuse across shots is fine.
- **Even with `use:false`**, list shared visual sources from `design.render_asset_ids` on the shots that use them. Keep non-visible lighting and textures in the scene’s origin dependencies; font and narration references are not scenery. Flat images can be plates or authorized markers, never models. A model role needs native or evaluated procedural geometry. For native files, validate an OBJ with a parseable, nondegenerate face; for other supported formats require both a compatible structure and the current source-bound geometry import record (`origin.geometry_import`). Keep the model and its evidence in the input snapshot. A filename, media-header rejection or a geometry count alone is not a visual review. Pre-rendered footage in that role must trace through `self_rendered` passes and `origin.inputs` to one of those sources, regardless of the declared asset kind.
- Only treat a direct graphic as a marker when its `presentation_text.items` frame entry matches the shot, purpose, timing, position, `graphic_sha256` and `graphic_source` file and hash. Follow the existing marker, consent and actual-overlay checks. Include it in the applicable G3/G5 frame reviews and in each render receipt whose covered shots directly use it, with the actual input path and SHA-256. A marker is not a depth layer.

The local OBJ check reads up to 64 MiB, with at most 64 KiB per logical line (including continuations); use import evidence for larger OBJs. For a format that requires a geometry record, point `origin.geometry_import {file, sha256}` to the JSON result of actually opening or importing the file. For a project-built `.blend`, record Blender's native readback here. The field describes a geometry check and does not imply third-party origin. Never fabricate an import or reclassify a project model to fill it. Record `schema_version: 1`, `kind: geometry_import`, `status: pass`, `source {file, sha256}`, the `importer` and `importer_version`, and the observed `mesh_count`, `vertex_count` and `face_count`. Recheck the record when the source changes; never fill it from an expected mesh count.

List external model files as episode-relative `origin.dependencies [{file, sha256}]` and copy those pairs in order to `dependencies` in the import and evaluation records. The checker follows core glTF/GLB buffers and images (up to 64 MiB of JSON), accepting local declared files, embedded base64 and GLB binary data. For OBJ, verify each material library relative to the OBJ and each external texture relative to its MTL. Use one path per physical declaration, forward slashes and double quotes for spaces; put comments on their own lines. Use three numeric values if specifying the `-t` texture option. Include importer-resolved sidecar files if present. Pack ambiguous or unsupported references first; other formats and extensions still require an importer check for hidden dependencies.

For `origin.method=procedural_3d`, G1 may plan a versioned driver and independent design without a future export. Before rendering, save the evaluated model and evaluator’s JSON as `origin.evaluated_geometry` and `origin.geometry_evaluation` file/hash pairs. For example, evaluate `scene.py` to `arm.obj`; the JSON records `schema_version: 1`, `kind: geometry_evaluation`, `status: pass`, `asset_id`, `source` (the asset file/hash), `entrypoint` (here the same script), `entry_version`, `design`, `inputs`, `evaluator`, `evaluator_version` and the `evaluated_geometry` pair. Apply native checks to that export. Include all files in the applicable render receipts. Validation never runs the driver or proves authorship.

Inspect the actual source scene and continuous playback: declared roles cannot reveal hidden packed textures, verify scene paths, or establish whether a shared source appears in an unlisted shot.

**Only the user can authorize a downgrade.** Pause affected work. Explain the shot IDs, alternative, reason, visible loss and last permitted stage. Ask for an explicit choice; silence, an agent's preference, a route selection or a general “continue” is not permission. Keep unaffected shots layered. This exception cannot replace an independent `nonrealistic_full_frame_shot` exception, model quality, actual viewing, rights, prior-episode permission, delivery or publication approval.

- For a mixed plan, keep the same IDs. `flat` or `panorama` keeps the subject and visible plate but lacks independent depth; `native` needs `visible_environment`, no plates and the 3D models when applicable; `plate_only` is only a non-3D explanation insert with no models. For an entirely native alternative use `use:false`, `composite_shots:{}`, `reason`, `shot_scope`, `treatment` and `visible_environment`. No route permits an empty placeholder set.
- Put private `{file, sha256}` references in `downgrades` (empty by default), one per distinct user grant. Each JSON record contains `role:"user"`, `decision:"allow_environment_downgrade"`, `message_reference`, the user's `verbatim` reply, `reason`, `impact`, `through` and `scope`. Verify the original exchange yourself: hashes prove binding, not consent. Generate `scope` with `scene_context_guard.downgrade_scope(data, shot_ids)` for exactly the affected shots; no overlaps. Recheck when the episode, route, treatment, shot, camera plan or source changes. Stop on revocation or ambiguity. Keep private records outside the Skill.
- `through:stills` covers planning/diagnostic stills only; `sample` adds internal G2 rough cut and scoped sample/repair; `episode` is required before G3 expansion, G4 onward or a direct Colab sequence without enforceable shot limits. Never extend one grant to other shots or stages. Rebind changed evidence and rerun affected gates.

**Verify actual output.** Before a voiced sample inspect an actual representative frame. Record `review.frame` (file and SHA-256), `review.observation` and `review.status=pass` only on a match. For a scoped sample or repair, `review.shot_id` must be in its actual timeline. Where the sample (or full scope on a full check) contains layered shots, use one and record its `review.shot_id`, observed `review.layers` by layer ID and `review.plan_sha256` from `composite_plan_sha256(data, [shot_id])`. The still does not clear motion.

At G3 inspect representative continuous footage including a layered shot before expanding any layered plan. At G5 cover every composite and cuts to/from native shots. Put `composite_review` next to `viewing` at `qa.visual_frames.animation` (G3) or `qa.visual_frames` (G5). Bind `reviewer`, actual `media_sha256` and `plan_sha256` from `composite_plan_sha256(data, shot_ids)`. Match the guarded sample receipt, input hashes and shot order; the full receipt references that sample. At normal speed, phone size and full resolution:

- In `shots` record `shot_id`, planned `model_objects`, ordered `plate_layers`, applicable `subject_assets`, and an `observations` map for `camera_and_scale`, `light_and_material`, `contact_and_occlusion`, `focus_and_edges`, `motion_and_cut` and `editorial_function`. For each layered shot add `depth_review`: actual `camera` regime, `layers` map of visible contributions and `first`, `worst` (largest reveal or hardest overlap), `last` observations. Set each shot's `status:pass`, `issues:[]` only when resolved. Verify the planned relationship, not just attractive scenery.
- Record `cuts` in playback order: `from_shot`, `to_shot`, `at` (incoming start in seconds on the reviewed timeline), `before` and `after` observations, `status:pass` and `issues:[]` only when resolved. Mark the record `actually_inspected:true`, `status:pass` only on real acceptance. A mismatch, missing view or unresolved issue blocks that stage. Structure and hashes never infer visual quality.

### Current project sources

Apply [prior episode permissions](production-checkpoints.md#prior-episode-permissions) before selecting or inspecting any example. Default to the Skill's specifications and this project's own look tests for both picture and covers. Keep the environment decision explicit in the visual plan. For an exterior mechanism, show a credible location and host in a context frame, retain a consistent light direction and reflections in the close view, and check that the contact still reads at phone size. A dark series cover does not determine the body's setting.

Follow the commissioned route under [SKILL.md's Route Isolation gate](../SKILL.md#route-isolation-load-only-the-active-route). Pure-2D rules below apply only to explicitly authorized 2D scopes; covers always follow [cover standards](#design-the-two-cover-ratios-independently). Use [series profile](../config/series-profile.json) and [bright premium palettes](../assets/style/bright-premium-palettes.json) as starting points, keeping private design boards and originals inside the project.

### Visual Anchors of the Approved Style

For explicitly authorized pure-2D illustration, maintain credible proportions, volumetric light/shadow masses, distinct material cues, edge hierarchy, natural depth, and equal finish across wide scenes, subjects, and close-up mechanisms — never dropping from finished exteriors to crude icons or thin-line teaching slides. Reference images stay research-only.

### From Visual Anchors to Actual Assets

1. Specify what each reference supplies (structure, lighting, composition, or motion) and what stays excluded (unrelated logos, backgrounds, unsupported parts); third-party images never enter production picture.
2. Share stable object/material identities across shots and inherit valid prior process states rather than resetting or propagating prior-shot defects. Keep scientific overlays and formal captions on separate editable layers.
3. Compare full composites side by side against references using A01–A10 and fix the largest gap first before independent art review. Bind versions under [shotbook references](shotbook.md#bind-design-and-asset-references).

### From Cover Finish to Controllable Dynamic Scenes

Carry cover identity, real-world context, and material truth into the film's locked medium, redesigning composition for each shot's explanatory task:
1. **Closed explanatory scope:** whole-object orientation → key change/comparison → visible result → return to whole.
2. **Phone-scale readability first:** size key contacts and state differences so they read at mobile scale before detailing backgrounds.
3. **Action-ready separation:** build exposed hidden faces and separate only layers that actually move or occlude independently.
4. **Real subject change:** show actual state transitions in the locked medium; Ken Burns pans, particles, or label swaps never replace process motion.
5. **Preview with narration:** watch normal-speed voiced playback at phone scale and record gaps under [stage evidence](quality-acceptance.md#stage-evidence-for-art-methods).
6. **Expand within covered risk scope:** add samples for new objects, scales, or mechanisms before full expansion.

### Actual Implementation of Approved Designs

Compare full rendered composites directly beside the approved design board (bound via [shotbook references](shotbook.md#bind-design-and-asset-references)) for silhouette, space, lighting, edges, color, and text. Fix form divergence at the asset level rather than hiding it with grading or filters.

## Preserve Recognition and Give the Topic Room

In authorized 2D scopes, keep natural colors and coherent authorship across wide scenes and close-ups without reverting to dark thin-line slides. Prioritize colors in order: **scientific factual colors > variable-color semantics > theme colors > decorative accents** (never rely on color alone when shape or line style can reinforce distinction).

### Handle Potentially Disturbing Imagery

Flag likely distressing visuals (exposed organs, wounds, substantial blood, graphic surgery/dissection) at storyboarding and asset selection, recording `shots[].shotbook.claim_support` and `shots[].visual_note`:
- Cut incidental graphic detail or reframe via external cues / before-and-after observables.
- Use clean non-graphic cutaways or schematics for necessary internal anatomy, preserving realistic soft-tissue compliance and circumferential deformation rather than replacing soft organs with rigid metal pistons, dies, or blades.
- Keep raw graphic detail completely out of 0–5 s hooks, covers, and thumbnails; inspect affected cuts/masks under [viewing safety](quality-acceptance.md#reviewers-and-viewing-safety).
- **No peeled-skin, carved-window, or body-horror cutaways in AI video or covers:** NEVER prompt or accept peeled, carved-open, translucent, or glass-sleeved human skin exposing subcutaneous vessels, blood, flesh, or needle/pin piercings on human hands, fingers, or limbs in **either AI video or covers** (including watercolor/editorial "cutaway windows"). Anchor human exterior topics on clean, intact human scenes (e.g., an intact sunlit hand wearing a neat fabric bandage) cutting cleanly to standalone non-fleshy microscopic biophysics or pure non-human schematics.
- **Full-resolution `1920×1080` inspection:** Always inspect opening Frame 0 and hero frames at full `1920×1080` resolution (never rely solely on shrunk `270–480 px` contact sheets) before passing hooks or final renders.

## Pure-2D Explanation and Real Assets

In explicitly authorized `pure_2d` mode, explain mechanisms through 2D art/animation (with painted volume and shading allowed, no pseudo-3D). Live-action observation anchors require verified authorized user capture (`real_footage`); on AI-generated routes, disclose generated media accurately without pretending it is live action ([science and rights](science-and-rights.md#minimum-production-statement)). Design wide, medium, and close-up views separately so subjects stay unmistakable at phone scale under [audiovisual correspondence](production-checkpoints.md#match-each-sections-picture-sound-and-in-picture-text).

## Aspect Ratio and Frame Composition

Default canvas is `1920×1080` (16:9) HD landscape using `landscape_captions` in `series-profile.json`. Compose subjects, safe areas, and captions across the full frame with purposeful negative space (never stretch frames, crop contacts, add filler particles, or shrink the frame into a corner to dodge UI).

The `1080×1920` [vertical feed package](viral-appeal-and-packaging.md#package-the-landscape-master-for-vertical-feeds) uses one complete accepted textless master and formal SRT. Native 9:16 fills the frame with dark, clear title and caption zones; permitted 16:9 derivatives use bands above and below. In-picture text rules still apply.

### Whole-Film Color and Composition Thumbnail Strip

Assemble storyboard key states in sequence to check shot-size progression, focal centers, value/accent roles, density, and visual repetition; verify transitions and rhythm in the voiced rough cut.

## Text, Centering, and Motion

Keep all necessary text phone-readable using legally obtained editable fonts (never model-drawn text or shrunk proxy raster text). Ordinary synchronized captions remain an editable 2D layer (`1–2` semantic lines in the lower safe zone; never split terms or numbers from units), with close-fitting backplates computed from actual glyph bounds and a stable final-line baseline. On Controlled 3D routes only, in-picture auxiliary markers are strictly limited to editable [3D compact markers](spatial-typography.md). Authentic built-in instrument readouts follow that same reference. Non-3D annotations follow [precision technical annotations](annotation-style.md) and [landscape annotation tokens](../assets/style/precision-annotations.tokens.json).

### Body Auxiliary Text: Use and Hold

- **No upper-left or upper-right scene descriptions in body shots** (no shot titles, process tags, or recurring corner chapter badges; chapter overviews belong only in dedicated transition frames).
- **3D routes:** Prohibit all explanatory picture text (words, phrases, plaques, floating callout numbers); allow ONLY necessary compact spatial markers or authentic built-in diegetic instrument numeric readouts (`kind=instrument_readout`, `representation=physical_surface`) under [spatial typography](spatial-typography.md) while keeping synchronized captions 2D.
- **Non-3D routes:** Apply the deletion test — add concise auxiliary labels/units/conditions ONLY when removing them loses information needed for the current observation (never duplicate spoken narration or label obvious views).
- **Readable dwell:** Respect `audience_text.auxiliary_reading` floors in [production policy](../config/production-policy.json) as one continuous, stable, legible reading interval (excluding entrance/exit animation or occlusion). Verify at normal speed and phone scale without pausing.

## Audience Picture and Delivery Records

Centralize text inventory in `episode.presentation_text`. Keep production processes, tool limits, versions, and QA status strictly out of audience picture.

### Visible Text Purposes and Production Excuses

Every on-screen, caption, voiceover, and cover text item must serve a real audience/legal purpose (`topic`, `mechanism`, `accessibility`, `scientific_condition`, `attribution`, `license`, `ai_simulation`, or explicitly consented `watermark`). Prohibited categories (`material_defect`, `internal_qa`, `production_excuse`, `production_meta` — e.g. “素材不足只能这样画” or “本片验收已通过”) must be deleted even if rephrased.

- Keep scientific qualifications where needed (`cue_review` with `interpretation=scientific_condition` when flagged); fulfill AI/simulation disclosures via platform controls and companion records by default (`placement=companion`).
- `presentation_text` three-surface tables (`channels`, `items`, `qa.presentation_text.<stage>`) are **optional when omitted or pending** (non-blocking advisory warning); core checks still enforce clean non-empty G5 captions (stripping ASS/SRT formatting tags such as `{\an3}` before text comparison), ban production excuses in titles/copy/captions, reject explicit failures, and require attribution/license/AI companion disclosures when declared. Source screening aids only; actual media inspection is required.

### In-Picture Markings Require Specific Consent

Never burn AI notices, watermarks, credits, or production markings into video, captions, covers, or assets without explicit user consent covering exact `text`, `surface`, `position`, `time_range` (`[0, 1]` for covers; numeric comparisons allow `<= 0.01 s` float tolerance), and `graphic_sha256` (`user_approval.scope`, `user_message_ref`, `user_quote`, `evidence {file, sha256}`). Ordinary synchronized captions and necessary non-3D scientific labels are exempt.

Bind `overlay_evidence {file, sha256}` when auditing overlays via [overlay-evidence-template.json](../assets/overlay-evidence-template.json) and `scripts/label_permission_guard.py`, checking actual corners, openings/endings, captions, and subject areas (unknown unauthorized overlays and explicit failures still block; rigid zone-key or inventory-hash formatting mismatches emit advisory warnings). When AI itself is the scientific topic, clear keyword false positives via `cue_review` (`interpretation=scientific_subject`) without granting marking permission.

## Design the Two Cover Ratios Independently

Compose one large recognizable subject inside a topic-matched realistic setting with a 1-line topic title and 2-line question in the upper left (the film must answer that question). Never substitute a captioned video frame, raw 3D viewport box, mechanism slide, blank/gradient backdrop, or mechanical crop. Compose `3:4` and `4:3` (and `1:1`/`16:9` when requested) independently.

### Realistic Backgrounds for Every Cover

Every commissioned cover across all ratios, languages, and routes MUST follow the **Unified Dark Series Cover Baseline** — pairing a **dark-toned realistic or industrial-studio topic background** (showing where the subject genuinely operates or revealing its sculpted cutaway under dramatic key/rim lighting) with an **uncluttered darkened upper-left title zone (`luma <= 0.22`)** so flat light-terracotta/gold and cream typography pops across the entire channel grid ([original visual provenance](science-and-rights.md#original-visual-provenance-contract)). Washed-out pale gray/white backgrounds, cartoon scenery, procedural toy rooms, flat graphics, and bare white studio walls fail review.

### Finished Cover Standards for Engineering and Manufacturing Topics

| Item | Production & review standard |
| --- | --- |
| Content promise | Match the film's actual question and scope; never promise “全流程” or parameters the film omits. Show the **question state or a visible contrast** (the jammed pin glowing, two look-alike keys), never the solved answer state the film reveals later; record `depicted_state` (`question_state` / `contrast_state`) in the cover review, where `cover_guard.py` rejects `answer_state` |
| Subject & framing | One large immediately recognizable subject (lower-center or center-right foreground/midground) lit with strong sculpted key/rim contrast against a dark background; keep outer housing recognizable if using a clean cutaway |
| Materials & science | Accurate material light response (metal, brass, glass, resin, frost, liquids) with true silhouettes, zero toy-box primitives, and zero body-horror cutaways |
| Title & question | **Strictly locked via `config/production-policy.json` (`cover_typography`) and `scripts/compose_cover.py` — never write ad-hoc typography scripts or tweak fonts/sizes/colors by eye.** **(1) Locked font:** Chinese uses **`Noto Sans SC`** only (`main_weight=850`, `subtitle_weight=740`, `allow_fallback_family=false`); English uses locked `fonts.en` (`800`/`700`). **(2) Fixed pixel grid (`no_auto_shrink=true` — shorten copy if overflowing):** `1:1` (`1080×1080`): `108/56 px` (`x=64,y=64`, EN `84/42`); `3:4` (`1080×1440`): `114/60 px` (`x=64,y=68`, EN `88/44`); `4:3` (`1440×1080`): `110/58 px` (`x=72,y=62`, EN `90/44`); `16:9` (`1920×1080`): `128/66 px` (`x=88,y=74`, EN `108/54`). Strictly **1-line** topic noun + **2-line** `\n`-separated question. **(3) Unified Dark Series Color Baseline (`stroke_shadow_or_backing=false`, flat fill, zero strokes/shadows/boxes):** Default **`dark_terracotta`** (`#E39B78` / `#EAE4D8`, matching 9:16 vertical feed headers) or cool-dark twin **`dark_ocean_gold`** (`#F2C14E` / `#E6F1F5` for deep ocean, ice, night sky, or cool blue/teal dark scenes). Light presets (`daylight_terracotta`, `daylight_navy`) are **disabled by default** and rejected by `compose_cover.py`, `cover_guard.py`, and `deliver_episode.py` unless a scoped creator exception is recorded. `--allow-light-override` applies to composition only. QA needs `light_palette_override_authorized` and `light_palette_override_ref`; [delivery](delivery-and-manifests.md) independently verifies the exact exception. Never rely on AI-rendered cover text. |
| Background & light | Unified dark-toned realistic/industrial setting with clean low-clutter darkened upper-left title zone (`luma <= 0.22`) decoupling cover identity from body scene brightness |
| Ratios & delivery | Independently compose requested ratios (default `3:4` + `4:3`); bind finished images, text-free bases, editable text layers, phone thumbnails, comparisons, and receipts in `qa.covers` |

### Production Workflow

1. Lock subject, dark-toned realistic/industrial setting (`upper-left luma <= 0.22`), and 1-line title + 2-line question.
2. Build clean text-free dark-toned cover art per commissioned ratio, then typeset strictly via:
   `python -X utf8 scripts/compose_cover.py compose <raw-dark.png> --ratio <1:1|3:4|4:3|16:9> --title <1-line> --question <line1\nline2> --palette <dark_terracotta|dark_ocean_gold> --lang <zh|en> --output <out.png> --report <new-receipt.json>`
3. Inspect full-size exports and phone thumbnails (`270 px` portrait / `360 px` landscape) plus disturbing-imagery safety; include the composed cover in the pre-render human 3–4 sample-still gate and recheck repairs independently.

### Actual Cover Image Binding and Release

Bind `qa.covers.visual_review {file, sha256}` using [cover-review-template.json](../assets/cover-review-template.json) (`initial_style_reference` for a current cover, `approved_cover` only with specific user permission), each ratio's truthful route-matched `style` (`controlled_3d` or `controlled_3d_realistic` for `controlled_3d` episodes — never mislabeling 3D covers as `detailed_2d_nature`; `detailed_2d_nature` for 2D episodes), each ratio's locked `typography` block from `compose_cover.py` (checked by `scripts/cover_guard.py`), phone previews, and baseline comparisons. Record realistic-setting observations in `observations.style_match` and fail stylized/unrelated backgrounds. Validate with `scripts/check_episode.py <episode.json> --stage covers --report <new.json>`.

### Series Cover Consistency at Publication

Keep `Noto Sans SC` weights, per-ratio pixel grids, the **unified dark series color baseline (`dark_terracotta` / `dark_ocean_gold`, `luma <= 0.22` upper-left)**, upper-left 1+2 hierarchy, sculpted high-contrast subject lighting, and dark-toned realistic/industrial backgrounds strictly consistent across the series via `scripts/compose_cover.py`. Never let daytime body scenes pull covers into pale gray/white backgrounds. Compare the new cover with these standards and the current episode's original design at full and phone sizes. Consult prior works only if expressly authorized for this task; verify selected cover and crop in G6 prerelease preview (post-submission verification stays with the user under [publication handoff](production-checkpoints.md#manual-clicks-and-publication-review-handoff)).

### Transferable Practices from Approved Covers

- **`3D打印`** (sunlit lab workbench + UV resin vat; “光照进液体，/ 为何只硬一部分？”)
- **`车窗结霜`** (winter dawn frosted windshield + pines; “气温没到0°C / 为何先结霜？”)
- **`涡轮叶片`** (open morning hangar + cutaway blade + turbofan; “为什么 / 做成空心？”)
- **`漏电保护器`** (sunlit residential panel + cutaway breaker; “漏了一点电，/ 怎么知道要跳闸？”)
- **`间歇泉`** (mineral cone + white water jet + open sky; “为什么 / 喷喷停停？”)
- **`爆米花`** (golden kernels vs fluffy white popped corn; “为什么 / 突然开花？”)

Transfer the pattern (authentic topic setting, large clear subject/cutaway, calm upper-left title zone, flat `1+2` typography); recompose freshly for each topic and ratio.

## Sound Quality

All voice synthesis, conversational phrasing, mastering, and audio inspection belong to [voice reference](voice-reference.md) (and [realistic sound direction](realistic-direction.md#sound-make-the-pictures-world-audible) for layered ambience/foley).

## Three-Scale Form and Production Detail

Design establishing, medium, and close-up views separately so contours, line weights, and detail density fit each scale (never blindly zoom a medium asset). Refine in order: **silhouette/proportions → structure/contacts → value/edges → necessary materials**. For objects requiring independent movement/occlusion, maintain editable separated layers and clean backplates (verify by hiding/nudging layers without baked duplicates or holes). Keep semantic colors stable under lighting/grading (track source/working/Rec.709 spaces separately), target `>= 4.5:1` contrast for body text against worst moving frames, and bind design boards via `design.board_reference` + `design.approval.actual_feedback_ref`.

### Detail Retention in the Final Encoding

Compare working master against final encode at normal playback size first, then zoom to diagnose lost fine lines, edge halos, gradient banding, texture crawl, or semantic color drift. Fix at the responsible source/scaling/encode step rather than applying blanket sharpening or bitrate bloat.

## Positive Completion Standards for Finely Finished 2D

Evaluate A/D/I items below against applicable references in the film's locked medium (identity, structure, composition, color semantics, contacts, rhythm, and continuity apply across realistic, 3D, and 2D; layer-split checks apply only to controllable layered pipelines).

### Animation Scene Design and Execution

Carry main animation through real subject states and interactions under [animation scene design](animation-scene-design.md), keeping auxiliary graphics supportive and reusing [stage art evidence](quality-acceptance.md#stage-evidence-for-art-methods).

### Substantial Pictures and Finely Developed Scenes

If a frame feels empty, check whether the promised state change, comparison, or structural detail is actually shown; fix framing, state progression, spatial lighting, and scale anchors under [emptiness diagnosis](animation-scene-design.md#diagnose-what-is-missing-first) instead of stuffing filler decoration.

### Representative Samples and L2/L3 Calibration

Pick high-risk segments (dense mechanism, scale/medium join, negative-space composition) and compare matched before/after revisions item by item without fabricating bad drafts to fill tables.

### Static Picture A01–A10

| ID | L3 finish requirement | Check focus |
| --- | --- | --- |
| A01 Contour & shape | Accurate silhouette, intentional proportions/curves; no generic blob placeholders | Overview + phone scale against structural refs |
| A02 Structure & contacts | Credible joints, supports, and internal close-up detail matching environment finish | Inspect joints/contacts and full composite |
| A03 Composition & priority | Core question/focus readable first; purposeful negative space | Full frame + phone scale value/edge hierarchy |
| A04 Color & value | Clear role separation; lighting/grading preserves scientific variable colors | Foreground/background contrast + shape backup |
| A05 Space & occlusion | Clear depth, support, occlusion order, and cross-shot spatial identity | Check occlusion and viewpoint bridges |
| A06 Lines & edges | Clean corners, masks, and edge hierarchy surviving final encoding | Native, zoomed, and final-encode edge check |
| A07 Materials & light | Consistent, object-attached shading/textures stable in motion (when used) | Compare on/off; reject crawling or weak-form glow |
| A08 Detail density | Deliberate rhythm of focus detail vs simplified background | Remove nonfunctional clutter; verify motion stability |
| A09 Scale adaptation | Wide/medium/close views designed separately with consistent identity | Bind `design.keyframe_scales.{whole_scene,object_midshot,mechanism_closeup}` at G3 |
| A10 Typography & annotations | Legal editable fonts, clean glyph bounds, accurate leaders, readable holds | Check densest captions and moving backgrounds |

### Continuous Action D01–D08

| ID | L3 finish requirement | Check focus |
| --- | --- | --- |
| D01 Expressing relationships | Visible actions/states directly prove the causal or comparative claim | Normal-speed playback verifying real subject change |
| D02 Time allocation | Clear time for recognition, process, comparison, and holds matching narration | Thumbnail strip + voiced rough cut rhythm |
| D03 Spacing & paths | Natural trajectories, speed curves, and undistorted motion extremes | Inspect keyframe spacing; match real physics |
| D04 Anchors & contact | Fixed fulcrums/contacts stay locked; sliding/separation obeys mechanics | Motion extremes and occluded contact checks |
| D05 Intermediate states | Continuous topology/color/layers with zero ghosting or residual old layers | Full playback + start/mid/end checks |
| D06 Primary & secondary action | Supporting motion obeys physics and stays subordinate to main claim (when needed) | Verify no forced squash/recoil on rigid bodies/rays |
| D07 Camera & bridging | Motivated framing/scale moves preserving orientation on entry and return | Verify recognizable anchors across cuts |
| D08 Attention planning | Picture, markers, captions, and sound sequence attention without collision | Check segment-by-segment against actual audio |

### Whole-Film Integration I01–I05

| ID | L3 finish requirement | Check focus |
| --- | --- | --- |
| I01 Explanatory closure | Question, premises, mechanisms, boundaries, and answer close cleanly | Independent explanation/expression review on film alone |
| I02 Sound & picture rhythm | Warm natural narration, aligned accents, clean room tone and mix | Full-duration actual audio inspection (optional headphones + phone human check) |
| I03 Channel division | Picture proves, narration guides, captions match, labels minimal | Deletion test; no triple-repeated prose |
| I04 Whole-film consistency | Coherent form, type, material, and motion language across acts/scales | Full playback + thumbnail strip across joins |
| I05 Editable assets & compositing | Independently moving layers have clean backplates and reproducible versions | Hide/nudge check + source version binding (when applicable) |

### Reusable Explanatory Frameworks and Implementation Choices

Adapt [explanation recipes](../assets/explanation-recipes.json) to the topic's real relations, and consult [external skills curation](video-skills-curation.md) only within the locked medium and route.

### Connection Topology and Interface Continuity

Whenever pipes, cables, linkages, or connectors appear, design explicit port roles (confirmed by documentation/real observation, never guessed from color), diameter/fittings transitions, coaxial mating/insertion, occlusion order, and continuity across cuts/motion.

- In `shots[].shotbook.connections`: if absent, record `applicable=false`, honest `not_applicable_reason`, and `links=[]`. When present, record `links[]` (`id`, `kind`, `from`/`to` with `object_id/port_id/role/role_basis`, `diameter_and_transition`, `joint_geometry`, `occlusion`, `continuity`, plus `topology_change_reason` for intentional disconnect/reconnect).
- At G3 (`qa.visual_frames.animation.connection_review`) and G5–G7 (`qa.visual_frames.connection_review`), inspect overview, joint close-up, and motion/cut key states continuously and bind `status`, `actually_inspected`, `media_sha256`, `plan_sha256` (`connection_guard.plan_sha256(episode, shot_ids)`), `reviewer`, and per-link `observations` (`topology_and_ports`, `diameter_and_transition`, `joint_geometry`, `occlusion`, `continuity`) + `views`.
