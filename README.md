# science-video-skill

This repository is the global `science-video-production` Skill and the source for its two companion skills and six Codex role definitions. See the [series profile](config/series-profile.json) for the baseline version. Use the Git revision to identify an exact change.

| Task | Entry |
| --- | --- |
| Propose questions and check duplicates | [science-video-topic-selection](skills/science-video-topic-selection/SKILL.src.md) |
| Produce, review or repair a film or its assets | [science-video-production](SKILL.md) |
| Prepare a finished film, publish when authorized, archive or review results | [science-video-publishing](skills/science-video-publishing/SKILL.src.md) |

The [mechanical workflow](references/engineering-blender.md#mechanical-production) draws on *Mechanical Watch — Exploded View* by [Marina](https://x.com/itsmarinasid). This repository uses its own Blender checks and guidance. The example film, assets and renderer are not bundled.

## Install and update

Keep [one global working tree](references/global-skill-installation.md) with `SKILL.md` and `.git` together. For local Codex, clone `https://github.com/shixukai/science-video-skill.git` directly into `$CODEX_HOME/skills/science-video-production`. The default home is `~/.codex`. Other compatible clients can reference these same installed skill directories. Custom TOML roles are specific to Codex.

Run from the installed repository with Python 3.11 or later.

```sh
python -X utf8 scripts/global_skill.py
python -X utf8 scripts/sync_companion_skills.py --install
python -X utf8 scripts/sync_video_agents.py --install
```

After an update, inspect both sync plans with `--check`. Reconcile local differences before using `--install --replace-existing` on the affected set. Recheck the installed bytes and refresh client discovery as needed. See the [role guide](references/subagent-orchestration.md#installation-and-invocation).

## Local prerequisites

- [Topic index and storage](references/delivery-and-manifests.md) use an explicit archive root or private configuration. An unavailable index cannot establish a new topic's uniqueness.
- Configure the [narration runtime](references/voice-reference.md) privately. Keep prompts, credentials, episodes and review evidence out of Git.
- Select the [production route](SKILL.md#route-isolation-load-only-the-active-route) for the commission. Installation grants no authority to spend credits, transfer private assets or publish.

## Review tools

Read [review operations](references/review-operations.md) for local G1-A checks, evidence comparison, gain verification, original host references and isolated surface measurements. Keep the original project locks and old evidence. Run targeted offline tests with `python -B -X utf8 -m unittest discover -s scripts/tests -p test_review_operations.py`.

## Maintenance

Follow [AGENTS.md](AGENTS.md). Use FFmpeg, ffprobe and Pillow for the core media tests. The fixtures in `examples/blue-sky/` are for offline schema tests only.

Run the core test suites (protecting 3D provenance, story/opening gates, 1080p decode, anti-static-PPT motion, visual review integrity, topic dedup, cover typography, and delivery guards):

```sh
python -B -X utf8 -m unittest discover -s tests -t .
python -B -X utf8 -m unittest discover -s scripts/tests
```

Optional documentation/index checks (`scripts/rebuild_standard_index.py` and `scripts/check_reference_system.py`) are maintenance-only utilities and do not block everyday production or core test runs.

For a disposable Blender process (manual probe, not part of `unittest discover`), run `blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/tests/blender_mechanical_probe.py`. This checks evaluated geometry between frames and camera measurement across scales without rendering.

Structural checks and synthetic tests cannot certify a film or its rights.
