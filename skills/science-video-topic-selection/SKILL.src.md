---
name: science-video-topic-selection
description: Suggest science video topics or lists with duplicate checks only. Production and publishing are separate tasks.
---

# Science Video Topic Selection

## Frame an open brief

When the angle is open, look for the moment a familiar sight becomes a puzzle (「天天见，却没想过」). Start one level above the part in an everyday scene, a working system or a natural process. Find one relationship the viewer can see in motion before learning any technical terms.

Draft the question from the viewer's point of view. What would they naturally expect? Which object, edge or gap could they follow, against what reference? What could they spot or predict next time once they understand the cause? Let a genuine surprise or an overlooked change carry the question. Skip the wrong guess if it would be artificial. Leave an unverified explanation open.

For example, narrow “自动扶梯是怎么工作的？” to “上行扶梯快到出口时，前后两级台阶怎么就一样高了？” Follow one step relative to the one ahead. The changing height difference gives viewers something to solve. A small object works too, as in “拉链明明拉上了，后面怎么又裂开了？” For a series, vary the puzzle and the clue across episodes.

Use this to generate and phrase ideas. Preserve requested angles, including part-level questions, and the requested output format. A titles-only request stays titles only. No extra ranking, eligibility test or research package follows from this framing.

## Duplicate checks

[Configuration](config/topic-positioning.json) applies to every suggestion, list, pilot and open brief. Deduplication is the only selection criterion. Follow the current request for subject, wording and quantity. No category, blacklist, audience, complexity, novelty research quota, title style, production feasibility, evidence package, independent vote or additional ranking requirement applies.

Use the installed science-video-production scripts. Resolve the existing series archive from the request, `SCIENCE_VIDEO_ARCHIVE_ROOT` or private storage configuration. If needed, supply `--archive-root <absolute-directory>` to the lookup. Check accessible storage before asking for a missing location. Never fabricate an empty archive to obtain a clear result. Use the topic itself as a working title if necessary. Include known mechanism keywords for matching, or omit them when unknown.

    python -X utf8 scripts/topic_index.py check-duplicate --topic "<topic>" --title "<working title>"

Check the series index and archive/, release-candidate/ and review-pending/. Exclude duplicates and repeated entries in the current list. For possible_overlap inspect the matches and add distinct_angle_verified=true and a note to the lookup only if distinct. An unchecked lookup cannot establish uniqueness. Repeat a lookup when the topic, title or matching keywords change. A shared broad subject alone does not establish duplication.

Use the [record](assets/topic-decision-template.md) for one or more items. Check the final list with the following command and share the nonduplicates. If an individual candidate hits an overlap or lookup defect, exclude or repair only that item without rerunning verified nonduplicate lookups, and keep minor phrasing suggestions advisory without adding extra review rounds or gates. No other selection checks apply.

    python -X utf8 scripts/deliver_episode.py topic-outline --input-json <items.json>

For a decision use scripts/deliver_episode.py topic-manifest on one item. A verified explicit creator commission retains its original scope, including requested remakes.

### Creator confirmation before production

For suggestions alone, return the checked ideas and stop. For production, use a named commission, valid prior approval or explicit authorization to choose. If the subject remains undecided, present the researched question and its most revealing observation for a decision before G1. Hand the selected question and lookup to `science-video-production`. Carry the observation, subject and comparison into its existing brief when available. Do not apply production or delivery checks to a pitch.
