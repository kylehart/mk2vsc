# Working rules for this repository

These rules apply to every session (human or AI-assisted) that changes this repository. They exist so
that the public record of the project is complete, honest, and useful to strangers. The public version
of these rules is docs/PRACTICES.md; this file is the operational checklist.

## 1. Everything goes through the public record

- Every change lands on `main` through a pull request, even from the maintainer. The PR description
  says what changed, why, what evidence supports it, and which issue it closes. Merge with a merge
  commit (`gh pr merge --merge`); squash and rebase are disabled on the repository so that the commits
  and the review corrections behind a change remain readable on `main`. Build the branch one claim per
  commit, each with the tests that support it: the commits are permanent, so they are written to be
  read, not as a diary of attempts. Fold a fix for unshipped work into the commit it corrects; keep a
  correction as its own commit when it changes a claim that was already made.
- Every open question, unknown byte, hypothesis, incident, and idea is a GitHub issue with a label.
  If we discuss something worth remembering, it becomes an issue or a doc change the same day.
- Decisions are recorded where they were made: an issue comment, a PR description, or a doc. Nothing
  that matters lives only in a chat transcript.
- AI assistance is disclosed. Commits produced with Claude carry `Co-Authored-By: Claude ...`; the
  README and CONTRIBUTING say the project is AI-assisted and that all claims are verified against the
  fixture corpus by tests, not by the model.

## 2. Claims need evidence, and the evidence is in the repo

- A statement about the file format is Observed, Inferred, or Unknown, and says which.
- Every Observed claim has a test in `tests/` that checks it against the fixtures. A claim without a
  test is Inferred at best.
- Every field in `mk2vsc/fields.py` carries confidence, evidence, and observed values. Promoting a
  field requires a new fixture pair or a screenshot, referenced in the commit.
- Generated tables are checked in CI (`tools/check_generated.py`); regenerate with `--fix`, never hand-edit.
  Counts in docs (files, blocks, tests) are regenerated, not typed.
- Reference docs describe the current state only. No "earlier tooling", "previously", "retracted",
  "used to", old names kept "so they raise an error". Narrative with dates and mistakes belongs in
  docs/HISTORY.md and docs/ESS_INJECTION.md, where the learning is the deliverable, and in CHANGELOG.md
  as terse entries. No backward-compatibility shims: remove, do not deprecate.

## 3. Safety of readers comes before completeness

- The writer edits only length-preserving settings on device-form downloads and self-verifies the
  diff; assistant removal and reinstall as upload-form files behind `--resets-the-vebus`. First-time
  assistant installs are experimental, gated behind `--i-accept-the-risk`, and documented as such.
- Never publish a command that uploads to a device. Uploads are a human action through VRM.
- Every incident on our own systems caused by this tooling is written up (docs/HISTORY.md,
  docs/ESS_INJECTION.md) with what was wrong, what it cost, and what changed as a result.
- Corrections are stated as corrections: "we previously said X; that was wrong because Y; now Z."

## 4. What never ships

- VRM portal IDs, VRM site IDs, tokens, passwords, the grid-code password, email addresses, names of
  companies or people other than the maintainer, and the names of the properties or buildings the
  systems serve. Systems are System A, B, C, D (fixtures `system_a` ... `system_d`); the mapping to
  real names lives outside this repository. Run `tools/leakscan.sh` before every push. It reads the names
  it refuses from `tools/leakscan.local`, which is gitignored (a linked worktree uses the main checkout's),
  and fails without it. Never copy those names into the repository, a commit message, an issue or a PR.
  `--generic-only` is for CI and contributors; on the maintainer's machine a missing list is fixed, not skipped.
- One exception (Kyle, 2026-12-08): the maintainer's product, **Kapok Recover** and **kapokrecover.com**,
  may be named and linked, for example to point at the browser Configurator. Those two phrases are `!` lines
  in `tools/leakscan.local`, and only those exact phrases are allowed; every other name on the list, the
  properties and buildings above all, still never ships.
- Files from systems we are not entitled to publish. A file a contributor has attached publicly (a GitHub
  issue, pull request or discussion) may join the fixture corpus: the public attachment is enough (Kyle,
  2026-12-08). A file sent privately (email, docs/donate.md) needs the contributor's consent sentence.
  Either way the serials are pseudonymised and `tools/leakscan.sh` passes before it is committed.
- Dependencies. The package stays zero-dependency; test tooling is the only dev dependency.

## 5. Releases

- Semantic versioning. `0.x` while the field table is mostly unnamed.
- A release is: CHANGELOG entry, version bump in `pyproject.toml` and `mk2vsc/__init__.py`, green CI on
  three OSes, a git tag `vX.Y.Z`, a GitHub Release with notes, and (once set up) a PyPI publish from
  the release workflow using trusted publishing.

## 6. Issue labels

`format-unknown` (a byte region we cannot explain) - `field-claim` (naming or promoting a setting) -
`hypothesis` (a testable idea about device behaviour) - `incident` (something that went wrong on
hardware) - `fixture-wanted` (a file we do not hold or may not publish: other firmware, Quattro, publishable three-phase and .rvsc downloads) -
`experimental` (ESS injection and other unproven work) - `good first issue` - `help wanted` -
`documentation` - `bug` - `enhancement`.

## 7. Session checklist

Before ending a session that changed anything: tests green, `tools/leakscan.sh` clean, CHANGELOG
touched if user-visible, PR opened or merged, issues updated, memory/notes reflect the repo state.
