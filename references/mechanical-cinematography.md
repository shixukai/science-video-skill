# Directing a mechanical journey

Use when a physical detail becomes clearer by entering a working assembly. For a comparison needing the same reference frame, hold the view. Choose the simplest move that reveals new evidence.

## Give the viewer a path

Start with the working object at a recognizable angle. Let its first visible action raise the question. Keep the approved intact opening. Carry an identifiable landmark through the reveal, hand the gaze from the driver to the working interface, show one readable event and return to its consequence in the original setting. Give a reason to see each new layer. Cut directly when a flight would delay or obscure the answer.

For a dense passage try a new, meaningful discovery every one or two seconds **inside** the [explanation beat](animation-scene-design.md#beat-by-beat-visual-density-never-let-the-body-go-hollow-after-second-5). A changed clearance, contact, focus handoff or newly exposed shoulder can do this in one take. No cut quota. Slow down to let viewers compare both sides or see an entire cycle. Remove a move that still communicates the same thing when omitted. Never count camera motion alone as subject action.

## Continuous Focal Journey

For advanced controlled 3D, prefer a single spline push from intact host through a local section to the extreme macro contact, then pull back along recognizable geometry. Minimize hard cuts. Hand off focus along one edge, keeping its orientation and the same part IDs through each change in scale. If clearance requires a cut, match the edge and motion phase.

Use the [three tiers](animation-scene-design.md#variable-cadence-motion-choreography) within the take. End fast travel and its 180° blur before braking on a linkage. Lock focus across both working faces through slow contact and the Dwell Hold. Short shutter choices below apply to diagnostic detail, outside fast travel.

## Camera marks

For each significant mark in the existing shot plan record time, camera position relative to the host, target feature, field width at that feature, foreground crossing, focus and what should become readable. Keep a consistent axis, roll and world scale. Check both the master and commissioned alternate framing.

- Start with the coverage needed at phone size. Derive lens and distance from sensor, aspect, working distance and feature size. A millimetre move can span an entire joint. Judge projected change and occlusion, not a minimum translation or a fixed focal length.
- For a flight use a genuine perspective path with near, middle and far elements passing at different rates. Open a real gap first. Pass under a raised cover or between supports. Retain an orientation cue at entry and exit. A crop, zoom or focus pull alone cannot show a passage through depth.
- Approach with controlled acceleration. Smooth position, look direction, framing and focus together. When threading tight gaps between parts, use overshoot-free shape-preserving interpolation (such as Fritsch–Carlson harmonic slopes or monotone cubic handles) so spline overshoot cannot push the lens through a housing or bridge. Pair symmetric C2 quintic smootherstep (`u^3 * (6u^2 - 15u + 10)`) reveal-and-return envelopes with eased camera settlement so lifts and re-seats begin and end with zero velocity and acceleration.
- Ease into a slower observation window. A stable view of both faces during contact often explains more than an orbit. Couple depth of field to local field width so wide establishing marks keep the host legible while macro marks hold the decisive gap and both sides of the contact in focus. On rapid macro impulses (teeth, screws, escapements), shorten the shutter angle (`motion_blur_shutter`) so crisp working edges do not smear into grey arcs. Check the [flight path](exploded-view.md#clearance-and-contact) before rendering.
- Preserve one [mechanism proof frame](visual-gate.md#independent-review-before-presentation) showing the driver, joint, result and host. A closer insert can isolate a detail after that relationship is established. Keep a known edge or pivot and recover the whole. Do not crop out the cause while the spoken line depends on it.

## Example direction

For a spring latch, begin on the door closing. Follow the bevel as it meets the strike. Remove only the near face of the case, using the same strike edge to orient the viewer. Slow beside the bolt nose as it clears the lip. Hold both surfaces in focus until the bolt enters the pocket. Pull out to the seated door. Reuse that contact event for the sound. If the question concerns the latch rather than its construction, leave the assembly together.

## Optional loop

A resolved ending takes priority. For an actual loop, choose a repeatable operating cycle. Match camera pose, field of view, velocity, focus, lighting, part positions and phases at time zero and the virtual endpoint. Rotation may close on a symmetry only if teeth, markings, wear, attachments and downstream parts also repeat. Show a physically reachable reset of the same parts or end on the result. Never swap in a duplicate, teleport through a wall or dissolve to a replacement to skip recovery or close a loop. Never reset a timer, counter or measured result to imply continuity.

Render samples `0…N−1`. Evaluate `N` separately for the boundary check. Compare the decoded last-to-first step with nearby steps on both sides, optionally running `check_loop_seam` from [mechanical_checks.py](../scripts/mechanical_checks.py) to screen dark frames, frozen frames, duplicated seam frames, wrap step ratios and frame-0-to-virtual-`N` RGB parity. Inspect motion direction, flashes, ghosting and duplicated frames directly in playback. Listen across repeated playback for clicks, truncated reverberation, doubled impacts or clipped syllables. For a narrated film a visual echo usually suffices. Preserve [the final answer and audio tail](viral-appeal-and-packaging.md#end-fast-after-explaining-the-mechanism).
