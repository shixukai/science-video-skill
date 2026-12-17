# One global installation

Find the entry by `name: science-video-production`. Run `python -X utf8 scripts/global_skill.py` to identify the active installation. Local Codex uses `$CODEX_HOME/skills/science-video-production` (default `~/.codex/skills/science-video-production`). For a host-managed personal Skill, use the host's official checkout and remote. The locator also checks `skills/remote-skills` and the managed host's `/root/.codex/skills/remote-skills`, ignoring uninstalled entries. Multiple active copies are an error.

## Maintain the installed Git working tree

Keep `.git`, `SKILL.md` and resources together. Local `main` tracks `origin/main` at `https://github.com/shixukai/science-video-skill.git`. Work in the verified installation. Preserve local work while reconciling upstream. Avoid additional editing clones, staged source copies, worktrees and version-suffixed installs. If commissioned to maintain only an assistant-local checkout, identify it as such and report its commit separately from remote and installation status.

Sync the two companion entries and [Codex roles](subagent-orchestration.md#installation-and-invocation) using the [installation commands](../README.md#install-and-update). A directory link or client manifest may point to the same installed files. Verify resolved identity and actual discovery where available. An old chat catalog alone cannot establish client status.

## What projects retain

Keep media, adapters, production records and write-once rule hashes with the project. Call global scripts in place. Do not embed executable Skill copies in projects. When continuing after a change, compare the rules and document affected work and outstanding reviews before creating new locks. Preserve old evidence. Never refresh a hash to confer approval.

## Remove existing copies

Run `python -X utf8 scripts/global_skill.py --scan <project-root> ...` to distinguish independent copies, aliases and unreadable paths. Reconcile local edits and remote history before any authorized removal. Preserve private evidence, recovery archives, unrelated files and other skills. Rescan and report coverage, independent copies and scan errors. Do not infer absence from failed reads.
