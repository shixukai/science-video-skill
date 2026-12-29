# Working mechanisms

Use for the moving interfaces that carry the explanation on `controlled_3d`. Begin with a working assembly. In a static asset commission check fit and pivot placement only. The [production sequence](engineering-blender.md#mechanical-production) determines when previews are permitted.

## What is actually known

Use the current brief, `plan.motion_chain` and [shotbook motion cards](shotbook.md#motion-cards-shot-recipes-and-event-review). Keep three short entries alongside each disputed claim.

- **Modelled.** Name the inspected drawing, manual, measurement or simulator, the variant, input, reference frame, constraints and observable prediction. Name what actually supplies force or energy separately from what controls release. A timing driver in code does not establish the direction of power flow.
- **Staged.** Identify display-only removal, pauses, time scaling, exaggerated gaps, resets and camera moves. Keep them visibly distinct from service instructions or a real operating state. State a material time or scale change in the explanation when it affects interpretation.
- **Outside the model.** List assumptions that limit the answer. A prescribed trajectory alone cannot establish torque, friction, efficiency, wear, accuracy or deformation under load. Narrow the claim or obtain the missing evidence. Follow [science and rights](science-and-rights.md).

Inspect units, local axes, parents, transforms, part identities, moving pivots and clearance on assembly. Compare the source mesh with the closest planned view. Build from engineering evidence or adapt verified parts. When reusing a model, check its interfaces and record modifications. Never infer invisible internals from a convincing shell.

Scope the precision to the claimed mechanism, shown movement and commissioned measurements. Check causal interfaces even behind an opaque cover. A concealed bearing need not simulate individual rolling elements unless their motion is the proof. Keep support and force direction credible without inventing machining or load tolerances. Skip questions about unshown, unclaimed manufacturing tolerances or service access. For instance, an escalator explanation about how steps stay level needs the roller path and track constraints. It needs no inspection hatch, bearing teardown or removal sequence. A hidden obstruction that makes the step motion impossible still fails. Apply the [four impact checks](quality-acceptance.md#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks) to residuals and contacts. Preserve raw measurements and any mandatory fit checks.

## Drive the assembled state

For a linked train keep a small coupling table in the scene notes. Use a row per relevant pair with source, fixed support, input and output IDs, axis/sign convention, law or event, engagement window, expected result and measured residual. Use one explicit time per sample. Derive motion from the actual inputs, including independent inputs where needed. Keep component-local motion separate from display transforms and the camera. Bake stateful motion before distributing frames.

| Interface | Derive and test |
| --- | --- |
| Parallel spur gears | Use compatible pitch, pressure angle, tooth profile, center distance and initial tooth-to-gap phase (`angle_out = theta_center + pi - pi / teeth_out + (theta_center - angle_in) * teeth_in / teeth_out` for external mesh along centerline bearing `theta_center`). With the same positive axis, external mesh gives Δout = −Δin × teeth_in / teeth_out. Internal mesh has a positive sign. Use carrier-relative motion for a moving carrier. Test unwrapped angles throughout each engaged span. |
| Screw or cam | Advance by signed lead per turn while threaded. For a cam, derive travel from the profile and follower geometry. Check dwell, contact, hard stops and any shown or causally necessary return. |
| Link, latch or escapement | Solve shared pivots, pin limits and engagement order. Show approach, contact, release, travel and the next arrest. An indexer needs discrete events, including the dwell. |
| Flexure or spring | Bind both ends, check the appropriate length or deformation constraint and inspect extrema. For a breathing spiral spring, apply a first-order constant-arc-length radius compensation anchored to zero displacement at the fixed stud instead of uniform radial scaling. A decorative expanding helix cannot demonstrate a load law. |

First test the assembled state numerically at rest, a complete operating cycle where applicable, contact transitions and limits. Inspect evaluated transforms, mesh landmarks and constraint errors in consistent units against source tolerances or justified numerical precision. Timing curves must not break an engagement. If two objects separate, follow [disengagement](exploded-view.md#separate-display-from-operation). Repeat after baking and across shard boundaries. Save the worst frame, units, discrepancy, source and coverage limits with existing diagnostics.

## Reusable checks

Import [mechanical_checks.py](../scripts/mechanical_checks.py) from the installed scripts directory in the project adapter. Available technical screens (never visual, acoustic or engineering acceptance):

- `gear_residuals(driver, driven, teeth_in, teeth_out, *, internal=False, carrier=None)`: unwrapped radian residuals across one engaged span.
- `loop_symmetry_error(start_angle, end_angle, symmetry_order=1)`: signed radian error against the nearest `2*pi / symmetry_order` closure step.
- `monotonic_check(samples, *, direction=1, tolerance=1e-9)`: screens one-way trains, ratchets or escapement advances for backward slip beyond numerical tolerance.
- `sweep(names, pairs, *, start, end, substeps=1, expected_contacts=None)`: in Blender, reports raw `surface_overlaps` (always preserved), aggregated `collision_intervals`, approximate overlap world coordinates (`approx_world_point`), `nearest_camera_surface`, and optional `expected_contacts` annotations constrained by pair, frame window and a verifiable region/face locator (`bounds` with `"world"` or pair-mesh local `space`, and/or evaluated `face_indices`) evaluated per face pair so same-frame penetrations elsewhere stay in `unexpected_surface_overlaps`.
- Opt-in commissioned export checks: `check_loop_seam` (decoded loop frame luma, frozen frames, seam step ratio and dimension-verified virtual frame `N` check), `check_audio_events` (native per-channel PCM headroom, window peak and pre-onset baseline contrast so steady tones cannot pass as transients), and `check_glb_export` (glTF 2.0 binary structure, reference integrity, finite accessors, unit normals, non-negative strictly increasing timestamps and unit rotation quaternions — run only when GLB interchange or delivery is commissioned).

For example, an external 12-to-36 pair with a fixed carrier should give near-zero displacement residuals:

```python
from mechanical_checks import gear_residuals, loop_symmetry_error, monotonic_check
residuals = gear_residuals([0, .3, .6], [0, -.1, -.2], 12, 36)
worst = max(range(len(residuals)), key=lambda i: abs(residuals[i]))
assert monotonic_check([0, .3, .6])["monotonic"]
assert abs(loop_symmetry_error(0, 0.8 * 6.283185307179586, symmetry_order=5)) < 1e-9
```

An initial alignment error or a stationary pair can produce zero displacement residual. Verify the starting phase, visible contact, actual input excursion and expected output independently. For non-geared problems write the appropriate invariant in the adapter. Do not invent a gear test for a linkage.

## Motion and sound share events

Keep one event list on the final presentation clock (for example a JSON array of records carrying `id`, `shot_id`, `part_id`, `event_type`, `frame`, `time_s`, `duration_s`, `level`, `pan`, `distance_cue` and `pause_suppressed`). Each entry connects a shot and part ID, mechanical state change, frame or subframe, sound source and intended timing. Map display pauses and slow motion explicitly. Drive animation, captions where applicable and foley from that mapping. For frame `f` at constant rate, use `t = (f - first_displayed_frame) / fps` plus the edit offset, then `round(t * sample_rate)` for the audio sample. Use actual timestamps for retimed edits.

When authoring dry project-level mechanical foley (kept local to the project until proven across narrated productions), layer multi-modal damped metallic resonances with short filtered noise micro-transients (separating release, impulse and lock phases on discrete ticks), use subtle swept bandpass air/slide cues for machined separations, attenuate gain and stereo width with framing distance, lock RNG seeds for reproducible dry stems, and wrap decay tails circularly only on commissioned loops. Give the dominant event space in the [approved narration](voice-reference.md). During an illustrative freeze, suppress new impulses from the paused train (`pause_suppressed: true`) while letting existing tails decay. A faster camera cannot justify faster ticks. Optionally verify scheduled onset windows and headroom on decoded PCM via `check_audio_events`, then compare event onsets against the decoded mix via actual audio inspection (and optionally listening on headphones and a phone speaker) for masked speech, clicks, truncated tails and double strikes. Record discrepancies on the existing timeline.
