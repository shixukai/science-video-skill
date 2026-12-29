# Maintain the installed Skill directly

Follow the [single-installation contract](references/global-skill-installation.md#maintain-the-installed-git-working-tree). Inspect status and fetch the upstream before editing. Preserve unrelated changes. Commit and push only within the requested scope. Maintenance does not authorize production or publication.

Write shared instructions in English. Keep localized copy, test cases and model inputs in their intended languages. Keep private data outside this repository. Test rule changes with in-memory overlays or self-cleaning synthetic fixtures.

Run the core test suites listed in [README.md](README.md#maintenance) after changing runtime scripts, verify companion and role sync when applicable, and report actual results. Documentation/index checkers (`scripts/rebuild_standard_index.py`, `scripts/check_reference_system.py`) are optional maintenance utilities only when updating navigation indexes.
