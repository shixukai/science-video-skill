# Platform Data Retrospective & Next-Production Feedback

Load this file ONLY when the user commissions platform analytics review or supplies backend exports. Keep all real account metrics, work IDs, screenshots, and user comments in private project ledgers — never inside public Skills.

## 1. Export first, then reconcile coverage

- Start from authorized work-level exports before reading individual detail pages. Inspect workbook sheets, headers, row counts, and the last actually populated date (never sum truncated hourly series as lifetime views or mix account-day and work-lifetime figures).
- Preserve exact native field names, denominators, statistical windows, update timestamps, and `field_states` (`observed`, `missing`, `not_updated`, `unknown`). Never interpret an unconfirmed `0` or early retention drop as algorithmic throttling ([Douyin algorithm disclosure](https://trust.douyin.com/algorithm/)).
- Keep the exact observed time grid: never interpolate missing retention seconds, equate final-sample retention to completion rate, or divide raw homepage visit events into unique-person conversion rates.

### Compare like periods before calling a winner

- Record account, exact post and edition, duration, local publication and snapshot times, traffic mix and field availability privately. Use one work-list snapshot for the cohort. Record exclusions and sample size. Keep live detail updates separate if the totals change. Mark new releases provisional.
- Prefer equal elapsed windows, such as the first 24 hours, when actually available. With hourly cumulative exports take the value at the last comparable closed bucket. Never sum cumulative rows. Report actual elapsed times including any partial launch hour. Label incomplete windows, mixed traffic sources and differences in length. Do not compare a fresh cumulative count directly with a mature one as evidence of quality.
- Give counts beside likes, saves and shares per 1,000 plays (count × 1,000 / plays). Mark missing or zero denominators unavailable. Keep each platform rate distinct from calculated ratios. Use peer medians and at least one contrasting work when available, including a strong opener with weaker continuation or a useful film with modest completion.

## 2. Diagnose entry, promise, and payoff separately

First place the weakest signal on the five-stage viewer path, then use the table below to inspect the actual video. Treat each stage as a separate owner so one fix is never credited for another stage's gain:

| Stage | What it asks | Typical native signals (use exact platform field names) | Production owner |
| --- | --- | --- | --- |
| **Stop** | Did the feed viewer stop at all? | 2 s bounce / `2s跳出率`, play-through of the opening interval, cover/title click-through on search and profile surfaces | `hook.format` shell recognition, Frame 0 motion, trust cue, cover |
| **Stay** | Did the opened question hold past the promise? | `5s完播率`, the retention curve from ~3 s to the first body payoff | first line, ~8 s viewing promise, opening-to-body handoff |
| **Feel** | Did the body keep the viewer inside the story? | mid-film retention slope, rewatch spikes, comment sentiment | picturable narration, "Therefore / But" beats, breathing points, false summit |
| **Finish** | Did every setup pay off before the viewer left? | completion rate, late-curve drop location versus `answer_time_s` | setup–payoff ledger, late answer, `<= 3.5 s` clean ending |
| **Send** | Was it worth forwarding or saving? | shares, saves/favorites, comments mentioning friends, per-view ratios | share motive and sharer line, aha frame, retell, pinned comment |

| Observed signal | Inspect next on the actual published video | Do NOT infer |
| --- | --- | --- |
| High search traffic share | Compare actual search queries to title, cover, first line, and answer; keep separate from feed cohorts | Aggregate retention equals search retention; stuff unrelated trending keywords |
| Steep drop in opening interval | Inspect frame-0 recognition/motion, audio onset, first visible event, and rerun `opening_hook.py` on the published file | Low rate proves a specific defect without watching |
| Strong first 2 s, sharp drop right after | Inspect opening → ~8 s viewing promise → first body payoff handoff | Louder frame-0 fixes a broken bridge |
| Good early hold, weak average/late retention | Inspect `first_verified_payoff_s` (actual published video, never auto-chapters), dead stretches, and cuts | Hook alone fixes body; speeding up narration helps understanding |
| Big relative platform gain | Display absolute value, baseline definition, and window beside the percentage | Relative gain means absolute benchmark achieved |
| Weak click-through on search / profile / collection surfaces while retention is normal | Check the cover at thumbnail size (object + question readable?) and whether the title's search words match the actual queries | A retention fix will raise clicks; stuffing trending words helps |
| Good completion but few likes, saves, shares, or comments | Check whether an aha frame exists and holds at phone scale, whether the insight passes a one-sentence retell, and whether the pinned comment offers a save tip or extension question | The topic was boring; adding a CTA to the video tail will help |
| Replay or rewatch spike at one timestamp | Identify the shot there (usually the aha frame or a satisfying process) and reuse that visual type in the next brief | A replay spike means confusion without watching the shot |

### Locate the first separation in the curves

Align the actual published vertical cuts and their own retention data at shared observed seconds. Prefer 2, 5, 15 and 30 s where present, then inspect the decisive event, main answer and any extension. Show the two values and their gap in percentage points. Compare the fall from 5 to 15 s within each film. Keep curve values distinct from `2s跳出率`, `5s完播率` and `完播率`. Do not extend a shorter work past its last sample or pool different platform peer curves.

If 2 s is similar but 15 s differs, play both openings through the first proof. Record what can be recognized, what changes, which earlier guess fails, the first verified causal step (`first_verified_payoff_s` with `payoff_evidence`) and what still motivates watching. Check for repeated questions, a lost subject, a hidden contact or a parts inventory. Inspect answer-to-end separately. Strong saves may suggest transferable value. Neither a save nor a time-aligned drop reveals a viewer’s motive.

## 2b. Compare creative patterns across episodes

Tag every release with its creative choices (recorded in the release handoff): `hook.pattern`, `hook.format.id`, `narrative_frame`, dominant emotional payoff, `share_motive`, trust-cue type, timing tie-in, and title search words. Across several episodes, compare matched windows on the same metric for episodes that differ mainly in one tag, so the account learns which hook types and emotions work for its audience. Treat fewer than three comparable episodes per tag as a hypothesis, not a finding, and never credit a pattern for a gain that topic, timing, or traffic source explains better.

## 3. Reconcile platform advice & comments against media evidence

- Treat platform AI suggestions and creation-assistant labels as untrusted external hypotheses: log the exact displayed label alongside supporting metrics, conflicting metrics, and missing definitions before adopting or deferring.
- Deduplicate comments cleanly (`scripts/platform_evidence.py`): keep displayed comment totals, unique comment IDs, root threads, replies, and distinct non-author commenters separate.
- Track factual/wording corrections separately across publication text, burned-in captions, and audible narration on the exact published version — an edited description never verifies the video's audio or burned-in subtitles.

## 4. Output a compact `next_production_brief`

End every retrospective with ONE concrete next-episode handoff (feeding back into `science-video-topic-selection` and `science-video-production`), changing **one main creative variable per round**:
- **Observed pattern & competing explanations:**
- **Weakest viewer-path stage (`stop` | `stay` | `feel` | `finish` | `send`) & evidence:**
- **Single creative change for next episode:**
- **Owner (`topic` | `script/hook` | `visual/pacing` | `audio/captions`) & continuous review segment:**
- **Original-name metric & matched comparison window to evaluate later:**
- **What remains unmeasured / private limits:**

For an opening-to-body issue, a useful single-variable trial is to move the first visible partial cause into 8–12 s while keeping the opening, subject treatment, length, voice and packaging as comparable as practical. At matched 24-hour snapshots compare 15 s retention and 5–15 s loss. Check 2 s bounce and saves per 1,000 plays for tradeoffs. Record uncertainty if the observations are unavailable. Never turn this trial into a universal timing rule or treat a new commission as permission to monitor accounts automatically.
