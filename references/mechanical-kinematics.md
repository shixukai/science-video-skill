# Working mechanisms

Use for the moving interfaces that carry the explanation on `controlled_3d`. Begin with a working assembly. In a static asset commission check fit and pivot placement only. The [production sequence](engineering-blender.md#mechanical-production) determines when previews are permitted.

## What is actually known

Use the current brief, `plan.motion_chain` and [shotbook motion cards](shotbook.md#motion-cards-shot-recipes-and-event-review). Keep three short entries alongside each disputed claim.

- **Modelled.** Name the inspected drawing, manual, measurement or simulator, the variant, input, reference frame, constraints and observable prediction. Name what actually supplies force or energy separately from what controls release. A timing driver in code does not establish the direction of power flow.
- **Staged.** Identify display-only removal, pauses, time scaling, exaggerated gaps, resets and camera moves. Keep them visibly distinct from service instructions or a real operating state. State a material time or scale change in the explanation when it affects interpretation.
- **Outside the model.** List assumptions that limit the answer. A prescribed trajectory alone cannot establish torque, friction, efficiency, wear, accuracy or deformation under load. Narrow the claim or obtain the missing evidence. Follow [science and rights](science-and-rights.md).

Inspect units, local axes, parents, transforms, part identities, moving pivots and clearance on assembly. Compare the source mesh with the closest planned view. Retain suitable licensed exterior parts, rebuild only insufficient interfaces from engineering evidence and record modifications. Never infer invisible internals from a convincing shell.

## Drive the assembled state

For a linked train keep a small coupling table in the scene notes. Use a row per relevant pair with source, fixed support, input and output IDs, axis/sign convention, law or event, engagement window, expected result and measured residual. Use one explicit time per sample. Derive motion from the actual inputs, including independent inputs where needed. Keep component-local motion separate from display transforms and the camera. Bake stateful motion before distributing frames.

| Interface | Derive and test |
| --- | --- |
| Parallel spur gears | Use compatible pitch, pressure angle, tooth profile, center distance and initial tooth-to-gap phase. With the same positive axis, external mesh gives Δout = −Δin × teeth_in / teeth_out. Internal mesh has a positive sign. Use carrier-relative motion for a moving carrier. Test unwrapped angles throughout each engaged span. |
| Screw or cam | Advance by signed lead per turn while threaded. For a cam, derive travel from the profile and follower geometry. Check dwell, contact, hard stops and return. |
| Link, latch or escapement | Solve shared pivots, pin limits and engagement order. Show approach, contact, release, travel and the next arrest. An indexer needs discrete events, including the dwell. |
| Flexure or spring | Bind both ends, check the appropriate length or deformation constraint and inspect extrema. A decorative expanding helix cannot demonstrate a load law. |

First test the assembled state numerically at rest, a complete operating cycle where applicable, contact transitions and limits. Inspect evaluated transforms, mesh landmarks and constraint errors in consistent units against source tolerances or justified numerical precision. Timing curves must not break an engagement. If two objects separate, follow [disengagement](exploded-view.md#separate-display-from-operation). Repeat after baking and across shard boundaries. Save the worst frame, units, discrepancy, source and coverage limits with existing diagnostics.

## Reusable checks

Import [mechanical_checks.py](../scripts/mechanical_checks.py) from the installed scripts directory in the project adapter. `gear_residuals` takes unwrapped radians for one engaged span. For example, an external 12-to-36 pair with a fixed carrier should give the following output.

```python
from mechanical_checks import gear_residuals
residuals = gear_residuals([0, .3, .6], [0, -.1, -.2], 12, 36)
worst = max(range(len(residuals)), key=lambda i: abs(residuals[i]))
```

An initial alignment error or a stationary pair can produce zero displacement residual. Verify the starting phase, visible contact, actual input excursion and expected output independently. For non-geared problems write the appropriate invariant in the adapter. Do not invent a gear test for a linkage.

## Motion and sound share events

Keep one event list on the final presentation clock. Each entry connects a shot and part ID, mechanical state change, frame or subframe, sound source and intended timing. Map display pauses and slow motion explicitly. Drive animation, captions where applicable and foley from that mapping. For frame `f` at constant rate, use `t = (f - first_displayed_frame) / fps` plus the edit offset, then `round(t * sample_rate)` for the audio sample. Use actual timestamps for retimed edits.

Give the dominant event space in the [approved narration](voice-reference.md). A release may start a tick, a fastener can chatter while turning, a seating click can mark contact. Vary resonance, stereo position and distance from the actual source. Keep air movement subtle and clearly editorial. During an illustrative freeze, suppress new impulses from the paused train but let existing tails decay. A faster camera cannot justify faster ticks. Compare event onsets with the decoded mix, including silent intervals, edit points and any loop. Listen for masked speech and double strikes. Record discrepancies on the existing timeline.
