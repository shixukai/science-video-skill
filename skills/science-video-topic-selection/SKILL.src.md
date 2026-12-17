---
name: science-video-topic-selection
description: Suggest science video topics or lists with duplicate checks only. Production and publishing are separate tasks.
---

# Science Video Topic Selection

## Frame an open brief

When the angle is open, start one level above the part. What happens in the larger scene that a viewer can see but not yet explain? Prefer one observable relationship in an everyday scene, a working system or a natural process. Widen the context, not the scope.

Physical size is not the point. “船闸是怎么工作的？” gives no particular puzzle; “船闸两头的闸门都关了，船怎么还在往上升？” does. A small object can work just as well: “拉链明明拉上了，后面怎么又裂开了？” This guides idea generation, not eligibility or ranking. Keep requested angles, including part-level questions.

## Duplicate checks

[Configuration](config/topic-positioning.json) applies to every suggestion, list, pilot and open brief. Deduplication is the only selection criterion. Follow the current request for subject, wording and quantity. No category, blacklist, audience, complexity, novelty research quota, title style, production feasibility, evidence package, independent vote or additional ranking requirement applies.

Use the installed science-video-production scripts. Use the topic itself as a working title if necessary. Include known mechanism keywords for matching, or omit them when unknown.

    python -X utf8 scripts/topic_index.py check-duplicate --topic "<topic>" --title "<working title>"

Check the series index and archive/, release-candidate/ and review-pending/. Exclude duplicates and repeated entries in the current list. For possible_overlap inspect the matches and add distinct_angle_verified=true and a note to the lookup only if distinct. An unchecked lookup cannot establish uniqueness. Repeat a lookup when the topic, title or matching keywords change. A shared broad subject alone does not establish duplication.

Use the [record](assets/topic-decision-template.md) for one or more items. Check the final list with the following command and share the nonduplicates. No other selection checks apply.

    python -X utf8 scripts/deliver_episode.py topic-outline --input-json <items.json>

For a decision use scripts/deliver_episode.py topic-manifest on one item. A verified explicit creator commission retains its original scope, including requested remakes.

### Creator confirmation before production

For topic requests, return the results without starting production. Before G1 verify the creator commissioned the chosen episode. Production requirements including source verification, final copy, the Hook Lab and the layered 2.5D environment belong to science-video-production after selection. The production option allow_environment_downgrade and delivery to review-pending/ never affect eligibility.
