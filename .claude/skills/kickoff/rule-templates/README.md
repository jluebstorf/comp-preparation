# Rule templates

During `/kickoff` Step 8, copy the templates that fit the chosen stack into `.claude/rules/`,
replace the `paths:` globs and the `<…>` placeholders with the project's real folders, tools and
commands, and delete what doesn't apply.

A rule file holds only the lines that **must never be missed** for files under its paths, and
points to the full source (ADR, `docs/design.md`, a skill). When the source changes, the rule
changes in the same commit. Claude loads a rule only when it works on matching files, which keeps
`CLAUDE.md` short.
