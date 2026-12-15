# 3D Animation Production: High-Poly Industrial Blender & Visual-First Craft (v2.0)

Apply the [mandatory visual gate](visual-gate.md) to Blender work. Live stills require `--visual-plan` and, after the [opening alone](visual-gate.md#first-frame-host-check), `--host-review`. Live sequences require `--visual-review`.

3D science videos use **Blender** strictly for **Type-A hard-surface rigid mechanical assemblies** (locks, valves, ratchets, levers, gears, switches, springs, CAD cutaways) or agent-selected **[`vork`](tool-routing.md#vork-execution)** (for invisible fields, waves, Slang GPU particle/volumetric simulations, or custom optical shaders). **Do NOT hand-code natural fluids, weather, acoustic waves, heat streams, humans, or consumer-appliance exteriors out of procedural Blender primitives** — route Type-B fluid/weather/real-life topics and Type-C everyday/human host footage to [`google_flow`](google-flow-production.md). **ALL Blender Cycles rendering—lookdev stills, preflight boards, hook samples, and full sequences—defaults strictly to Google Colab GPU** (`scripts/colab_cli.py`); local Blender is restricted to headless `.blend` authoring, physics baking, and `audit-blend --strict`.

## Five Iron Laws of Controlled 3D (Zero Exceptions)

1. **Silent Visual Causality & Physics-Fit First (Rigid Mechanics Only, Never Toy Schematics):** Verify at G1 that the mechanism is a genuine rigid/mechanical structure suited to CAD/mesh geometry. Design the continuous visual proof BEFORE locking narration so every mechanical beat reads **100% muted**. Never model invisible sound waves, warm air, or fluid breakup as solid plastic noodles (`SoundWave_*`, `WarmAir_*`), egg-head mannequins, or squashed spheres.
2. **Real Host Anchor + Layered 2.5D Environments + Sculpted Subject Lighting (Zero Standalone Studio Defaults or Toy Rooms):** Establish the recognizable real-world machine/host on Frame 0 (using verified open-licensed CAD/glTF hosts or complete sculpted outer housings). Stage every body shot inside [layered 2.5D environments](visual-system.md#layered-environment) (`>= 2` distinct near/far setting layers registered to the camera, distinct from the subject) with verified high-poly CAD host continuity and sculpted high-contrast subject lighting (angled softbox key + rim + negative fill, `>= 15,000` tris of genuine multi-part hardware). Dropping a body shot to a standalone dark studio set or non-layered native environment is blocked unless the user explicitly grants a shot-scoped `allow_environment_downgrade`. **NEVER build cheap washed-out procedural toy rooms** (gray checkerboard floors, primitive box tables, row of brown block books, lollipop potted plants, flat white walls) and **NEVER paste 2-triangle gray cardboard cards (`Stage_MacroBackdrop`)** behind unanchored fragments.
3. **True High-Poly Industrial Silhouettes (Zero Primitive Box or Soap-Bar Substitutes):** Inspect local and open-licensed high-poly CAD/glTF models FIRST (e.g., full vehicles, appliances, tools) and verify real-world engineering silhouettes before writing geometry code. **NEVER build curved, cast, or sculpted industrial hardware or appliance shells out of rectangular boxes, trapezoids, or rounded soap-bars** (e.g., an automotive brake caliper is a ~65° curved arc-swept cast body hugging the disc — NEVER a red brick; a windshield is NEVER a flat blue trapezoid with matchstick cracks).
4. **Causal Context-Preserving Framing (Zero Blind Macro Slivers):** Every explanatory shot keeps **driver/actuator + active mechanism + physical result + recognizable host anchor** readable together in the SAME frame (`28–60 mm` storytelling lenses or translucent/cutaway outer shells). **NEVER zoom `80–105 mm` into a 2 cm material corner** where the viewer loses where the part sits on the machine or what drives it.
5. **Mandatory Pre-Render Human Sample-Frame Gate & Zero Blind Batches:** Start with the [first-frame host check](visual-gate.md#first-frame-host-check). Never blind-render multi-episode batches or copy failed episode templates. Before dispatching full-sequence Colab Cycles renders, render **3–4 full-resolution `1920×1080` key sample stills + unified dark cover** (`scripts/colab_cli.py blender-stills` + `scripts/compose_cover.py --palette dark_terracotta`) and share clickable local links for **creator visual approval**.

## Scope of asset-only tasks

For model, static-preview, or cataloging commissions alone, deliver the editable asset, structure/contact verification, and archive records without inventing narration, shot plans, or G3. Video commissions carry full G1–G5 audiovisual obligations.

## High-poly industrial modeling standard for Colab 3D

Default visual benchmark: **Apple Keynote hardware teardown / Branch Education / Animagraffs precision mechanical cinema (`high_poly_industrial_3d`, modeling profile `high_poly_industrial_v1`)** — full real-world host integration, accurate curved/cast/machined silhouettes, dual-wall cutaways, authentic fasteners/hoses/brackets, and tactile PBR finish separation.

1. **Asset-first real silhouettes & high-poly density (zero toy primitives):**
   - Scan local `cc0_models` (`CarConcept.glb`, Poly Haven glTFs) and open-licensed CAD/glTF libraries (`CC0`/`CC-BY`) FIRST for full host vehicles, rooms, tools, and appliances; verify real-world engineering photos/drawings for every custom-modeled mechanism before coding.
   - **Hard ban on box/cylinder fakes:** Curved cast housings, calipers, levers, brackets, and multi-stepped gears/wheels MUST be authored as true swept arcs, lofted profiles, multi-step lathes, or subdivided sculpted meshes — never beveled cubes (`audit-blend --strict` flags axis-aligned box-like hero meshes as `primitive_box_hero_detected`).
   - **Curvature floors:** Hero cylinders/lathes `>= 64` radial segments (`96–128` for hero rings/rotors/dials); secondary rods/pins/fasteners `>= 32–48` segments; hoses/springs/cables `resolution_u >= 24`, `bevel_resolution >= 8`.
   - **Genuine multi-part density:** Target `>= 50,000` visible evaluated triangles across hero + host scenes (screening floor `>= 25,000` in `colab_cli.py`, checked on **Frame 0 AND body frames** — never inflate counts with hidden junk or lose >70% of scene geometry mid-film).
2. **Machined chamfers, clean normals, real wall thickness & shadow gaps:**
   - Every machined edge receives physical `0.15–0.8 mm` chamfers (`1–3 mm` cast/molded fillets) with `segments >= 3` and angle-limited `Bevel` (`~30°`) + `WeightedNormal` or `EdgeSplit`. Always pass `affect="EDGES"` to `bmesh.ops.bevel()` on cylinder rims in Blender 4.5.
   - Every cutaway shell, housing, duct, and transparent vessel requires **real dual-wall thickness** (never paper-thin single-sided faces) and crisp `0.15–0.5 mm` physical seam gaps between mating parts.
   - Apply `(1.0, 1.0, 1.0)` uniform scale and verify outward normals before bevels, anisotropic brushing, or physics baking.
3. **Functional industrial hardware vocabulary & neural-3D boundary:**
   - Include real functional hardware where the actual machine has it: counterbored ISO 4762 hex-socket bolts, washers, retaining pins, mounting ears, reinforcing ribs, O-ring/seal grooves, diamond knurling, springs, braided hoses with banjo fittings, and cable anchors.
   - Restrict single-image neural 3D (`TRELLIS.2 --geometry-only` MIT / `Hunyuan3D 2.1`) strictly to **organic, crinkled, soft, or matte background props** — never glossy CNC metals, precision mechanisms, or optical glass.
4. **Role-based PBR finish separation & phone-readable physical cues:**
   - Separate fixed frames, moving actuators, elastomers, and working media under the same light: dark matte/powder-coated or sand-cast fixed frames vs. brushed/turned steel or warm brass moving actuators vs. deep matte vulcanized rubber (`linear ~(0.010, 0.011, 0.014)`, `Roughness=0.60–0.88`, `Specular IOR Level=0.12–0.18`) vs. translucent rippled liquids (`IOR`, `visible_transmission=False` on area lights).
   - Size every physical deformation, clearance gap, or directional fluid/thermal cue for **360 px phone readability** (`>= 1.5%–3%` frame height — bold animated deformation, discrete moving flow packets/pulses, or true contact heat glow; **never sub-pixel `<= 1 mm` needles, floating glowing toruses, or cartoon neon bars**).
   - Obey [3D spatial typography](spatial-typography.md): ZERO floating explanatory text, words, or plaques inside 3D renders; allow ONLY necessary single-letter markers or authentic built-in diegetic instrument numeric readouts (e.g., an electronic scale's physical recessed 7-segment LED readout `500.0` / `586.4`) declared as `kind=instrument_readout`, `representation=physical_surface`.
5. **Deterministic baking & mandatory strict preflight:**
   - Bake Bullet/cloth/fluid simulations into quaternion F-curves and remove `rigidbody_world` before Colab multi-shard upload; pack all textures/HDRIs (`bpy.ops.file.pack_all()`).
   - Run **`python -X utf8 scripts/colab_cli.py audit-blend --blend <scene.blend> --shards <N> --strict --report <audit.json>`** locally BEFORE every Colab upload (blocking fake backdrop planes, mid-episode environment deletion, box-substituted hero meshes, non-uniform scales, hollow single-stage glides, dead-static timelines, and uniform constant-speed linear camera ramps).

## Real-Life Grounded Provenance: Draw Scenes from Real Life, Never Imaginary Void Sets

**Every vehicle, room, workshop, tool, and architectural backdrop must come from real everyday life or real industrial manufacturing — and MUST STAY PRESENT across opening, cutaway, comparison, and closing shots.**

1. **Unmistakable real-world host on Frame 0 and throughout:**
   - Automotive brake mechanism → **real complete car (`CarConcept.glb` or full sculpted vehicle quarter) in a bright sunlit service bay / driveway** (body panels, fender wheel arch, brake pedal/line, suspension strut, steering knuckle, concrete floor with safety lines, tool cabinet, lift post), with the curved caliper cut open **in-situ on the car's wheel hub** — NEVER a floating wheel in a pitch-black void or a cutaway pasted on a gray wall.
   - Mechanical safe lock → **full steel safe seated inside a bright, lived-in sunlit home study** (walnut bookcase with hardcover books, warm brass desk lamp, paneled walls, sunlit window), with the **safe door cut open in-situ** so the exterior dial, internal lock case, 3 brass wheels, fence lever, and sliding door deadbolts all remain physically anchored inside the safe door with the warm study softly visible behind.
   - Household/factory mechanisms → authentic sunlit kitchens, bathrooms, offices, or factory halls matching real everyday memory.
2. **High-contrast cutaway staging (ban washed-out procedural toy rooms & cardboard cards):**
   - Keep the real host housing anchored across cuts, and stage internal mechanism cutaways in-situ on a verified high-poly CAD host inside the planned [layered 2.5D environment](visual-system.md#layered-environment) (`>= 2` independently inspectable near/far setting layers via masked plates with reveal margins, projected cards, or separately composited scene passes — a single monolithic all-3D beauty pass does not count as two layers — paired with sculpted broad angled key softbox + crisp rim + negative fill lighting on the 3D hardware so brushed steel, brass, elastomers, and liquids separate sharply; never default to an isolated studio set without explicit user downgrade).
   - **Hard Ban List:** Zero cheap procedural toy rooms (checkerboard floors, primitive box desks, row of brown block books, plastic potted plants, washed-out white walls); zero `Stage_MacroBackdrop` 2-triangle gray cardboard cards; zero solid plastic wave/airflow noodles (`SoundWave_*`, `WarmAir_*`); zero egg-head mannequins; zero soap-bar appliance shells; zero floating glowing rings/halos; zero unintroduced mystery comparison blocks.
3. **Cycles optical & AgX calibration:**
   - Gate thermal/fluid emission strictly with `ShaderNodeLightPath -> Is Camera Ray` (`visible_transmission=False` and `visible_camera=False` on area lights; `visible_glossy=False` on fill strips).
   - Never blast cutaway faces with close-range frontal spotlights (`< 0.6 m` perpendicular to cut plane); use angled directional grazing key + cool rim lighting so brushed aluminum/steel grain stays crisp without whiteout blowout.
   - Calibrate dark linear Rec.709 albedos honestly under AgX (`deep matte rubber ~(0.008–0.014)` with `Specular IOR Level <= 0.18`; `sintered friction pad ~(0.04, 0.03, 0.025)`; `crimson caliper ~(0.38, 0.015, 0.010)`).

## Cinema-Grade Blender Visual Richness: Replicating Live-Action Magnetism in Cycles

1. **Storytelling lens range (`28–60 mm`) — ban blind macro slivers:** Establish host context at `28–40 mm`, stage in-situ causal cutaways at `38–58 mm` keeping upstream driver + active contact + downstream effect in ONE readable frame, and only tighten to `60–70 mm` when host edges and adjacent causal parts remain unmistakable (use an in-situ cutaway window or translucent outer housing instead of blind `85–105 mm` 2 cm corner crops).
2. **Multi-arena progression & discrete hard cuts:** Stage at least **3 distinct purposeful viewpoints/scales/comparisons** across a 45–75 s film (e.g., whole real host in bright setting → in-situ transparent/cutaway mechanism showing full causal chain → controlled 50/50 real-hardware side-by-side failure comparison → active deformation & recovery with result visible → return to whole working host). Target **`4–8 s` per shot** with discrete hard cuts (`>= 1.5–2 cuts / 10 s`, no `> 12 s` static glides).
3. **Dynamic per-beat lighting & optical depth:** Shift mood purposefully across beats (bright sunlit exterior → crisp directional cutaway key + rim separating fixed housing from moving parts → warm thermal/pressure accents during load → clean dual-lit 50/50 comparison) with realistic Cycles DOF bokeh and subtle Compositor `Glare (FOG_GLOW)` for true heat/highlights.
4. **Spoken-verb dominance at 360 px phone scale:** Every physical action (braking halt, elastic shear, snap-back clearance + disc free spin, dial reversal drop-off, fence drop + deadbolt retraction) must visibly dominate the frame **during the exact interval** without relying on narration to guess what moved.

### Motivated Camera Choreography & Eased Physical Timing (Ban Dead Tripods & Global LINEAR)

A sharp model shot on a dead-locked camera with uniform constant-speed `LINEAR` keyframes still reads like a lifeless CAD turntable. Direct every shot's camera path and motion weight before writing Blender animation code:

1. **Choose ONE motivated `camera_move` per shot (ban 5–10 cm "fake drift"):** Every shot declares its camera intent in the brief / animation card:
   - **`push_to_reveal`** — deliberate eased dolly-in (`>= 0.20–0.60 m` travel or `38 → 46 mm` focal breath) synchronized with a trigger engaging or housing opening (including clean in-situ aperture pass-throughs or low-angle component-corridor rail glides that keep surrounding real-world host geometry intact), pulling the viewer's eye into the active interface without text arrows.
   - **`follow_action`** — lateral/vertical tracking parallel to a moving actuator, fluid packet, or sliding workpiece so cause and downstream effect stay centered in frame.
   - **`arc_parallax`** — controlled **`15°–30°` curved arc** around a multi-layer mechanism (with real depth foreground/background parallax — never aimless `360°` orbiting) to expose occluded clearances and 3D depth.
   - **`rack_focus_shift`** — shifting Cycles DOF `focus_distance` (at `f/2.8–f/5.6`) from the foreground external trigger/driver onto the internal responding mechanism (or vice versa) to visually link cause and effect inside one shot.
   - **`anchored_compare`** — locked-off camera reserved strictly for controlled side-by-side A/B proof or precision geometric alignment (keep locked/near-static shots `<= 60%` of the timeline; `audit-blend --strict` flags `mostly_static_camera_staging` above `65%`).
2. **Phrase every moving camera with start-onset, ease-in/out, and settle:** Never interpolate a camera with a bare 2-keyframe `LINEAR` ramp or uniform per-frame `lerp(a, b, u)`. Give moving shots a deliberate physical cadence: brief `0.2–0.4 s` onset orientation → eased `BEZIER` S-curve (or per-frame `smoothstep` / cubic ease-in-out) tied to the causal action → `0.3–0.5 s` settled observation hold on the result. `audit-blend --strict` flags `mechanical_linear_camera_motion` when moving camera shots have zero eased keyframes and near-zero speed variation (`median CV < 0.10`).
3. **Give physical state changes real weight (Anticipation → Snap/Action → Settle → Hold):** Distinguish **steady-state cyclic motion** (fans, continuous shafts, steady fluid streams — `LINEAR` is physically accurate) from **discrete causal transitions** (buckling, latching, valve shutoff, spring snap-back, clutch engagement, thermal expansion):
   - **Anticipation / buildup:** Show load, deflection, pressure, or pre-buckle ripple building visibly *before* the threshold breaks.
   - **Asymmetric snap / action (and optional trigger-locked speed ramp):** Accelerate honestly through the physical release or collapse instead of moving at flat constant speed from frame A to frame B. On `instrument / slowed_xN` sub-second threshold events (impact, buckling, latch disengagement, fluid burst), an optional fast-approach → decisive slow-motion window → settled hold timing ramp makes the exact causal trigger unmistakable when paired with a single spoken speed cue.
   - **Proportionate physical settle:** Where real inertia or elasticity applies (tape snap, spring rebound, fluid slosh), add brief damped follow-through/settle — never cartoon jelly bounce on rigid cast steel.
   - **Result hold (`>= 0.8–1.5 s`):** Let the changed state read clearly before cutting away.

### Mandatory captioned sentence-to-keyframe beat review before full Colab render

Follow this **Visual-First** preflight sequence before dispatching any full-sequence `scripts/colab_cli.py blender-render` job:

1. **Pass Muted Visual-Proof Preflight & Human Sample-Frame Gate FIRST:** Build the real-host / high-contrast industrial 3D scene, pass `scripts/colab_cli.py audit-blend --strict` (blocking box appliances, solid wave/airflow noodles, egg-head mannequins, and 2-tri cardboard cards), follow the [first-frame host check](visual-gate.md#first-frame-host-check) to assemble **3–4 key `1920×1080` Colab stills + dark series cover** (`scripts/colab_cli.py blender-stills` + `scripts/compose_cover.py --palette dark_terracotta`) for **human creator visual approval**, and inspect beat stills **100% MUTED**:
   - *Real silhouette & physics-fit check:* Does the hero look like the genuine real-world machine (curved cast body, authentic hardware, zero box/soap-bar primitives, zero solid plastic noodles pretending to be waves or air)?
   - *High-contrast staging check:* Do metal, brass, elastomer, and active parts separate crisply with sculpted subject lighting inside distinct near/far layered 2.5D environment planes and a real host anchor — zero standalone studio fallback without explicit user downgrade and zero washed-out white checkerboard toy rooms?
   - *Muted causal readability check:* Can a stranger understand *where this sits*, *what drives it*, and *what physical state changed* without a single word of text or audio?
2. **Sync Lean Narration & Build Captioned Beat Board:** Once muted visuals pass, finalize lean conversational narration pointing to those exact verified states, synthesize continuous IndexTTS-2.5 `#5` audio + `captions.srt`, and run:
   ```sh
   python -X utf8 scripts/build_visual_review.py beat-board --stills-dir <stills-dir> --captions <captions.srt> --fps 30 --output <beat-board-dir>
   ```
3. **Pass the 1-Second Layperson Pointing Test on EVERY panel:** Read ONLY the spoken caption beneath each still in `beat-board.jpg` and verify `< 1 s` referent lock, clear fixed-vs-moving anchors, in-frame driver + target + result, and zero P1 blockers before rendering the 0–5 s hook sample or full sequence.

### Voice-locked timeline, shot distinctness, native 9:16 cameras and sharded Colab renders

The 20261210 pin-tumbler film proved this order and exposed what it was missing:

1. **Lock picture timing to the synthesized voice.** Synthesize the continuous narration first, read its sentence boundaries (`synthesize_edge_tts.py --boundaries-out` / IndexTTS paragraph timings), and place every shot boundary and state change on those times. Rewriting only the closing sentence later then leaves earlier boundaries unchanged (measured 0.000 s drift on the first nine sentences), so only the final shot needs re-rendering.
2. **Budget the ending before animating it.** Reserve the closing action (key pulled out, door opened) plus `>= 1.0–1.5 s` of picture after the last word. Never shorten the closing line to fit a frame count.
3. **Make every cut visibly different.** Consecutive shots change scale (wide ↔ close) or move the camera `>= 30°`; two cutaway shots from nearly the same angle read as one long still and are invisible to scene detection. Record the planned cut times in `design.planned_cut_times_s` so `retention_timeline.py` can flag `indistinct_adjacent_shots`. Plan a new visible event every 4–6 s, and show paired counterexamples side by side instead of back to back.
4. **Add a native 9:16 camera set for Douyin-primary films.** For each shot camera `Cam_X`, add `Cam_X_9x16` (sensor fit vertical, subject re-framed tall, top and bottom quarters kept dark for the feed title and caption zones). Render it as a separate pass (`RES_X=1080 RES_Y=1920 CAMERA_SUFFIX=_9x16`) and compose it with `feed_package.py`, which places full-bleed 9:16 masters under overlaid text and rejects bright text zones. Render vertical passes only where the letterboxed subject is too small if budget is tight.
5. **Render shards with the proven worker.** Use [colab-blender-shard-worker.py](../assets/colab-blender-shard-worker.py) through `scripts/colab_cli.py run-ephemeral --env START_FRAME=.. --env END_FRAME=..`: ~320 frames per shard (~25 min on T4 at 28 samples), OPTIX ray tracing with GPU OpenImageDenoise, JPEG frames, one compact MP4 per shard, at most two runtimes in parallel. Render 10 beat stills plus covers first (one short run) to measure seconds per frame before committing to the full sequence.

### Physical-State Integrity, F-Curve Semantics and Pre-Colab Numerical Audit

1. **Single continuous workpiece:** Animate ONE continuous mesh across sequential stages — never park duplicate static lookalikes downstream.
2. **Complete state swaps:** On fracture/shatter/melt swaps, hide the intact parent (`hide_render = True`) on the exact swap frame and keep fragments cleanly clear of supports.
3. **Blender `CONSTANT` forward-segment rule (never wipe the scene to global `LINEAR`):** At hard cuts `f_cut`, set `interp="CONSTANT"` on outgoing `f_cut - 1` so values never bleed across cuts, while keeping **eased `BEZIER` (or per-frame `smoothstep`/physics-eased) curves** on incoming `f_cut` for camera choreography and discrete state-change actuators — reserve `LINEAR` strictly for steady-state constant-rate rotation/flow, never a blanket scene-wide loop that flattens all F-curves to `LINEAR`. (Putting `interp="CONSTANT"` on `f_cut` itself freezes the incoming shot.)
4. **2-second local numerical audit:** Immediately after saving the packed `.blend`, run headless Blender verification (`scripts/colab_cli.py audit-blend --blend <packed.blend> --shards <N> --strict`) asserting non-zero camera/subject motion, eased camera phrasing (zero `mostly_static_camera_staging` / `mechanical_linear_camera_motion` flags), zero `FONT` objects, `(1,1,1)` mesh scales, zero active `rigidbody_world`, and exact physical mechanism displacement/alignment invariants.

## Actual execution of bright lighting and materials

Apply [bright style & industrial material standards](visual-system.md#bright-style-and-premium-materials) and [material rendering](material-rendering.md) directly inside the final Cycles camera (`purpose=appearance`; never Workbench proxies):
- **Distinguish substrates honestly:** Polished chrome/steel reflects continuous studio/HDRI gradients; brushed aluminum/brass aligns anisotropy to the true machining axis; powder-coated/anodized metal shows satin sheen over fine micro-bump; sintered friction linings and matte vulcanized rubber stay deeply matte (`Roughness 0.60–0.88`, low dielectric specular `0.12–0.20`) without chalky whiteout; liquids/glass use physical `IOR`, real wall thickness, and animated flow/ripples.
- **Give curved metal real light to reflect:** Shape cylinders and cast curves with broad angled softboxes/skylights and dark negative-fill flags so specular roll-offs reveal true 3D form and bevel edges without clipping interfaces to pure white.

## Blender backgrounds and spatial completion

### Scene logic and assembly continuity

For controlled 3D, record the real setting, visible activity and reason they belong together in `design.scene_context.{setting,activity,why_here}`. Check what supports the subject, what moves it, and whether its state, scale, contact shadows and surroundings agree. A riding demonstration needs a credible rider and motion. A stationary drivetrain demonstration can use a complete bicycle on a rear-axle stand with a clear drive source and rear-wheel clearance. Use an actual repair setting when dismantling is the subject.

For `topic_alignment.opening.hook.host_relation=part_of_host`, lead with the intact host in action. Establish where the part is mounted before going inside it. For a large installation, the functional whole can be a complete bay with its mounting and adjoining structure. Preserve landmarks across the move. Remove only the obstruction needed to see the contact. Isolate visibility changes from exterior shots, confirm the intact state after the reveal and keep the same lighting, spatial axes and parts. An explicitly commissioned exploded view needs an intelligible transition and restoration. Log `support_and_drive`, `local_reveal` and `return_to_host` in the same scene plan.

Before a voiced sample, inspect three distinct full-resolution source frames at full and phone size. Use the existing `design.keyframe_scales` records with file, SHA-256 and observation in `note`. Check `whole_scene.complete_host_visible` and `setting_fits_action`, `object_midshot.mounting_visible` and `same_host`, and `mechanism_closeup.local_reveal_only` and `same_host`. Set each to true only after seeing it. Show these three frames with the existing cover review. At motion review, watch the transition and the exit muted. If viewers see a loose part, a support disappears, the action would be impossible there, or the host is recognizable only from captions, stop and correct the scene. File checks enforce the record. They cannot certify the picture.

Spatial context and value contrast determine whether a mechanism looks like precision hardware or a cheap toy:
- **Authentic host context, never procedural toy rooms:** Anchor Frame 0 on a verified high-poly CAD/glTF host or authentic physical assembly. **Never hand-code low-poly white rooms** (checkerboard tiles, block tables, row of brown rectangles as books, lollipop plants) — if a topic depends on rich human rooms, streets, weather, or fluids, route those shots to `google_flow` AI realism instead of faking them in Blender.
- **Sculpted high-contrast lighting inside layered 2.5D environments:** During internal mechanical breakdowns, use angled key + rim + negative fill subject lighting with grounded contact surfaces and surrounding host housing to provide sharp metal/brass/fluid separation *while preserving* the mandatory layered 2.5D near/far setting layers (and never substituting a bare studio backdrop or 2-triangle gray cardboard card without an explicit user-authorized `allow_environment_downgrade`).
- **Review at every gate:** Share 3–4 full-res `1920×1080` sample stills + dark cover with the creator before full rendering, and check full-res frames across the timeline for crisp value separation and silhouette fidelity.

## Character rigging, motion capture and lip sync

Activate ONLY when human hand/body performance genuinely clarifies operation (e.g., pressing a pedal, turning a dial/handle). Prefer reusing a clean local rigged hand/character; separate skeleton, skin weights, and clean contact/grasp timing; verify contact/clipping at normal speed in G2/G3 before expansion.

## Bounded trials and reliable reuse

### Qualify critical assets before whole-film integration

Qualify the hero mechanism's true silhouette, real-host mounting fit, and key moving/deforming state in 1080p Colab stills BEFORE animating or rendering 10+ cuts. Never polish textures on a wrong silhouette (e.g., a boxy caliper); fix shared geometry or adopt a verified open-licensed 3D model first. Reuse local GPU/Colab execution rules in [blender-execution.md](blender-execution.md) (chunked SHA-256 upload, detached `nohup` rendering, remote 1 MB pre-split download, surgical frame-exact patching, prompt `colab stop`).

## Archive used 3D assets in one library

### Standing authorization for library archiving

Read local `shared_3d_library.standing_authorization` in `config/series-profile.json`; when authorized and matching `target_root`, archive reusable verified models cleanly under `<category>/<asset-name>/<version>/` with SHA-256 manifests and license notes without overwriting prior versions.

### Open-licensed models may be adopted directly

1. **Search local & open libraries FIRST:** Always inspect your local CC0/glTF asset library (`CarConcept.glb`, Poly Haven glTFs) and structured `asset-index.json` via `scripts/find_3d_assets.py`, then fetch use-compatible `CC0`/`CC-BY` models (Poly Haven, Sketchfab CC0, Khronos, NASA/NIH public domain) when a real vehicle, room prop, or host assembly is needed.
2. **Verify license, scale, normals & internals:** Confirm commercial/modification rights, record creator/license/hash, import cleanly without auto-running scripts, strip unrelated stickers/brand logos, and adapt/cutaway only what the mechanism requires. Never substitute promotional prerenders for 3D geometry.
