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

- **What to pass authors:** User request & corrections, active route, stage, shot/task IDs, global Skill path, exact file ownership, overall episode question/payoff + selected hook + incoming/outgoing beat connections, current script/inputs with versions, and whether execution is authorized now. For a [visual puzzle](viewer-retention-design.md#follow-one-subject-through-the-proof), carry the same tracked subject, reference and change from research into the shot and audio assignments. Keep independent reviewers on the two-phase cold-view packet below.
- **Single-writer discipline:** Never let two agents concurrently edit the same shared scene, timeline, episode JSON, or colliding render prefix; disjoint files may run in parallel. Audio editor owns ONE canonical narration master across cuts (no per-shot audio slicing/normalization).
- **Proportionate checks & bandwidth:** Enforce [risk-based rechecks](quality-acceptance.md#risk-based-rechecks-and-evidence-reuse) (no invented tolerances or per-shot frame quotas) and [local links & bandwidth conservation](../SKILL.md#local-review-links-and-bandwidth-conservation) on every role.
- **No role expands authorization:** Maintenance commissions never resume live media jobs or publish; role definitions inherit host tools/permissions without granting new installation, upload, or publication authority.

## Evidence ownership

Use [review operations](review-operations.md). Research owns mechanism and source scope. Art and animation provide design, evaluation and motion evidence. Audio owns script continuity, captions and gain comparisons. The producer owns local trial eligibility, capture provenance and current delivery links. Independent reviewers report what they actually saw or heard, including missing evidence and missing samples separately. The parent shows cleared material to the creator during review without exposing one cold reviewer to the other. Keep P3 preferences optional. Escalate the same unresolved cause after two rounds and wait for a changed method and new evidence before retrying.

## Scheduling and handoff

1. Assign work against the [production sequence](../SKILL.md#production-sequence) and the active route for each segment. Do not start a dependent render before its reviews.
2. Give each heavy job an owner and a distinct output path. Coordinate resource use through `video_producer_windows` when available. Reuse verified outputs and never restart workers or rebuild unaffected assets for non-P0 micro-defects or `P2` polish.
3. Follow the **[Director Review System (导演看片制)](quality-acceptance.md#director-review-system-macro-three-questions-and-two-complete-gates)** and [impact-based review triage](quality-acceptance.md#impact-based-review-triage-minor-defect-batching-and-scoped-rechecks):
   - Compress standard review to **two complete gates**: **Gate 1** (pre-final-render continuous 1× watch/listen on the full low-cost voiced moving animatic — clearing opening, pacing, mechanism and aesthetics once) and **Gate 2** (final master acceptance on final render + final mix + captions + phone-size covers at 1× continuous watch/listen). Abolish slicing the film into 2–4 s isolated silent short windows for three-tier "science + expression + director" ping-pong review, and ban routine forensic-audit theater (no full-directory 64-char SHA-256 recomputation, HTML link inventories, blind-isolation timestamp locks, `canonical_yuv420p_md5`, or dual-lane blind reviews for localized minor edits).
   - Stop affected dependencies only on the 4 narrowed P0 hard failures or missing prerequisites. Fold non-P0 micro-defects (0.3 s 1–2 px seam gaps, off-focus edge nicks, slightly fast local curves, temporary preview caption offsets, non-critical internal simplifications) into `batch_fix` for the next complete gate without standalone local recheck windows. Halt blind retries when a defect repeats without a causal method change.

## Independent review

Start with the [three questions](quality-acceptance.md#director-review-system-macro-three-questions-and-two-complete-gates) at 1×. **质感关** compares finish, space and local illumination with the approved design, allowing intentional shadows. **真动关** follows the subject and the phenomenon. For mechanisms check drive, contact and result. Text, arrows and camera moves cannot supply missing action. Allow a deliberate result hold. **看懂关** tests recognition of the object and puzzle by 2 s, interest by 3 s and recall of the cause, conditions and result after the explanation. Verify the science. Report actual harm immediately and stop only affected work. Avoid magnifying-glass hunts. Stills and scripts support only visible or readable claims. Evaluate the first 3 seconds, the Aha contrast, camera impact and material craft.

Use both phases within the same complete-gate review. Do not repeat a full cold view or force dual-lane isolated blind review for localized minor edits or a Skill update.
1. **Phase 1 (Cold view):** Supply ONLY audience, responsibility, playable media/version, allowed viewing scope, capability limits, and any safety warning. Withhold intended answers, unseen question wording, author rationale, and predicted dropout points until the reviewer records its 1× whole-film Macro Three-Question verdict and time-coded findings (label as `informed` if already exposed).
2. **Phase 2 (Diagnosis):** Supply the brief, fact cards, intended payoff, and references to diagnose concrete P0 gaps or aesthetic upside.

Require actual synchronized continuous 1× viewing and listening for the first review and after major changes. At G2 use the entire moving rough cut with working or final narration. At G5 use the designated master with final mix and captions, plus phone-size covers. Assign two fresh, mutually isolated, read-only non-authors to explanation and expression at final acceptance. Each records first impressions before seeing intent or the other report. Combine once at the same gate. No producer self-signing or identity reuse. Offline, segmented, separated, sampled, waveform-only or unheard checks are diagnostic. Mark any gap 未审. For local edits apply the same current gate to the preserved full source and candidate. Reuse only verified unchanged evidence mapped to the candidate. Independently recheck affected responsibilities, intervals, dependencies and joins at 1×. Identify old and new versions, actual observations and inherited ranges. Require complete evidence for both final responsibilities. Recheck the entire work for timing changes, global remix, major revisions or uncertain continuity. P0 covers only severe visible degradation, a false scientific cause, an unreadable core action or severe AV failure (including masking essential speech beyond comprehension), and rights, privacy, spend, transfer or release violations. Keep missing evidence and unmet hard requirements separate. P1 awaits a specific sample, P2 can stay or be batched, preferences are optional. Cadence and Foley deviations alone never determine P0.

## Installation and invocation

Follow the [installation commands](../README.md#install-and-update). A file check verifies definitions only. Verify host discovery separately. When authorized, an available worker may follow the assigned role's instructions. Report any unavailable independent review and keep that gate open.

## Accept handoffs by meaning, not only by file presence

Verify the actual dependency handed off (supported claim conditions, visible relation, audio timing/qualifiers, verified media stream) rather than file existence alone. When a shared claim, timing, or interface changes, notify downstream consumers before they build on stale inputs. Separate observed defects from suggested fixes (e.g., never accelerate speech just to shorten a pause), and let the parent resolve cross-role conflicts without any role silently rewriting another role's in-use files.
