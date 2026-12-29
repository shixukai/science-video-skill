# Episode Art & Image-Quality Record

> Compact private review sheet. Copy into the episode directory and fill **only sections relevant to this route and stage**. Save new snapshots per stage (e.g., `art-G3-v1.md`, `art-G5-v1.md`). Bind every referenced file individually in `qa.gates.<stage>.evidence`.

## 1. Scope, Media & Reviewer
- **Episode / stage / date / record version**:
- **Reviewed media & SHA-256** (and covered shot/time range):
- **Active baseline / reference** (path/hash, approved scope, actually opened `yes/no`):
- **Reviewer, viewing scale/device & method**: continuous normal-speed AV | full-res `1920×1080` stills | phone thumbnail (`270/360 px`); state perceptual limits honestly.

## Independent background check

- [ ] [Layered 2.5D environment](../references/visual-system.md#layered-environment): near/far setting IDs and roles, camera and occlusion test by shot, actual verification. Any exception: affected IDs and private user grant, limits and visible loss.
- [ ] Inspect the actual frame at full and phone size. Check perspective, scale, light, occlusion, contact and focus. Check movement/parallax in the cut. Record evidence, observation, pass or repair ______. Cover art, a location name or depth of field alone cannot answer the question.

## 2. Visual Checks (Fill Applicable Items Only)
| Area | Shot / Time | Observed state (form, light, space, motion, detail) | Defect / Gap | Action & Recheck |
| --- | --- | --- | --- | --- |
| Opening Frame 0 & Hook (full-res `1920×1080`) | | | | |
| Subject identity, structure & material finish | | | | |
| Continuous action, contacts & object results (`subject_motion` / `object_result_review`) | | | | |
| In-picture text / annotations (3D: [compact markers](../references/spatial-typography.md) or built-in instrument readings; non-3D: deletion test & readable hold) | | | | |
| Disturbing-imagery / body-horror check (clean anatomy, intact skin, zero carved flesh) | | | | |
| Master vs final encode detail retention (fine lines, gradients, flicker, compression) | | | | |
| Covers (`3:4` / `4:3` / `1:1`) & phone thumbnails (realistic setting, `compose_cover.py` grid) | | | | |

## Annotations and dynamic binding
- Fill only when in-picture labels/arrows/3D markers exist: shot/time, target/anchor, removal loss, stable-readable hold interval, editable source/font, tip/shaft/occlusion extremes.

## Animation scene-design card
- Fill only for substantial animation or empty-scene repair: shot/step, observation task, fixed reference vs changing state, shared driver/contact, **`camera_move`** (`push_to_reveal` | `follow_action` | `arc_parallax` | `rack_focus_shift` | `anchored_compare` + start→end framing & motivation), **`timing_arc`** (3D: anticipation → snap/action → damped settle → result hold + eased camera phrasing; Flow: `[0-2s]` onset → `[2-5s]` causal turn → `[5-8s]` settle + distinct start/end delta), visible outcome at phone size, and continuity anchor across cuts.

## 3. High-Risk Sample / Before-After Comparison (When Applicable)
| Shot / Interval | Risk tested | Before / Reference | Current export | Result (`pass/revise/pending`) |
| --- | --- | --- | --- | --- |
| | | | | |

## 4. Feedback & Defect Closure (`qa.feedback` / `qa.visual_frames.failures`)
- **Feedback ID / dimension / affected range**:
- **What changed vs what stayed unchanged**:
- **Repaired file & SHA-256 / actual recheck interval & result**:

## 5. Verifiable Evidence Files (Bind Each in `qa.gates.<stage>.evidence`)
| Relative file | SHA-256 | Shot / time | Review scope |
| --- | --- | --- | --- |
| | | | |

- **Remaining gaps / unreviewed scope**:
