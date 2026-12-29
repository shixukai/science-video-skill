# Selecting and staging a mechanical reveal

Use on `controlled_3d` after [testing the working assembly](mechanical-kinematics.md#drive-the-assembled-state). Preserve the approved assembly, poses, materials, camera references and previous output. Add the reveal as a reversible display layer in a new version.

## Choose the least disruptive view

| Question | Treatment | Keep visible |
| --- | --- | --- |
| Which surface stops the motion? | Local section or controlled transparency | Both contacting faces, support, wall thickness and result |
| How does one stage drive another? | Track along the assembled train, remove only the obstruction | Input, coupling and output at engagement |
| What fits inside what, or how is it assembled? | Staggered exploded view and return | Registration landmarks, order, mating features and a stable base |
| What changes on the outside? | Exterior action or matched comparison | The operating condition and its consequence |

A reveal is a presentation choice within the commission. Respect an explicit request to keep an object intact. Use documented service order if teaching real disassembly. Never depict an illustrative separation as normal powered operation or maintenance advice.

For a closed load channel or recess, try a translucent frosted local section. Preserve wall thickness, rim light and the load-bearing contour. Follow the same part through its full bend or slide. Reduce scattering or open a smaller cutaway if the contact disappears. Transparency changes visibility only. Keep collisions, supports and part identity intact through the [return](mechanical-cinematography.md#optional-loop).

Avoid using camera near-clip (`clip_start`) to open an overhead or top-down cutaway into an enclosed housing: clipping hides geometry only from primary camera rays while the sliced roof or walls still block light and expose uncapped, light-starved cavities. Use a true sectioned cut with capped wall thickness, or shot-specific object/ray visibility so light enters the opened interior without mandating any particular lighting setup. After changing camera angle or elevation, inspect the rendered frame to confirm the exposed interior and its illumination remain readable; a non-black whole-frame average never rules out a localized pitch-black cavity, while intentional shadows and dark material tones should be preserved rather than flattened.

Apply the sequence below to movements actually shown, required by the mechanism or explicitly commissioned. An intact operating view needs no extra teardown or return demonstration. Verify any hidden path that determines whether the shown action can occur.

## Separate display from operation

1. Group by actual assemblies and fastening boundaries. Preserve local pivots and the seated transform for each group. Model surfaces exposed by the move, including bores, stems, shoulders, threads when visible, inner walls, seals and seats. No sliced fasteners or newly appearing components.
2. Plan dependencies and travel in local axes. Unload or release retainers first, rotate threaded parts with their axial travel, lift clear of shoulders before moving sideways and stagger adjacent layers. A clearly identified illustrative pause can hold the assembly at a meaningful dwell while the camera continues.
3. Disable transmission across a disconnected interface. Preserve the engagement phase for a staged hold. If freewheeling, spring return or another drive is relevant, model it separately with evidence. Do not imply power transfer across air. Keep any necessary real support in place or use a section instead.
4. Seat the active components, align teeth and pivots, then resume the working motion. Leave nonessential occluders aside long enough to observe one event. If a cover carries a bearing, reveal it by sectioning or ghosting while keeping that support. Show the demonstrated result before closing in dependency order. Compare the seated transforms and working cycle against the original.

## Clearance and contact

Use evaluated world geometry for the risky intervals. Record the moving pairs, intended contact surfaces and windows, camera corridor and the nearest approach with frame, units and affected objects. Check every output frame of a tight crossing and the virtual endpoint of a loop. Add subframes near a narrow gap or fast motion. Sampled results cannot rule out between-sample collisions. For ordinary unobstructed views use [proportionate review](quality-acceptance.md#risk-based-rechecks-and-evidence-reuse).

Run [mechanical_checks.py](../scripts/mechanical_checks.py) from the local Blender adapter for a targeted geometry screen. Use actual object names, the selected camera and the scene's unit scale. For example, inspect two named meshes and a nearby post over a selected range.

```python
from mechanical_checks import sweep
report = sweep(
    ["Cover", "Post", "Bolt"],
    [("Cover", "Post"), ("Bolt", "Cover")],
    start=42,
    end=76,
    substeps=2,
    expected_contacts=[{
        "pair": ("Bolt", "Cover"),
        "part": "bolt_shoulder",
        "start": 42,
        "end": 44,
        "bounds": {"space": "Bolt", "min": [-0.005, -0.005, -0.002], "max": [0.005, 0.005, 0.002]},
    }],
)
```

Inspect each reported overlap against its intended contact and timing. Preserve the raw hit and [grade its impact](quality-acceptance.md#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks). An incidental hidden static overlap need not trigger a rebuild. An impossible working path blocks even if invisible. Carry a concrete perceptual uncertainty to an eligible sample. `sweep` preserves every raw hit in `surface_overlaps` alongside aggregated `collision_intervals`, `approx_world_point` coordinates and `unexpected_surface_overlaps`. Each `expected_contacts` rule requires a verifiable locator (`bounds` in `"world"` or a pair mesh's local space, and/or evaluated `face_indices`) and is evaluated per overlapping face pair so same-frame penetrations at another location stay flagged as unexpected. The tool samples evaluated mesh surfaces and lens-center proximity, not solid containment, near-plane coverage, optical visibility or physical loads. Check near-plane corners, opaque walls, reflections and occlusion separately. Inspect consecutive rendered frames through the narrowest passage at final framing. Rerun after path, timing or geometry changes and check the actual export. Preserve unresolved risks rather than issuing a blanket clearance claim.
