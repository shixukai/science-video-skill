# 3D Animation Production: High-Poly Industrial Blender & Visual-First Craft

Use this guide for the [controlled 3D route](../SKILL.md#route-isolation-load-only-the-active-route). For an authorized isolated local visual test use [private G1-A](review-operations.md#private-g1-a-experiment). Diagnose flat shading and low detail with the [isolated surface study](review-operations.md#isolated-surface-study). For production, apply the [visual gate](visual-gate.md) before spending GPU time. Keep the real host visible, show the working connection and reveal the result at the scale where viewers can judge it. Check the [layered 2.5D setting](visual-system.md#layered-environment) and directed lighting in the actual frames.

## Scope of asset-only tasks

For model, static-preview, or cataloging commissions alone, deliver the editable asset, structure/contact verification, and archive records without inventing narration, shot plans, or G3. Video commissions carry full G1–G5 audiovisual obligations.

## Mechanical production

Use these directions as tasks within the [existing stages](../SKILL.md#production-sequence). Share one brief, scene, shotbook and review history. Use only the steps needed for the commission. No extra approval rounds or automatic full-length demonstration.

| When | Direction for the assigned work |
| --- | --- |
| G1, direction | Inspect available sources before choosing a reveal. Separate the engineering reference from the appearance photo. For authorized style clips, sample the opening, transitions and ending. Note camera, light, rhythm, sound and what changes. Do not reuse the shots. If the approach is open, contrast two viable views within the existing hook candidates and recommend the one that makes the disputed relation easiest to see. Record the visual constants and risks on the design board. |
| G1, place and camera | For a real setting, choose the depths that must move or occlude. Use [panoramas and physical sets](#panoramas-and-physical-sets) to source the environment, size the visible crop and register the World when useful. |
| G1, working assembly | Build one instrumented [working mechanism](mechanical-kinematics.md). Compare a cycle with the source. Identify what is modelled, staged and unknown. Test numerically without producing episode imagery. |
| G1, reveal and proof | Select a [reveal](exploded-view.md), a motivated [camera path](mechanical-cinematography.md) and a [finish](precision-product-rendering.md) where needed. Preserve the working rig. Run the [visual gate](visual-gate.md) in order. The first displayed image stays intact. Use the existing mechanism, result and optional detail roles for the decisive views. |
| G2–G3, review and repair | After approval, use the existing timed hook, rough cut and risk sample. Inspect the assembled cycle, hardest transition, re-engagement, audio event and exit. If a polished mechanism still reads like a catalogue, keep the assets and redesign the path of discovery. Compare revisions at matching instants under [failure handling](quality-acceptance.md#handling-failures). |
| G4–G5, export | Render the approved scope, timing and settings. Decode the full export, check frame count, timestamps, sound and joins, inspect a contact sheet from it and watch and listen through. Verify any commissioned loop or GLB deliverable. Keep the series cover separate. Measure any requested size-limited copy independently. For editable handoffs, reopen the scene and check camera, motion and dependencies. Document rebuild commands, versions, seeds, rights, unsupported effects and actual costs: expect exact byte/SHA-256 identity on deterministic authored assets (meshes, baked tracks, dry audio, GLB) and high perceptual/PSNR parity under locked seeds/samples across GPU Cycles path-tracing hardware rather than bit-identical pixels. Separate measured render time from elapsed production time. |

## High-poly industrial modeling standard for Colab 3D

Default visual benchmark: **Apple Keynote hardware teardown / Branch Education / Animagraffs precision mechanical cinema (`high_poly_industrial_3d`, modeling profile `high_poly_industrial_v1`)** — full real-world host integration, accurate curved/cast/machined silhouettes, dual-wall cutaways, authentic fasteners/hoses/brackets, and tactile PBR finish separation.

1. **Reference-based silhouettes and high-poly density**
   - [Build, reuse or combine models](#model-sources-and-industrial-hosts) for hosts, settings, tools and mechanisms. Verify shapes and working relationships against engineering photographs or drawings before modeling.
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
   - Preserve [functional and depicted clearances](mechanical-kinematics.md#what-is-actually-known). Use framing, a section or a comparison to make the small change visible on a 360 px display. Keep genuine contact, deformation and direction readable. Check material separation [in Cycles](#lighting-and-materials-in-cycles).
   - Obey [3D spatial typography](spatial-typography.md): ZERO floating explanatory text, words, or plaques inside 3D renders; allow ONLY necessary compact markers or authentic built-in diegetic instrument numeric readouts (e.g., an electronic scale's physical recessed 7-segment LED readout `500.0` / `586.4`) declared as `kind=instrument_readout`, `representation=physical_surface`.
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
2. **Sync narration and build the captioned beat board:** After visual approval (`user` or `delegated_director`) and `visual_gate.py verify`, match the reviewed text to the actual states. Re-review any rewrite before production. Synthesize the verified text with the [configured voice](voice-reference.md), align `captions.srt` to the audio, and collect the opening and follow-ups in one review directory. Preserve the bound PNG bytes, use distinct frame numbers and match the timeline rate and origin. For another start index, rebase filenames on review copies only. Check uncovered cues separately; the review set is not evidence for every line.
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
5. **Render only the approved scope.** After the [opening and follow-up stills](visual-gate.md#first-frame-host-check), visual approval (`user` or `delegated_director`) and verification, use `scripts/colab_cli.py blender-render` with `--story-script <script> --visual-review <review.json> --strict-modeling-audit` (and `--adaptive-min-samples <N>` when locking Cycles minimum adaptive sampling so `.blend`-embedded low defaults such as `8` cannot silently downgrade quality) and normal job arguments for the hook and required proofs. Heuristic modeling warnings remain advisory unless `--strict-heuristics` is explicitly enabled; physical hard faults always block. Pass G2 and G3 before full expansion. Keep at most two concurrent runtimes. The [shard worker](../assets/colab-blender-shard-worker.py) is not an alternate review or dispatch entry.

### Native driver verification

Preserve `blender_render.driver_version` (`cycles-sequence-2.7`), `crf`, `strict_heuristics` and any explicit `adaptive_min_samples` together on new sequence receipts. Verify the heuristic flag against the remote industrial thresholds. The local native-source reader reconstructs the script as bytes and compares both byte count and SHA-256. It never runs the recorded path. For unversioned receipts it tries only documented CRFs, newline conventions and matching heuristic modes with the current template and two source-pinned historical deltas in `config/legacy-driver-deltas.json`. Deltas are inert comparison data against the recorded base template hash. Unknown, partial and mismatched records fail. Historical byte identity supplies provenance only. Retain the physical audit, scene, authorization, media and current gate checks. Do not rewrite old receipts or project locks.

### Physical-State Integrity, F-Curve Semantics and Pre-Colab Numerical Audit

1. **Maintain identity.** Follow the same workpiece across operations. Keep separately movable parts in their real assembly hierarchy. Never substitute a parked copy downstream.
2. **Complete state swaps:** On fracture/shatter/melt swaps, hide the intact parent (`hide_render = True`) on the exact swap frame and keep fragments cleanly clear of supports.
3. **Blender `CONSTANT` forward-segment rule (never wipe the scene to global `LINEAR`):** At hard cuts `f_cut`, set `interp="CONSTANT"` on outgoing `f_cut - 1` so values never bleed across cuts, while keeping **eased `BEZIER` (or per-frame `smoothstep`/physics-eased) curves** on incoming `f_cut` for camera choreography and discrete state-change actuators — reserve `LINEAR` strictly for steady-state constant-rate rotation/flow, never a blanket scene-wide loop that flattens all F-curves to `LINEAR`. (Putting `interp="CONSTANT"` on `f_cut` itself freezes the incoming shot.)
4. **F-Curve Bezier handle recalculation iron rule:** Whenever a script modifies existing `BEZIER` keyframe values (`kp.co.y`) — especially on active camera `location` / `rotation_euler` / `rotation_quaternion` and camera data `lens`, `dof.focus_distance`, or `dof.aperture_fstop` — reset the affected handles to `AUTO_CLAMPED` (or convert dense baked / constant-rate segments to `LINEAR` and outgoing hard-cut frame `f_cut - 1` to `CONSTANT`) and call `fcurve.update()`. Never translate stale Bezier handles by a delta (`kp.handle_*.y += delta`) or mix dense 3-frame `BEZIER` keyframes with value overwrites, which preserves stale tangents and creates 10 Hz sub-interval overshoot or aperture pumping.
5. **Automatic pre-render F-Curve overshoot, high-frequency jitter and hard-cut shutter guard:** Before full Cycles rendering, `scripts/colab_cli.py audit-blend` (and the embedded preflight in `blender-render`) automatically inspects active camera pose, lens, focus distance and aperture F-curves (including Blender 4.5 slotted actions) to block sub-interval Bezier overshoot (`fcurve_bezier_overshoot`) and sustained high-frequency sawtooth jitter (`camera_or_aperture_hf_jitter`), and flags non-zero `render.motion_blur_shutter` across hard-cut boundaries when `use_motion_blur` is enabled (`hard_cut_nonzero_motion_blur_shutter`). Zero `motion_blur_shutter` on both sides of every hard cut (`f_cut - 1` and `f_cut` under default `CENTER` shutter) before rendering.
6. **Check the saved state.** Alongside the [strict preflight](#high-poly-industrial-modeling-standard-for-colab-3d), verify [motion and contact](mechanical-kinematics.md#drive-the-assembled-state) in the packed scene. The generic audit cannot verify exact displacement, tooth alignment or assembly order. Preserve the relevant numeric results.

## Lighting and materials in Cycles

Use the [general material standard](material-rendering.md) for substrate choices and [finish guide](precision-product-rendering.md#direct-the-finish) for machined detail. Check the actual Cycles camera under the delivery transform (`purpose=appearance`). Confirm glass thickness and transmission, material separation, readable shadow detail and the changing reflection across the working edge. For overhead or enclosed-housing cutaways, avoid camera near-clip openings whose clipped shell still blocks light: use [capped real sections or shot-specific visibility](exploded-view.md#choose-the-least-disruptive-view), verify exposed interior geometry and illumination after any camera-angle change, and inspect locally because a non-black whole frame cannot rule out crushed pitch-black cavities while intentional shadows and dark materials must be preserved. Review the composite with the real environment and motion. Workbench cannot approve appearance.

## Blender backgrounds and spatial completion

### Scene logic and assembly continuity

For controlled 3D, record the real setting, visible activity and reason they belong together in `design.scene_context.{setting,activity,why_here}`. Check what supports the subject, what moves it, and whether its state, scale, contact shadows and surroundings agree. A riding demonstration needs a credible rider and motion. A stationary drivetrain demonstration can use a complete bicycle on a rear-axle stand with a clear drive source and rear-wheel clearance. Use an actual repair setting when dismantling is the subject.

For `topic_alignment.opening.hook.host_relation=part_of_host` lead with the recognizable working assembly in action. A local view of the mount and adjoining structure can establish the functional whole even with natural occlusion. Log `support_and_drive`, `local_reveal` and `return_to_host` in the existing plan. Choose the [least disruptive view](exploded-view.md#choose-the-least-disruptive-view), preserve landmarks, axes and contact shadows, then verify restoration. Use an exploded view only when it answers the commissioned question or is requested. It never substitutes for the assembled proof.

Before a voiced sample, inspect three distinct full-resolution source frames at full and phone size. Use the existing `design.keyframe_scales` records with file, SHA-256 and observation in `note`. Check `whole_scene.complete_host_visible` and `setting_fits_action`, `object_midshot.mounting_visible` and `same_host`, and `mechanism_closeup.local_reveal_only` and `same_host`. For `complete_host_visible`, judge whether the functional whole is recognizable in context under the [opening standard](visual-gate.md#first-frame-host-check). A distant view of the entire vehicle or vessel is unnecessary. Set each flag to true only after seeing the required relationship. Show these three frames with the existing cover review. At motion review, watch the transition and the exit muted. If viewers see a loose part, a support disappears, the action would be impossible there, or the host is recognizable only from captions, stop and correct the scene. File checks enforce the record. They cannot certify the picture.

For standalone products, establish the support and scale on the same terms as an installed host. Recheck these at the transition back. Assess the [actual appearance](precision-product-rendering.md#direct-the-finish) in motion.

### Panoramas and physical sets

On a new in-place shot, start with the user's sightline and the [setting that persists into the reveal](visual-system.md#layered-environment). A useful division of work is a distant landscape in the World, a physical deck and rails providing contact and occlusion, and independently aimed lights shaping the mechanism. Keep a complete working host. A World can supply one visible far layer if independently inspectable. For example, isolate the rail pass and the World background and confirm both change the final view when hidden. Lighting alone supplies none. Keep `mode:layered` when the actual set meets that standard. Bind distinct scene paths for packed layers and host. A panorama as the only setting layer falls under the existing downgrade rule. Preserve valid approved treatments.

Use [source lookup](#find-and-verify-an-environment), [angular sampling](#size-the-visible-panorama) and [World setup](#register-the-world-in-blender-45) only as needed. For an interior or a moving viewpoint, [build the visible depth](#match-depth-to-the-camera).

#### Find and verify an environment

1. When sourcing an environment map, check the [authorized local library](#archive-used-3d-assets-in-one-library) and cleared cache first. From the Skill root, with the library configured, try `python -B -X utf8 scripts/find_3d_assets.py --kind environment --query "city"`. Try the asset ID or a simpler term without the kind filter if catalogued differently. Inspect errors and depth limits. For loose files in a known local cache use `Get-ChildItem -LiteralPath $cache -File | Where-Object Extension -in '.hdr','.exr'` in PowerShell. Check any nested directories within scope separately. Match provenance and recompute `Get-FileHash -LiteralPath $file -Algorithm SHA256`. For prior work, verify [specific reuse permission](production-checkpoints.md#prior-episode-permissions) before opening or extracting anything. Blender's bundled `datafiles/studiolights/world` can provide small tests after checking its adjacent license and actual image size.
2. If needed, search [Poly Haven HDRIs](https://polyhaven.com/hdris) or [ambientCG](https://ambientcg.com/list?type=hdri) by location, distance to the skyline, light and season. For example, compare [Portland Landing Pad](https://polyhaven.com/a/portland_landing_pad) for distant midday offices with [Industrial Sunset 02](https://polyhaven.com/a/industrial_sunset_02) for a warm factory silhouette. [Day Environment HDRI 022](https://ambientcg.com/a/DayEnvironmentHDRI022) suggests woodland. Screen for nearby trees that would need parallax. A pure sky needs a built horizon when the place matters. Check the **specific** page, author, file variant and terms at retrieval.
3. [Poly Haven's license](https://polyhaven.com/license) covers downloadable CC0 assets. Its site terms exclude example renders and prohibit unauthorized scraping. [ambientCG's license](https://docs.ambientcg.com/license/) expressly includes material preview renders. Use previews only for selection here. Both libraries allow commercial use, adaptation and distribution of CC0 assets without mandatory asset credit. [CC0](https://creativecommons.org/publicdomain/zero/1.0/) leaves other rights such as privacy and trademarks intact. Inspect faces, signs, plates, artwork and reflected interiors across the entire used arc, including off-camera reflection sources. Replace conflicting assets. Clear private inputs and any remote transfer separately. Keep project-only plates out of shared caches and other productions. Search with generic descriptions instead of sending project files.
4. For optional metadata lookup follow [Poly Haven API terms](https://github.com/Poly-Haven/Public-API/blob/master/ToS.md) and [ambientCG v3](https://docs.ambientcg.com/api/v3/assets/). Identify the actual tool in the user agent and visibly credit Poly Haven where live results appear. Recheck service terms before automating. Cache useful selections within scope. This PowerShell example queries metadata only. If a variant is absent or service unavailable, inspect the asset page and select a confirmed variant.

```powershell
$ua = 'ScienceVideoProduction-WorldLookup/1.0 (Blender environment selection)'
$api = 'https://api.polyhaven.com'
$asset = 'portland_landing_pad'
$meta = Invoke-RestMethod -UserAgent $ua -TimeoutSec 20 -Uri "$api/info/$asset" -ErrorAction Stop
$ph = Invoke-RestMethod -UserAgent $ua -TimeoutSec 20 -Uri "$api/files/$asset" -ErrorAction Stop
"Poly Haven | $asset"
$meta | Select-Object name,max_resolution,authors
$ph.hdri.'8k'.exr | Select-Object url,size | Format-List
$ac = Invoke-RestMethod -UserAgent $ua -TimeoutSec 20 -Uri 'https://ambientcg.com/api/v3/assets?type=hdri&q=forest&limit=3&include=title,url,tags' -ErrorAction Stop
'ambientCG'
$ac.assets | Select-Object id,url,tags | Format-List
```

`max_resolution` describes the source ceiling. Download size is in bytes. For the chosen file verify decoded dimensions, projection and color interpretation in Blender (`tuple(image.size)`, `image.colorspace_settings.name`). Inspect its exposure range, sun and shadow direction, horizon height, weather, vegetation, seams and distracting detail in the intended view and in polished surfaces. Record why it fits and any limited use in the existing [asset ledger](science-and-rights.md#asset-ledger) with source ID, author, URLs, date, variant, dimensions, hash, license evidence, credit and processing. Recheck on reuse. Keep source files and evidence outside the Skill. Treat a licensed HDRI as a texture dependency of the real native scene with its file and SHA-256 in `origin.dependencies` as applicable. Pack, reopen and verify resolution before authorized transfer. Never classify a panorama as a native mesh, a photographed observation of the event or a self-created image.

#### Size the visible panorama

For a full 360° × 180° equirectangular image of decoded size `W × H`, a level central view covering horizontal angle `a` degrees samples about `W × a / 360` source columns across the frame. Start near `W = output_width × 360 / a` for an in-focus background. Check height separately with `H × vertical_angle / 180`. Use the tightest **visible** field after lens changes, aspect fit, stabilization and crops, separately for each delivery camera. For a centered horizontal-fit perspective camera, `a = degrees(2 × atan(sensor_width / (2 × lens)))` with matching units. For other fits measure the angle between the actual edge rays. For a small visible window compare its own angle to its displayed pixels.

At 1920×1080, a 90° horizontal view takes about 1024, 2048 or 4096 columns from widths 4096, 8192 or 16384. Start near 8K for a sharp skyline. At 45° those counts halve, suggesting 16K. At 30° even 16K supplies only about 1365 columns. Test a genuinely sharper 24K source (24576 gives 2048) or build that sector. A 4K map may suffice behind defocus or for broad illumination. Resolution labels say nothing about HDR range. Verify linear highlight detail, particularly for sun and glass. Upscaling cannot recover it.

This is an angular average. Rectilinear edges stretch, poles and pitch distort the estimate, and stitching, filtering, focus, motion and encoding change perceived detail. Check the worst crop at 1:1 and in playback. A narrow sharp reflection can demand more detail than the background. Budget decoded memory before choosing. At RGBA float32, `W × H × 16` bytes gives 128 MiB, 512 MiB, 2 GiB and 4.5 GiB respectively for those four 2:1 widths, before other allocations. Check actual peak VRAM and texture limits with geometry, passes and denoising. Reduce unused detail or separate a lighter lighting map from a sharp visible sector when necessary.

#### Register the World in Blender 4.5

- In the World shader editor use Texture Coordinate **Generated** → Mapping (**Vector**, unit scale) → [Environment Texture](https://docs.blender.org/manual/en/4.5/render/shader_nodes/textures/environment.html) (**Equirectangular**) → Background (Color input, shader output) → World Output Surface. Check the scene World in rendered view with Film Transparent off for a visible sky. Match the source's linear primaries under [color management](https://docs.blender.org/manual/en/4.5/render/color_management.html). Avoid baking a display look into the lighting texture.
- Level the source once against verticals and a level camera. Turn Mapping Z to register a landmark and the dominant light with the set. Keep it fixed in world space across the move and reverse angles. A camera tilt moves the apparent horizon. Check up/down extremes, poles, nadir and camera shift against modeled floor and verticals. Correct a bad capture or change map if those cannot agree. Never attach the World to the camera.
- Inspect a neutral matte surface, a glossy edge and any real glazing under the delivery transform. Set World Strength for illumination, then balance the independent key, fill and rim against the recorded sun or windows. Avoid double shadows. Set exposure for the whole setup and check highlight roll-off, contact shadow and silhouette through motion. If splitting maps in Cycles, use [Light Path](https://docs.blender.org/manual/en/4.5/render/shader_nodes/input/light_path.html) **Is Camera Ray** as Mix Shader factor between two aligned Background shaders (first lighting, second direct view). Reflections and transmitted rays can still see the first branch. Keep enough detail there or explicitly route glossy and transmission paths to a matching source. Check both sides of glass and compare the proxy with Cycles.

#### Match depth to the camera

- **Outdoor turn.** A fixed-center pan or tilt (`rotation_only`) reveals new angles without translation parallax. A lens zoom (`optical_only`) changes magnification and field of view from one position. Keep rails registered to the deck and the horizon consistent through the turn. An orbit or dolly moves the camera center even when the subject stays centered.
- **Indoor side move.** A World has effectively infinite depth. For a lateral perspective move (`perspective_move`) at fixed orientation and lens, displacement in pixels is roughly `focal_length_px × lateral_travel / depth`, where `focal_length_px = frame_width_px / (2 × tan(horizontal_angle / 2))`. Use camera-space depth and travel in matching units. A jamb should pass the farther wall faster. Build nearby walls, reveals, frame thickness, sill and floor to scale, reserving the map for distant windows or illumination. For modest moves, project a cleared rectilinear plate from a **fixed source camera** onto measured surfaces with [UV Project](https://docs.blender.org/manual/en/4.5/modeling/modifiers/modify/uv_project.html), matching lens and aspect. Move a separate render camera. Alternatively split occluders onto correctly placed cards with clean extended backs. Check extremes for stretched sides, holes, doubles, baked shadows and reflections. Model newly visible faces, shorten the travel or cut on a shared edge when the source has no coverage.
- **Fixed macro.** Lock the camera, keep a mounting edge and inspectable setting depths, then let the mechanism change against them. Check the same pivot and occlusion before, during and after the action. Neither a locked view nor orthographic translation needs invented differential drift. Use the [actual frame and motion checks](visual-gate.md#independent-review-before-presentation) in order.

## Character rigging, motion capture and lip sync

Activate ONLY when human hand/body performance genuinely clarifies operation (e.g., pressing a pedal, turning a dial/handle). Prefer reusing a clean local rigged hand/character; separate skeleton, skin weights, and clean contact/grasp timing; verify contact/clipping at normal speed in G2/G3 before expansion.

## Bounded trials and reliable reuse

### Qualify critical assets before whole-film integration

Qualify the hero mechanism's true silhouette, real-host mounting fit, and key moving/deforming state via the [opening-only then follow-up check](visual-gate.md#first-frame-host-check) before expanding. Never polish textures on a wrong silhouette (e.g., a boxy caliper); correct the geometry against the reference before detailing. See the separate manual resilience protocol in [blender-execution.md](blender-execution.md) (chunked SHA-256 upload, detached `nohup` rendering, remote 1 MB pre-split download, surgical frame-exact patching, prompt `colab stop`).

## Archive used 3D assets in one library

For read-only lookup, give `scripts/find_3d_assets.py` an absolute `--root`, set `SCIENCE_VIDEO_3D_LIBRARY_ROOT`, or set `shared_3d_library_root` in gitignored `config/video-storage.local.json` (in that order). An existing local `shared_3d_library.root` is a last resort; keep the public value null. Missing or inaccessible storage means library unavailable, not an empty catalog. Never substitute the delivery archive. A configured path grants no write permission.

### Standing authorization for library archiving

Read local `shared_3d_library.standing_authorization` in `config/series-profile.json`; when authorized and matching `target_root`, archive reusable verified models cleanly under `<category>/<asset-name>/<version>/` with SHA-256 manifests and license notes without overwriting prior versions.

## Model sources and industrial hosts

Project modeling, reuse of a suitable rights-cleared model and a mix of both are ordinary choices. Model directly in Blender or CAD, including procedural, parametric, subdivision and curve workflows. No exception, library search, download, failed-search evidence or proof of unavailability is required to build a model. Keep the editable source, design and [actual geometry evidence](visual-system.md#layered-environment).

Use the same standard for featured and neighboring vehicles, aircraft, vessels, appliances and other industrial hosts. Check silhouette, construction, scale, materials, support, motion and fit against the relevant references. A confirmed toy, cartoon or concept stand-in for the real host is a P0 failure on the affected shots, whatever its origin.

For cars compare the visible panel shapes, finish, glazing, wheel or door construction that establishes identity and the claimed action. Use a comparable real photograph at full and phone size. Apply the [opening standard](visual-gate.md#first-frame-host-check). Check hidden assemblies where they affect the explanation, shown movement or an explicit requirement.

Run `audit-blend --strict` on the packed scene. The legacy code `procedural_toy_vehicle_or_host` flags a possible proxy based on known identities or clustered mesh and curve cues. Inspect the source and evaluated geometry. Preserve strict checks and the [first-frame host comparison](visual-gate.md#first-frame-host-check) regardless of the report. A tool, file format or triangle count alone cannot establish quality or authorship.

### Open-licensed models may be adopted directly

If reuse suits the shot, you may consult the [authorized library](#archive-used-3d-assets-in-one-library) or an external source. Verify the original source, creator, license evidence, commercial and adaptation scope, attribution, file SHA-256, dependencies and modifications under [licensed 3D model inputs](science-and-rights.md#licensed-3d-model-inputs). Keep archive originals read-only. Inspect scale, normals, fit and internal geometry. Import with script execution disabled, remove unrelated branding and run `check_glb_export` for GLB inspections and deliveries. Exclude promotional renders. If rights are unclear, withhold that input and any dependent output until cleared or replaced.
