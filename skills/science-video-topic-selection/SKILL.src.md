---
name: science-video-topic-selection
description: Research, compare, and select science-video topics, titles, cover concepts, and 0-5 s hook candidates for a general adult audience before scripting. Use for topic pitches, shortlists, originality/overlap checks, angle framing, and Hook Lab planning. Do not use for writing full scripts, synthesizing voice, generating footage, or publishing.
---

# Science Video Topic Selection

**Reject a weak audience entry or a shallow explanation.** Apply section 0 to every assistant-proposed question before the user sees it, including progress messages, a single suggestion, outlines, tables, draft files, topic pools and alternative titles. Research privately. Offer at most one question unless several are requested. Show fewer or none when necessary. Neither a draft label nor a request for a list lowers the bar. Never fill a list with near misses. Every assistant pitch must clear the [independent audience and technical vetoes](references/editorial-screen.md#independent-vetoes-before-any-assistant-pitch).

**If the user has already commissioned a specific topic or question:** preserve its scope and original request. Apply the wording check to any title you write, along with science, feasibility, and angle checks. Hook Lab comes only after confirmation. Lane and novelty do not veto a commission.

## 0. Choose the question before looking at assets

**One run, one leaf.** Before collecting candidates, use the [category loader](scripts/topic_category.py) from this Skill directory. For an open brief first apply the [current positioning and exclusions](config/topic-positioning.json). The four collection names are navigation only. Name the system and outcome the audience should be able to predict; route by that outcome, not keywords, a dramatic machine, a scientific field or a production medium.

    python -X utf8 scripts/topic_category.py index
    python -X utf8 scripts/topic_category.py load <private-run-dir> <category_id>

- Skip the [index](config/category-routes.json) when the exact leaf is known. A broad request allows one eligible leaf within scope, not a survey. If two independent outcomes compete or no leaf fits, narrow the question or clarify before loading anything. An existing, specific creator commission uses `load ... --commissioned`; that flag cannot supply approval or reverse an exclusion on its own.
- Use an existing private directory outside the Skill, new for each run. Reuse it for retries and resumes. The loader binds `topic-category.json` and returns just that standard. Never browse sibling standards or borrow their rules, examples or candidates. Tags only refine searches. Retry a failed load in place. If the binding itself is incomplete, preserve it and restart cleanly in the same category. Never switch categories as a workaround. A creator-directed category change starts a clean run and context.
- Keep discovery, rivals, lists, retries and delegated work inside that leaf. No qualifying result means no pitch, not automatic fallback. Cross-domain facts may support this claim. Search the **whole series** for duplicates without category filters; preserve full receipts privately. Hits are evidence, not new candidates.

Read [question, science and visible proof](references/question-and-proof.md) for this run. For every assistant pick also apply the [editorial screen](references/editorial-screen.md) before proposing anything. Its two audience-reach paths are evidence choices, not categories. Use the selected standard to substantiate the existing `visible_test` and `new_judgment`; never use it to waive a common gate.

### Creator confirmation before production

**Stop at the researched proposal.** For assistant picks, run the section 0 pitch check first. Present the exact question, causal angle and one sentence on what viewers would see. Unless already confirmed, ask the creator in the originating conversation whether to make this episode from that angle. For research or shortlist requests only, just return the findings.

- **Wait for explicit approval.** Research, comparisons and proposal revisions may continue. Do not start or delegate the Hook Lab package, G1 packet, script, storyboard, asset generation, voice synthesis, preview render, pilot or batch, paid or free.
- **Check the scope.** A direct instruction to produce that exact question and angle already counts. A topic mention, a generic “做一期”, a draft, silence, an ambiguous reply or approval of a script, layout, model or publication does not. Neither `review.status=selected` nor a manifest is creator consent. Keep approved editorial picks on the editorial path, not `user_commissioned`.
- **Verify on handoff and resume.** Keep the approved question, angle and a reference to the actual creator message in private project notes. Never invent evidence. If approval cannot be verified or the central question or causal angle changes, stop and confirm again. Reuse verified approval for unchanged work or title polish. Later production and release checks still apply.

Only after confirmation, load [Hook Lab and production handoff](references/confirmed-handoff.md) when requested. Do not load production or publishing manuals for discovery.
