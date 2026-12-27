# Video subagents

Use specialized roles only within the host's delegation rules and the commissioned scope. Keep small edits with the parent. The parent owns the [whole-film direction](viewer-retention-design.md#direct-the-whole-film-before-polishing-its-parts), shared `episode.json`, route choices and delivery.

> **Route isolation:** Every role reads global `SKILL.md` and strictly obeys [SKILL.md's Route Isolation gate](../SKILL.md#route-isolation-load-only-the-active-route). On `google_flow`, load ONLY `google-flow-production.md` and shared craft/review guides — never `tool-routing.md`, `ai-generated-video.md`, or 3D engine guides.

## Roles and ownership

| Role | Delegate when needed | Owned output |
| --- | --- | --- |
| [`video_researcher`](../agents/video_researcher.toml) | Mechanisms, primary sources, analogies, titles/covers, Hook Lab, or platform-data analysis | Source-backed mechanism notes, title/cover proposals, 3+ hook candidates, script fixes |
| [`video_visual_artist`](../agents/video_visual_artist.toml) | Hook frame-0 look, covers (`compose_cover.py`), shot cards/prompts, geometry/materials/lighting | Assigned asset/cover/lookdev files, interfaces, preview requests |
| [`video_animator`](../agents/video_animator.toml) | Frame-0 hook motion, causal process animation, camera choreography, or character rigs | Assigned motion/rig modules, event/time mappings, preview requests |
| [`video_audio_editor`](../agents/video_audio_editor.toml) | Warm conversational script edit, hard-start hook, configured Mandarin clone with `#5` polish / Edge English master, sound design, captions | Assigned narration/audio/edit/caption files, `continuity_diagnostics`, mix/encode requests |
| [`video_producer_windows`](../agents/video_producer_windows.toml) | Local/cloud execution queue, hook-first rendering/audits, storage moves, authorized release prep | Verified exports, `opening_hook.py` / `google_flow_audit.py` / `check_episode.py` receipts, verified local links |
| [`video_reviewer`](../agents/video_reviewer.toml) | Independent explanation, expression, cold 2 s hook test, or scroll-viewer appeal review | Scoped time-coded report bound to exact media/SHA-256 and stated perception capability |

For [Google Flow](google-flow-production.md), the parent coordinates the selected backend, job ledger and approved transfers. Assign each web queue to one operator.

## Shared assignment contract

- **What to pass authors:** User request & corrections, active route, stage, shot/task IDs, global Skill path, exact file ownership, overall episode question/payoff + selected hook + incoming/outgoing beat connections, current script/inputs with versions, and whether execution is authorized now. (Keep independent reviewers on the two-phase cold-view packet below.)
- **Single-writer discipline:** Never let two agents concurrently edit the same shared scene, timeline, episode JSON, or colliding render prefix; disjoint files may run in parallel. Audio editor owns ONE canonical narration master across cuts (no per-shot audio slicing/normalization).
- **Proportionate checks & bandwidth:** Enforce [risk-based rechecks](quality-acceptance.md#risk-based-rechecks-and-evidence-reuse) (no invented tolerances or per-shot frame quotas) and [local links & bandwidth conservation](../SKILL.md#local-review-links-and-bandwidth-conservation) on every role.
- **No role expands authorization:** Maintenance commissions never resume live media jobs or publish; role definitions inherit host tools/permissions without granting new installation, upload, or publication authority.

## Evidence ownership

Use [review operations](review-operations.md). Research owns mechanism and source scope. Art and animation provide design, evaluation and motion evidence. Audio owns script continuity, captions and gain comparisons. The producer owns local trial eligibility, capture provenance and current delivery links. Independent reviewers report what they actually saw or heard, including missing evidence and missing samples separately. The parent shows cleared material to the creator during review without exposing one cold reviewer to the other. Keep P3 preferences optional. Escalate the same unresolved cause after two rounds and wait for a changed method and new evidence before retrying.

## Scheduling and handoff

1. Assign work against the [production sequence](../SKILL.md#production-sequence) and the active route for each segment. Do not start a dependent render before its reviews.
2. Give each heavy job an owner and a distinct output path. Coordinate resource use through `video_producer_windows` when available. Reuse verified outputs and never restart workers or rebuild unaffected assets for minor `P2` polish.
3. Follow [impact-based review triage, minor batching, and scoped rechecks](quality-acceptance.md#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks). On any `P0`/`P1` blocker, pause affected downstream jobs immediately while letting valid independent ranges finish; keep G5 explanation and expression Round-1 passes strictly isolated before deduplicating `P2` `batch_fix` notes into one summary table (one batched repair pass per owner, `suggest_only` kept advisory). Dispatch localized rechecks only on changed ranges, adjacent joins, and affected dependents, and halt blind retries when a defect repeats without a causal method change.

## Independent review

Run independent reviews in **two phases**:
1. **Phase 1 (Cold view):** Supply ONLY audience, responsibility, media/version, allowed viewing scope, capability limits, and any safety warning. Withhold intended answers, unseen question wording, author rationale, and predicted dropout points until the reviewer records its first-view account and time-coded findings (label as `informed` if already exposed).
2. **Phase 2 (Diagnosis):** Supply the brief, fact cards, intended payoff, and references to diagnose concrete gaps.

Reviewers must honestly state image, continuous-video, and audio perception capabilities (leaving unperceived items unreviewed), record real reviewer/task identity — never sharing first-view observations across separate G5 explanation and expression passes — and never edit scripts or media themselves. Log `P2` local polish without interrupting playback, report `P0`/`P1` blockers immediately with `location`, `evidence`, and `impact` (marking invalid downstream dependents `unreviewed` with an explicit resumption breakpoint), and never represent a scoped revision recheck as full final-export G5 acceptance.

## Installation and invocation

Follow the [installation commands](../README.md#install-and-update). A file check verifies definitions only. Verify host discovery separately. When authorized, an available worker may follow the assigned role's instructions. Report any unavailable independent review and keep that gate open.

## Accept handoffs by meaning, not only by file presence

Verify the actual dependency handed off (supported claim conditions, visible relation, audio timing/qualifiers, verified media stream) rather than file existence alone. When a shared claim, timing, or interface changes, notify downstream consumers before they build on stale inputs. Separate observed defects from suggested fixes (e.g., never accelerate speech just to shorten a pause), and let the parent resolve cross-role conflicts without any role silently rewriting another role's in-use files.
