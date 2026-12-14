---
name: science-video-topic-selection
description: Research, compare, and select science-video topics, titles, cover concepts, and 0-5 s hook candidates for a general adult audience before scripting. Use for topic pitches, shortlists, originality/overlap checks, angle framing, and Hook Lab planning. Do not use for writing full scripts, synthesizing voice, generating footage, or publishing.
---

# Science Video Topic Selection

**Reject a weak audience entry or a shallow explanation.** Apply section 0 to every assistant-proposed question before the user sees it, including progress messages, a single suggestion, outlines, tables, draft files, topic pools and alternative titles. Research privately. Offer at most one question unless several are requested. Show fewer or none when necessary. Neither a draft label nor a request for a list lowers the bar. Never fill a list with near misses.

**If the user has already commissioned a specific topic or question:** preserve its scope and original request. Apply the wording check to any title you write, along with science, feasibility, and angle checks. Hook Lab comes only after confirmation. Lane and novelty do not veto a commission.

## 0. Choose the question before looking at assets

**One run, one creator-selected leaf.** Before discovering topics, use the [category loader](scripts/topic_category.py) from this Skill directory. Use the platform's native question/choice tool in the originating conversation (for example, `ask_question` or `request_user_input`, whichever is available). Display labels as selectable options, retain their IDs privately, and wait for each answer. Do not choose a category on the creator's behalf.

    python -X utf8 scripts/topic_category.py choices
    python -X utf8 scripts/topic_category.py choices <group_id>
    python -X utf8 scripts/topic_category.py choices <group_id> <second_id>
    python -X utf8 scripts/topic_category.py choices <group_id> <second_id> <leaf_id>
    python -X utf8 scripts/topic_category.py load <private-run-dir> <leaf_id>

- On a fresh selection, offer the four top-level groups in one native question. After the answer, show only that group's second-level choices in a new question. Ask a third native question with only the selected second-level branch’s categories. Stop at the confirmed leaf; search tags are not categories. Never combine levels or present other branches. If a host limits option count, page only the current siblings. If native questions are unavailable, say so and ask for one of the current labels in text; never silently substitute a default. Accept an unambiguous typed choice for the current question; on unclear answers, ask again without advancing. On resume, reuse still-valid choices already made in this run; if the creator goes back, clear descendants before presenting the new branch.
- Only after the leaf is confirmed, load its standard and apply [current positioning and exclusions](config/topic-positioning.json) before looking for candidates. The picker lists categories, not approved topics; scope restrictions still apply. A specific creator commission to work on an already chosen question is not open discovery. Preserve that question, route its main outcome to one leaf, and use `load ... --commissioned` for a commission-only category. The flag itself never grants approval or reverses an exclusion.
- Use an existing private directory outside the Skill, new for each run. Reuse it for retries and resumes. The loader binds `topic-category.json` and returns just that standard. Never browse sibling standards or borrow their rules, examples or candidates. Tags only refine searches. Retry a failed load in place. If the binding is incomplete, preserve it and restart cleanly in the same category. If it refers to a former second-level leaf, preserve the old run and resume the menu at that branch in a new run; wait for an explicit third-level choice. Never switch categories as a workaround. A creator-directed category change after binding starts a clean run and context; no sibling rule may be reused.
- Keep discovery, rivals, lists, retries and delegated work inside that leaf. Classify by the one outcome the question promises to explain, not by an object, location, or search tag. If scope is ambiguous or no leaf fits, pause to clarify. Do not invent a category or reject the topic itself for a routing mismatch. No qualifying result means no pitch, not automatic fallback. Cross-domain facts may support this claim. Search the **whole series** for duplicates without category filters; preserve full receipts privately. Hits are evidence, not new candidates.

Read [question, science and visible proof](references/question-and-proof.md) for this run. For open discovery first run the series access check in the [editorial screen](references/editorial-screen.md), before mining situations, and complete that screen before proposing anything. Its two audience-reach paths are evidence choices, not categories. Use the selected standard to substantiate the existing `visible_test` and `new_judgment`; never use it to waive a common gate.

### Independent vetoes before any assistant pitch

Every assistant pitch must clear the [independent audience and technical vetoes](references/editorial-screen.md#independent-vetoes-before-any-assistant-pitch). Category selection is not topic approval.

### Creator confirmation before production

**Stop at the researched proposal.** Run the section 0 pitch check and [lead with the result](references/editorial-screen.md#report-the-result-to-the-creator). Only ask whether to make a cleared episode from the recommended angle, in the originating conversation, unless already confirmed. For a research, shortlist, or simulation request, return the findings only.

- **Wait for explicit approval.** Research, comparisons and proposal revisions may continue. Do not start or delegate the Hook Lab package, G1 packet, script, storyboard, asset generation, voice synthesis, preview render, pilot or batch, paid or free.
- **Check the scope.** A direct instruction to produce that exact question and angle already counts. A topic mention, a generic “做一期”, a draft, silence, an ambiguous reply or approval of a script, layout, model or publication does not. Neither `review.status=selected` nor a manifest is creator consent. Keep approved editorial picks on the editorial path, not `user_commissioned`.
- **Verify on handoff and resume.** Keep the approved question, angle and a reference to the actual creator message in private project notes. Never invent evidence. If approval cannot be verified or the central question or causal angle changes, stop and confirm again. Reuse verified approval for unchanged work or title polish. Later production and release checks still apply.

Only after confirmation, load [Hook Lab and production handoff](references/confirmed-handoff.md) when requested. Do not load production or publishing manuals for discovery.
