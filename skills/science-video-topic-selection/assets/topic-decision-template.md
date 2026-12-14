# Topic Decision Card (Handoff → `science-video-production`)

## 1. Decision & Origin
- **Decision**: `select` | `revise` | `reject` | `user_commissioned`
- **Topic / Main Question** (hide the label and identify the main object or phenomenon in the question itself):
- **Everyday subject name (`title_subject`)** — keep this name in every title, even when a part performs the action.
- **Editorial Lane**: `everyday_objects_and_mechanisms` (first choice) | `heavy_and_precision_engineering` (familiar visible problem) | `observable_scale_or_physical_paradoxes` (direct everyday stake required) | `user_commissioned`
- **One-Sentence Answer & Viewer Takeaway** (what viewers can explain/judge afterward):
- **Required Scope (`R1..Rn`) vs Out-of-Scope / Misconceptions**:

## 1a. Private editorial screen for every open pitch or pilot

- Independent review (private). Record proposer ID, two distinct agent IDs, exact questions, original reply references and separate verdicts. Require both passes.
- Title alone. Record scene, curiosity and swipe reason before sharing context.
- Technical challenge. Copy the strongest sentence into first_explanation. Reject if it explains and predicts both outcomes. Record how the condition affects the principle or how the causes interact in technical.interaction.

Keep the evidence and rejected rivals internal. Bind the same `editorial_screen` object in the decision input and production selection card. Follow the field names in `science-video-production/assets/manifests/topic-decision.template.json`.

- **Observation** — a specific lived incident or real engineering situation, its traceable source and what the person plausibly expected
- **Public reach** — use just one route. For `editorial_screen.daily_reach`: `audience=general_public`, `frequency=daily|most_days`, `routine`, `basis`, independent `source` and `inspected_at`. Check the repeated effect, not product recognition or niche users' habits.
- **Engineering alternative** — replace `daily_reach` with `engineering_reach` containing `audience=general_public`, `familiar_situation`, `tracked_subject`, `visible_difference` in the muted opening, `decisive_frame` that proves the interaction, independent `source` and `inspected_at` supporting general familiarity.
- **Natural contrast** — `depth_review.everyday_change`: which change in everyday life or real operation makes the first prediction fail, without relying on a staged puzzle?
- **Depth** — Which plausible prediction fails, what can viewers see and what can they judge next time? Reject when the simple answer already predicts and explains both outcomes.
- **Evidence** — Bind depth_review.question to the title. Keep disqualifiers null until reviewed, [] on pass. Each dependency needs mechanism, loss_if_removed, source and inspected_at. For one principle remove the second dependency and fill contrast (baseline, changed, source, inspected_at). For coupled causes leave contrast null and document distinct losses. Require topic-outline before sharing.
- **New payoff** — a one-variable test and what someone can now judge differently
- **Comparison** — Record date, queries, surfaces, limits and two independent works with inspected passages, answers, proof and gaps. Set same_knowledge, same_question, same_demonstration and same_payoff separately. A shared conclusion requires a different demonstration and a new_test that distinguishes rival predictions. Reject cosmetic variations and all three axes matching.
- **Skeptical review** — the best objection to watching and evidence that resolves it
- **Private comparison** — strongest rival, silent 0–2 s contrast, first 5–15 s payoff and selection reason before asset availability is considered

## 1b. Audience Pull Check (one honest sentence each)
- **Relevance radius** (recurring experience or recognizable engineering problem):
- **Viewer stake / why-ladder** (feature → consequence → everyday stake; aim the angle at the top rung):
- **Timing window** (real seasonal / calendar / verified current tie-in, or `none`):
- **Dominant emotional payoff**: `awe` | `surprise` | `satisfaction` | `relief_or_usefulness`
- **Aha frame** (the one image that makes the mechanism readable at a glance):
- **Retell line** (one sentence a viewer would pass on):
- **Share motive**: `in_the_know` | `helpful_tip` | `thats_us` | `wow_together` — **sharer line** (the exact message a viewer would send with the link):
- **Search words** (everyday terms people actually type):
- **Felt failure moment** (the moment viewers have personally hit, or the A/B contrast used instead):
- **Phone-scale contrast** (how the core difference is visible on a phone in 0–2 s; visual amplifier if the difference is tiny):
- **Series follow-up** (1–2 follow-up topics reusing the same assets, or `none`):

## 2. Originality & Closest Comparisons
- **Series Made-Topics Index Check (`已制作科普选题索引.md`)**: `unchecked` | `clear` | `possible_overlap` | `remake_commissioned` (exact `topic_index.py check-duplicate` result / distinction)
- **Queries / Surfaces Checked & Date**:
- **Closest Existing Work(s)** (link/ID, inspected passage/time, what it actually shows, what remains unexplained):
- **Strongest Rival Topic & Why Winner Won** (editorial selection only):
- **Unresolved Comparison / Access Gaps**:

## 3. Primary Science & Visual Proof
- **Primary Sources (`S1..Sn`)** (exact passage/condition/unit & limits):
- **Core Visible Proof (Picture Replaces Prose) & Physics-Morphology Route** (`controlled_3d` for Type-A rigid mechanics ONLY | `google_flow` + 2D/CG optical field layers for Type-B fluids/weather/everyday realism & Type-C acoustics/thermodynamics/EM | `local_realistic`): how each physical mechanism is proven visually without procedural Blender toy blocks, egg-head mannequins, or solid plastic wave/airflow noodles
- **Body Environment Plan (Default Layered 2.5D)**: planned near/far setting layers distinct from the subject across body shots (covers remain decoupled on the unified dark series baseline; any non-layered/studio exception requires explicit creator downgrade approval)
- **Narrative Frame (`narrative_frame`)**: `everyday_problem_solving` | `verified_historical_incident` | `what_if_counterfactual` | `direct_mechanism_discovery` (concrete scenario/problem arc + planned ~15–25 s breathing-point micro-climaxes)
- **Safety / Feasibility Flags** (keep human skin intact, avoid graphic gore or unproducible precision shots):

## 4. Package & 0–5 s Hook Lab
- **Title Candidates (3–5) & Selected Title** (each must name the featured subject and make sense on first hearing after shortening):
- **Cover Concept (Unified Dark Series Baseline)**: large sculpted subject + dark-toned realistic/industrial topic-matched setting (`upper-left luma <= 0.22`, `dark_terracotta` default or `dark_ocean_gold` cool-dark twin) + upper-left 1-line noun + 2-line question; depicted state: `question_state` | `contrast_state` (never the solved answer)
- **Vertical framing (Douyin-primary)**: `native_9x16` (how the subject re-frames tall) | `letterbox_ok` (reason):
- **host_relation**: `standalone` | `part_of_host` (`host_system` + `whole_to_part_bridge`):
- **Format shell (`hook.format`)**: `prediction_duel` | `controlled_ab_test` | `limit_challenge` | `scale_zoom` | `object_life_journey` | `what_if_boundary` | `everyday_fix_quest` | `common_claim_check` | `inside_reveal` — familiar shell (what viewers already expect) / unpredictable variable (what they cannot guess):
- **Trust cue (`hook.trust_cue`)** (real setting, readable instrument, or genuine hardware in the first 2 s; zero fabricated authority):
- **Hook Candidates (3+ across 2+ patterns — e.g. counter-intuitive, `everyday_pain_point`, `overlooked_detail`, visible consequence — & why losers lost; zero opening definitions/formulas)**:
  1.
  2.
  3.
- **Selected Hook (0–5 s)**:
  - Frame 0 (already moving):
  - First sound:
  - First spoken line + payload clause (warm conversational tone, no clickbait percentages or combative strawmen):
  - Muted / phone-feed read:
  - Concrete non-spoiling viewing promise (~8 s):
  - `hook_lab.first_visible_change` — planned time and first observable result, then what remains unresolved. Try 8–12 s for mechanical stories.
- **Post-Publish Engagement Seed (for pinned comment / copy, NOT video tail)**: 1 natural extension question or same-collection next-episode teaser
