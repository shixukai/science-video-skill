# Maintain the installed Skill directly

Follow the [single-installation contract](references/global-skill-installation.md#maintain-the-installed-git-working-tree). Inspect status and fetch the upstream before editing. Preserve unrelated changes. Commit and push only within the requested scope. Maintenance does not authorize production or publication.

Write shared instructions in English. Keep localized copy, test cases and model inputs in their intended languages. Keep private data outside this repository. Test rule changes with in-memory overlays or self-cleaning synthetic fixtures.

After changing a responsibility body, rebuild the navigation index and run the structural checker using the [maintenance commands](README.md#maintenance). Run relevant regressions, verify companion and role sync when applicable, and report actual results.
