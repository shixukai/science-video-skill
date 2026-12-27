# 3D Animation Production: High-Poly Industrial Blender & Visual-First Craft

Use this guide for the [controlled 3D route](../SKILL.md#route-isolation-load-only-the-active-route). For an episode, apply the [visual gate](visual-gate.md) before spending GPU time. Keep the real host visible, show the working connection and reveal the result at the scale where viewers can judge it. Check the [layered 2.5D setting](visual-system.md#layered-environment) and directed lighting in the actual frames.

## Scope of asset-only tasks

For model, static-preview, or cataloging commissions alone, deliver the editable asset, structure/contact verification, and archive records without inventing narration, shot plans, or G3. Video commissions carry full G1–G5 audiovisual obligations.

## Mechanical production

Use these directions as tasks within the [existing stages](../SKILL.md#production-sequence). Share one brief, scene, shotbook and review history. Use only the steps needed for the commission. No extra approval rounds or automatic full-length demonstration.

| When | Direction for the assigned work |
| --- | --- |
| G1, direction | Inspect available sources before choosing a reveal. Separate the engineering reference from the appearance photo. For authorized style clips, sample the opening, transitions and ending. Note camera, light, rhythm, sound and what changes. Do not reuse the shots. If the approach is open, contrast two viable views within the existing hook candidates and recommend the one that makes the disputed relation easiest to see. Record the visual constants and risks on the design board. |
| G1, working assembly | Build one instrumented [working mechanism](mechanical-kinematics.md). Compare a cycle with the source. Identify what is modelled, staged and unknown. Test numerically without producing episode imagery. |
| G1, reveal and proof | Select a [reveal](exploded-view.md), a motivated [camera path](mechanical-cinematography.md) and a [finish](precision-product-rendering.md) where needed. Preserve the working rig. Run the [visual gate](visual-gate.md) in order. The first displayed image stays intact. Use the existing mechanism, result and optional detail roles for the decisive views. |
| G2–G3, review and repair | After approval, use the existing timed hook, rough cut and risk sample. Inspect the assembled cycle, hardest transition, re-engagement, audio event and exit. If a polished mechanism still reads like a catalogue, keep the assets and redesign the path of discovery. Compare revisions at matching instants under [failure handling](quality-acceptance.md#handling-failures). |
| G4–G5, export | Render the approved scope, timing and settings. Decode the full export, check frame count, timestamps, sound and joins, inspect a contact sheet from it and watch and listen through. Verify any commissioned loop or GLB deliverable. Keep the series cover separate. Measure any requested size-limited copy independently. For editable handoffs, reopen the scene and check camera, motion and dependencies. Document rebuild commands, versions, seeds, rights, unsupported effects and actual costs: expect exact byte/SHA-256 identity on deterministic authored assets (meshes, baked tracks, dry audio, GLB) and high perceptual/PSNR parity under locked seeds/samples across GPU Cycles path-tracing hardware rather than bit-identical pixels. Separate measured render time from elapsed production time. |

## High-poly industrial modeling standard for Colab 3D

Default visual benchmark: **Apple Keynote hardware teardown / Branch Education / Animagraffs precision mechanical cinema (`high_poly_industrial_3d`, modeling profile `high_poly_industrial_v1`)** — full real-world host integration, accurate curved/cast/machined silhouettes, dual-wall cutaways, authentic fasteners/hoses/brackets, and tactile PBR finish separation.

1. **Asset-first real silhouettes & high-poly density (zero toy primitives):**
   - Scan local `cc0_models` and open-licensed CAD/glTF libraries (`CC0`/`CC-BY`) FIRST for full host vehicles, rooms, tools, and appliances; verify real-world engineering photos/drawings for every custom-modeled mechanism before coding.
   - **Hard ban on box/cylinder fakes:** Curved cast housings, calipers, levers, brackets, and multi-stepped gears/wheels MUST be authored as true swept arcs, lofted profiles, multi-step lathes, or subdivided sculpted meshes — never beveled cubes (`audit-blend --strict` flags axis-aligned box-like hero meshes as `primitive_box_hero_detected`).
   - **Curvature floors:** Hero cylinders/lathes `>= 64` radial segments (`96–128` for hero rings/rotors/dials); secondary rods/pins/fasteners `>= 32–48` segments; hoses/springs/cables `resolution_u >= 24`, `bevel_resolution >= 8`.
   - Use the [profile](../config/series-profile.json) triangle floor on the evaluated audit frame. Body spot checks near 20/40/60/80% catch severe geometry loss only. Never pad counts or let the host vanish.
2. **Machined chamfers, clean normals, real wall thickness & shadow gaps:**
   - Scale chamfers, fillets and seam gaps to the drawing and actual stock thickness. Preserve mating faces, tooth profiles, wall thickness and the opening being explained. Never enlarge a part to fit a preset. For machined work use appropriate edge segments, clean normals and actual dual walls on sections. Keep glass thickness and support geometry.
   - Apply `(1.0, 1.0, 1.0)` uniform scale and verify outward normals before bevels, anisotropic brushing, or physics baking.
   - Preserve the contact boundary of a modeled liquid volume. For a verified liquid-only mesh set the string custom property `svp_phase` to `liquid` on the object, its mesh and every assigned material. Use direct mesh slots with node materials. Keep hardware and shared solid materials separate. Only the low-detail chamfer warning uses this evidence. Missing, mixed or conflicting declarations, empty slots, object overrides, modifiers and rigid bodies retain the check. Names, colors and animation cannot establish phase. All other geometry checks and [liquid appearance requirements](material-rendering.md) still apply.
3. **Functional industrial hardware vocabulary & neural-3D boundary:**
   - Include real functional hardware where the actual machine has it: counterbored ISO 4762 hex-socket bolts, washers, retaining pins, mounting ears, reinforcing ribs, O-ring/seal grooves, diamond knurling, springs, braided hoses with banjo fittings, and cable anchors.
   - Restrict single-image neural 3D (`TRELLIS.2 --geometry-only` MIT / `Hunyuan3D 2.1`) strictly to **organic, crinkled, soft, or matte background props** — never glossy CNC metals, precision mechanisms, or optical glass.
4. **Phone-readable physical cues**
   - Preserve actual clearances. Use framing, a section or a comparison to make the small change visible on a 360 px display. Keep genuine contact, deformation and direction readable. Check material separation [in Cycles](#lighting-and-materials-in-cycles).
   - Obey [3D spatial typography](spatial-typography.md): ZERO floating explanatory text, words, or plaques inside 3D renders; allow ONLY necessary single-letter markers or authentic built-in diegetic instrument numeric readouts (e.g., an electronic scale's physical recessed 7-segment LED readout `500.0` / `586.4`) declared as `kind=instrument_readout`, `representation=physical_surface`.
5. **Deterministic baking & mandatory strict preflight:**
   - Bake stateful motion for independent frame evaluation. For rigid bodies, bake world transforms to correctly parented location and rotation tracks, then remove the simulation world after verifying the result. For deforming meshes use a compatible baked geometry cache. Verify that all required data resolves from the actual upload. Pack textures and HDRIs.
   - Run `python -X utf8 scripts/colab_cli.py audit-blend --blend <scene.blend> --shards <N> --strict --frame <first-displayed-frame> --report <audit.json>` locally before Colab upload. Resolve strict technical issues. Carry framing risks into the [visual review](visual-gate.md#independent-review-before-presentation).

## Real-Life Grounded Provenance: Draw Scenes from Real Life, Never Imaginary Void Sets

Choose a setting that explains support, drive and scale. A brake assembly belongs on its actual hub with the vehicle established. A mounted latch stays registered to the door and strike. A standalone watch can open in a fitted cradle under [precision studio lighting](precision-product-rendering.md#precision-studio). Preserve context through a recognizable landmark when the surroundings fall outside a macro crop.

Stage the causal view with the [layered 2.5D setting](visual-system.md#layered-environment). A dark finish does not justify a flat void, disappearing host, toy room or unregistered backdrop plane. Preserve evidence colors and avoid fabricated glowing rings, solid wave shapes or mystery props.

## Camera and timing in Cycles

Design the sequence around the question. Reveal the whole, locate the active surfaces, show their interaction and recover the result. Cut for a new comparison or continue through a genuine change of scale. Keep the spoken action dominant at phone size. See [mechanical cinematography](mechanical-cinematography.md) for fly-throughs, macro framing and loop boundaries.

### Motivated Camera Choreography & Eased Physical Timing

Give each move a purpose and a target on the existing motion card. Use `push_to_reveal` for access, `follow_action` along an actuator, `arc_parallax` for depth, `rack_focus_shift` for an attention handoff or `anchored_compare` for a stable reference. Shape the approach and settle with appropriate interpolation. Keep observation steady when the contact itself supplies the motion.

Resolve `mostly_static_camera_staging` and `mechanical_linear_camera_motion` by correcting unmotivated holds or uniform glides. Review the actual composition and pacing separately.

**Time physical changes by their cause.** Use steady motion where justified. For discrete transitions such as latching, buckling or spring release, check the following.
   - **Anticipation / buildup:** Show load, deflection, pressure, or pre-buckle ripple building visibly *before* the threshold breaks.
   - **Asymmetric snap / action (and optional trigger-locked speed ramp):** Accelerate honestly through the physical release or collapse instead of moving at flat constant speed from frame A to frame B. On `instrument / slowed_xN` sub-second threshold events (impact, buckling, latch disengagement, fluid burst), an optional fast-approach → decisive slow-motion window → settled hold timing ramp makes the exact causal trigger unmistakable when paired with a single spoken speed cue.
   - **Proportionate physical settle:** Where real inertia or elasticity applies (tape snap, spring rebound, fluid slosh), add brief damped follow-through/settle — never cartoon jelly bounce on rigid cast steel.
   - **Result hold (`>= 0.8–1.5 s`):** Let the changed state read clearly before cutting away.

### Mandatory captioned sentence-to-keyframe beat review before full Colab render

1. Complete the [visual review](visual-gate.md) in order. Check silhouette against the real host, separation of materials, attachment, force transmission and the result with sound off.
2. **Sync narration and build the captioned beat board:** After creator visual approval and `visual_gate.py verify`, match the reviewed text to the actual states. Re-review any rewrite before production. Synthesize the verified text with the [configured voice](voice-reference.md), align `captions.srt` to the audio, and collect the opening and follow-ups in one review directory. Preserve the bound PNG bytes, use distinct frame numbers and match the timeline rate and origin. For another start index, rebase filenames on review copies only. Check uncovered cues separately; the review set is not evidence for every line.
   ```sh
   python -X utf8 scripts/build_visual_review.py beat-board --stills-dir <stills-dir> --captions <captions.srt> --fps <timeline-fps> --frame-origin <0-or-1> --output <beat-board-dir>
   ```
3. Apply the [1-Second Layperson Pointing Test](viewer-retention-design.md#explain-like-a-human-two-part-mental-model-and-strict-referent-lock) to every panel before the timed hook. Show all parts named by that line and clear every blocker. Keep the complete causal view on the mechanism proof frame. A close insert may isolate an already established interface while the line concerns only that detail.

### Voice-locked timeline, shot distinctness, native 9:16 cameras and sharded Colab renders

Apply these timing and framing checks:

1. **Lock picture timing to the synthesized voice.** Use actual sentence boundaries from continuous narration to place shot boundaries and state changes. Recheck affected timings after any revision; do not assume earlier sentences are unchanged.
2. **Budget the ending before animating it.** Reserve the closing action (key pulled out, door opened) plus `>= 1.0–1.5 s` of picture after the last word. Never shorten the closing line to fit a frame count.
3. **Differentiate real cuts.** Change the visible relationship, scale or viewpoint. Record only actual edits in `design.planned_cut_times_s`. Inspect `indistinct_adjacent_shots` against the exported picture. A continuous spatial reveal can contain several discoveries without a cut.
4. **Add a native 9:16 camera set for Douyin-primary films.** For each shot camera `Cam_X`, add `Cam_X_9x16` (sensor fit vertical, subject re-framed tall, top and bottom quarters kept dark for the feed title and caption zones). Render it as a separate pass (`RES_X=1080 RES_Y=1920 CAMERA_SUFFIX=_9x16`) and compose it with `feed_package.py`, which places full-bleed 9:16 masters under overlaid text and rejects bright text zones. Supply one complete master per aspect; do not splice shots with different packaging modes.
5. **Render only the approved scope.** After the [opening and follow-up stills](visual-gate.md#first-frame-host-check), creator approval and verification, use `scripts/colab_cli.py blender-render` with `--story-script <script> --visual-review <review.json> --strict-modeling-audit` and normal job arguments for the hook and required proofs. Pass G2 and G3 before full expansion. Keep at most two concurrent runtimes. The [shard worker](../assets/colab-blender-shard-worker.py) is not an alternate review or dispatch entry.

### Native driver verification

Preserve `blender_render.driver_version` (`cycles-sequence-2.7`), `crf` and `strict_heuristics` together on new sequence receipts. Verify the heuristic flag against the remote industrial thresholds. The local native-source reader reconstructs the script as bytes and compares both byte count and SHA-256. It never runs the recorded path. For unversioned receipts it tries only documented CRFs, newline conventions and matching heuristic modes with the current template and two source-pinned historical deltas in `config/legacy-driver-deltas.json`. Deltas are inert comparison data against the recorded base template hash. Unknown, partial and mismatched records fail. Historical byte identity supplies provenance only. Retain the strict screen, scene, authorization, media and current gate checks. Do not rewrite old receipts or project locks.

### Physical-State Integrity, F-Curve Semantics and Pre-Colab Numerical Audit

1. **Maintain identity.** Follow the same workpiece across operations. Keep separately movable parts in their real assembly hierarchy. Never substitute a parked copy downstream.
2. **Complete state swaps:** On fracture/shatter/melt swaps, hide the intact parent (`hide_render = True`) on the exact swap frame and keep fragments cleanly clear of supports.
3. **Blender `CONSTANT` forward-segment rule (never wipe the scene to global `LINEAR`):** At hard cuts `f_cut`, set `interp="CONSTANT"` on outgoing `f_cut - 1` so values never bleed across cuts, while keeping **eased `BEZIER` (or per-frame `smoothstep`/physics-eased) curves** on incoming `f_cut` for camera choreography and discrete state-change actuators — reserve `LINEAR` strictly for steady-state constant-rate rotation/flow, never a blanket scene-wide loop that flattens all F-curves to `LINEAR`. (Putting `interp="CONSTANT"` on `f_cut` itself freezes the incoming shot.)
4. **Check the saved state.** Alongside the [strict preflight](#high-poly-industrial-modeling-standard-for-colab-3d), verify [motion and contact](mechanical-kinematics.md#drive-the-assembled-state) in the packed scene. The generic audit cannot verify exact displacement, tooth alignment or assembly order. Preserve the relevant numeric results.

## Lighting and materials in Cycles

Use the [general material standard](material-rendering.md) for substrate choices and [finish guide](precision-product-rendering.md#direct-the-finish) for machined detail. Check the actual Cycles camera under the delivery transform (`purpose=appearance`). Confirm glass thickness and transmission, material separation, readable shadow detail and the changing reflection across the working edge. Review the composite with the real environment and motion. Workbench cannot approve appearance.

## Blender backgrounds and spatial completion

### Scene logic and assembly continuity

For controlled 3D, record the real setting, visible activity and reason they belong together in `design.scene_context.{setting,activity,why_here}`. Check what supports the subject, what moves it, and whether its state, scale, contact shadows and surroundings agree. A riding demonstration needs a credible rider and motion. A stationary drivetrain demonstration can use a complete bicycle on a rear-axle stand with a clear drive source and rear-wheel clearance. Use an actual repair setting when dismantling is the subject.

For `topic_alignment.opening.hook.host_relation=part_of_host` lead with the intact host in action. For a large installation the functional whole may be a bay with its mount and adjoining structure. Log `support_and_drive`, `local_reveal` and `return_to_host` in the existing plan. Choose the [least disruptive view](exploded-view.md#choose-the-least-disruptive-view), preserve landmarks, axes and contact shadows, then verify restoration. Use an exploded view only when it answers the commissioned question or is requested. It never substitutes for the assembled proof.

Before a voiced sample, inspect three distinct full-resolution source frames at full and phone size. Use the existing `design.keyframe_scales` records with file, SHA-256 and observation in `note`. Check `whole_scene.complete_host_visible` and `setting_fits_action`, `object_midshot.mounting_visible` and `same_host`, and `mechanism_closeup.local_reveal_only` and `same_host`. Set each to true only after seeing it. Show these three frames with the existing cover review. At motion review, watch the transition and the exit muted. If viewers see a loose part, a support disappears, the action would be impossible there, or the host is recognizable only from captions, stop and correct the scene. File checks enforce the record. They cannot certify the picture.

For standalone products, establish the support and scale on the same terms as an installed host. Recheck these at the transition back. Assess the [actual appearance](precision-product-rendering.md#direct-the-finish) in motion.

## Character rigging, motion capture and lip sync

Activate ONLY when human hand/body performance genuinely clarifies operation (e.g., pressing a pedal, turning a dial/handle). Prefer reusing a clean local rigged hand/character; separate skeleton, skin weights, and clean contact/grasp timing; verify contact/clipping at normal speed in G2/G3 before expansion.

## Bounded trials and reliable reuse

### Qualify critical assets before whole-film integration

Qualify the hero mechanism's true silhouette, real-host mounting fit, and key moving/deforming state via the [opening-only then follow-up check](visual-gate.md#first-frame-host-check) before expanding. Never polish textures on a wrong silhouette (e.g., a boxy caliper); fix shared geometry or adopt a verified open-licensed 3D model first. See the separate manual resilience protocol in [blender-execution.md](blender-execution.md) (chunked SHA-256 upload, detached `nohup` rendering, remote 1 MB pre-split download, surgical frame-exact patching, prompt `colab stop`).

## Archive used 3D assets in one library

For read-only lookup, give `scripts/find_3d_assets.py` an absolute `--root`, set `SCIENCE_VIDEO_3D_LIBRARY_ROOT`, or set `shared_3d_library_root` in gitignored `config/video-storage.local.json` (in that order). An existing local `shared_3d_library.root` is a last resort; keep the public value null. Missing or inaccessible storage means library unavailable, not an empty catalog. Never substitute the delivery archive. A configured path grants no write permission.

### Standing authorization for library archiving

Read local `shared_3d_library.standing_authorization` in `config/series-profile.json`; when authorized and matching `target_root`, archive reusable verified models cleanly under `<category>/<asset-name>/<version>/` with SHA-256 manifests and license notes without overwriting prior versions.

### Open-licensed models may be adopted directly

**P1 veto · `procedural_toy_vehicle_or_host`.** For every real complex industrial host, including adjacent vehicles, aircraft, vessels and appliances, import a realism-verified high-detail production model under CC0 or CC BY covering commercial adaptation. Reject procedural, Subsurf or curve-built substitute shells, cartoon low-poly proxies and low-detail concepts such as `CarConcept.glb`. If no qualified model is available, stop the affected shots. Document the source URL, creator, license, file SHA-256 and changes. A detailed mechanism or high triangle count cannot qualify the host.

For cars verify stamped character lines and fender curvature, even shutlines, layered clearcoat metallic PBR, multi-element lamp lenses and reflectors, treaded rubber tires, rims and brake discs, glazing thickness with black frit and rubber seals, seats, steering wheel, console, molded door trim and a formed jamb with a sealing flange. Compare the intact first frame side by side with a real photograph from the same angle at full and phone size. Veto any mismatch in silhouette, construction, materials or scale. Inspect opened doors and hidden assemblies separately before accepting a section.

Run `audit-blend --strict` on the packed scene. It screens known proxy identities and clustered base-mesh and curve evidence. Renaming or baking can obscure provenance. Inspect the original asset and perform the [first-frame host check](visual-gate.md#first-frame-host-check) even on a clean report.

1. **Search local & open libraries FIRST:** Always inspect your local CC0/glTF asset library and structured `asset-index.json` via `scripts/find_3d_assets.py`, then fetch use-compatible `CC0`/`CC-BY` models (Poly Haven, Sketchfab CC0, Khronos, NASA/NIH public domain) when a real vehicle, room prop, or host assembly is needed.
2. **Verify license, scale, normals, checksums & internals:** Confirm commercial/modification rights, record creator/license and verify read-only source SHA-256 checksums without mutating archive originals, run `check_glb_export` when inspecting or delivering `.glb` assemblies, import cleanly without auto-running scripts, strip unrelated stickers/brand logos, and adapt/cutaway only what the mechanism requires. Never substitute promotional prerenders for 3D geometry.
