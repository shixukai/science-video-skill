---
name: science-video-production
description: Plan, produce, review or repair a science film, narration, covers or 3D assets. Use for visual explanations of everyday objects, engineering and nature. Route topic lists to science-video-topic-selection and release of finished films to science-video-publishing.
---

# Science video production

Start with what the viewer can observe. Identify the question, the plausible wrong prediction and the change a shot can reveal. Keep the subject recognizable from the opening through the answer.

## Scope and authority

- Apply host and safety requirements first, then the creator's current instructions and still-valid decisions. Use this series' defaults for open choices. A maintenance request never starts or resumes production.
- For topic lists or an open brief use [topic selection](skills/science-video-topic-selection/SKILL.src.md). Check duplicates before offering a new question. A named commission, prior confirmation or explicit delegation of the choice is sufficient. If the creator reserved the choice or the subject remains undecided, present the researched proposal and obtain that decision before G1. Do not ask again for an unchanged decision.
- For repairs, [preserve the commissioned question](references/topic-contract.md) and recheck affected dependencies. For a partial commission deliver only that part. For an existing finished file use [publishing](skills/science-video-publishing/SKILL.src.md) only to the requested extent.
- Use the [global installation](references/global-skill-installation.md). Keep private material, project records and media outside it. Use only index metadata to check duplicates. [Prior episodes](references/production-checkpoints.md#prior-episode-permissions) need specific permission for production reuse.
- Check [sources and rights](references/science-and-rights.md). Keep observations, simulations, inferences and limits distinct. Obtain applicable authorization before new costs, private transfers, replacement, publication or archival. Resolve recoverable failures within scope. If a dependency is blocked, continue independent work and state what remains.

## Route isolation (load only the active route)

Honor the commissioned route. Otherwise select by the phenomenon the viewer must see. Never load an unrelated toolchain to work around a failed check. For a mixed commission record the route and evidence for each segment.

| What the film needs | Route and references |
| --- | --- |
| Rigid parts, contact, force transmission or an exact mechanical comparison | `controlled_3d`. Use [Blender and mechanical production](references/engineering-blender.md#mechanical-production), [scene design](references/animation-scene-design.md), [execution](references/blender-execution.md), [Colab routing](references/tool-routing.md#colab-cli-and-remote-gpu-integration) and the [visual gate](references/visual-gate.md). For in-scene text follow [spatial typography](references/spatial-typography.md). |
| Weather, fluids, living behavior or everyday realism. For unseen fields, combine the host with an optically credible or 2D explanation | `google_flow`. Use [Flow or the Gemini API CLI](references/google-flow-production.md), [realistic direction](references/realistic-direction.md) and [precision annotations](references/annotation-style.md) as needed. Keep Blender, local-model and local assembly guides out of this route. |
| Commissioned local realistic production | `local_realistic`. Use [tool routing](references/tool-routing.md), [local generation](references/ai-generated-video.md), [realism checks](references/realistic-production.md) and [direction](references/realistic-direction.md). |

For mechanical `controlled_3d` shots read only the applicable guides. Validate the [working mechanism](references/mechanical-kinematics.md) before choreographing a [section or exploded view](references/exploded-view.md). Use [mechanical cinematography](references/mechanical-cinematography.md) for spatial journeys and optional loops, [precision product photography](references/precision-product-rendering.md) for fine finishes or a dark, supported studio treatment.

## Optional early visual experiment

For an authorized local controlled 3D question before full G1, follow [private G1-A](references/review-operations.md#private-g1-a-experiment). Use only its separate permit and display checks. Verify unrevoked rights, one shot, native capture logs and the decoded frame count. Freeze the commissioned host identity in every controlled 3D G1. It cannot supply production evidence or grant authority. The requirements below apply to all formal work.

## Production sequence

Use the [stage requirements](references/production-checkpoints.md#actual-g1g7-progression-records) and [production policy](config/production-policy.json). A command's success establishes only the checks it performed.

1. **G1, plan and verify.** Check the configured local Mandarin clone before timing a narrated film. Follow [voice and reuse rules](references/voice-reference.md). Never switch voices silently. Develop the [brief](assets/brief-template.md), [opening and payoff](references/viral-appeal-and-packaging.md), [viewing sequence](references/viewer-retention-design.md) and [episode record](assets/episode-template.json). Design the causal action first. Keep the complete host recognizable before revealing a part. Use [layered 2.5D environments](references/visual-system.md#layered-environment) with distinct near and far setting layers for body shots unless the creator explicitly approves a scoped exception.
2. **Before synthesis or episode renders, including stills**, complete the Round-1 full sequential cold read and run `python -X utf8 scripts/story_gate.py verify <script>` on that exact text. Keep non-blocking `P2` polish in `suggestions` for one batched pass, and use verified scoped rechecks (`story_gate.py draft <new> --base <prior>`) for [localized wording edits](references/voice-reference.md#check-the-meaning-at-each-pause). On controlled 3D, freeze G1 and pass `check_episode.py --stage G1`, the strict blend audit and visual plan. Render the intact opening alone on Colab. Complete its independent [photo comparison](references/visual-gate.md#first-frame-host-check) before requesting any more stills. Local diagnostics cannot certify Colab evidence.
3. **Preview before expansion.** Independently inspect 3–4 full-resolution story frames (default `1920×1080`) and a separately composed [dark cover](references/visual-system.md#finished-cover-standards-for-engineering-and-manufacturing-topics). Present the actual set for creator sign-off before sequence rendering or full cloud assembly. For controlled 3D use `visual_gate.py present` and verify approval against the same set. Reuse valid approvals within their scope. No blind batches.
4. **G2–G4, cut and expand.** Align one reviewed narration master and captions. Check the [shotbook](references/shotbook.md) and captioned beat board. Test the opening 0–5 s at HD and obtain the cold two-second review. Watch and hear the voiced rough cut, then verify a representative high-risk sample and joins before the full export. Keep [render evidence](references/render-evidence.md) bound to actual files.
   - **Before any formal creator handoff of controlled 3D motion**, including a chat link, attachment or request to judge pacing, run `render_gate.py present <episode.json> --phase roughcut` (or `sample` / `full`) and inspect the [exact candidate against the approved design](references/quality-acceptance.md#moving-animatics-and-user-review). Share only the verified file and SHA-256. Every `controlled_3d` subject must come from [verified Blender motion](references/production-checkpoints.md#native-pictures-for-creator-review). Never substitute 2D drawings. Keep `internal_diagnostic` media private and out of G2. Missing frames or an inaccessible player stay with production.
5. **G5, accept and deliver.** Across all stages, follow [impact-based review triage, minor batching, and scoped rechecks](references/quality-acceptance.md#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks): halt affected dependencies immediately on `P0`/`P1` blockers, batch deduplicated `P2` fixes once per role after isolated reviews finish, and recheck only changed, adjacent, and dependent scopes on localized repairs. Apply full [quality acceptance](references/quality-acceptance.md) to the designated final G5 export at normal speed, including isolated independent explanation and expression reviews. Identify unviewed or unheard ranges and devices. Deliver to the requested scope using [delivery and manifests](references/delivery-and-manifests.md). G6 and G7 belong only to authorized release work.

## Local review links and bandwidth conservation

During review, show the creator the exact permitted original or playable excerpt with key frames, or the corresponding listening sample for sound. State revision, frame or time range, evidence, finding and unreviewed work. Use the originating conversation and verified private presentation links. Tool output, a file path or a worker receipt alone cannot establish display. If sharing is restricted, state the gap and show only permitted material. Preserve independent cold viewing and all presentation gates.

Use [change evidence and review records](references/review-operations.md#change-evidence) to separate pending evidence from pending samples, batch P2 findings, retain P3 advice and stop retries without new evidence. Check [gain-only reuse](references/review-operations.md#gain-only-comparison), [host scope](references/review-operations.md#original-engineering-references) and [section measurements](references/review-operations.md#isolated-surface-study) where applicable. Share reviewable files with concise findings and disclose outstanding checks. Transfer only the minimum authorized material, checking for existing usable evidence first.

## Read responsibility bodies on demand

Use the [reference index](indexes/standard-coverage.json) to locate specialist guidance, including [art direction](references/art-direction.md). For assignments permitted by the host use the [role and independent review protocol](references/subagent-orchestration.md). Keep the parent responsible for the overall answer, shared records and delivery. Use each script's `--help` for current arguments.
