---
title: "How the project is run"
description: "Public record, evidence rules, safety rules, AI-assistance disclosure."
---

# How this project is run

This page says how the repository is maintained, so you can judge whether to trust it and know how to
take part. The maintainer's operational checklist is the `CLAUDE.md` file in the repository root; this
is the readable version.

## The public record is the project

Everything that matters is on GitHub, in the open:

- **Pull requests** for every change to `main`, including the maintainer's own. The PR says what
  changed, why, what evidence supports it, and which issue it closes. Pull requests are merged with a
  merge commit, never squashed or rebased, so the individual commits and the corrections made during
  review stay in the history of `main`. A review finding that changed the work is part of the record,
  not scaffolding to be discarded at merge. Because those commits are permanent, a branch is built one
  claim per commit, each with the tests that support it, rather than as a diary of attempts.
- **Issues** for every open question. Each unknown byte region, each unnamed setting, each hypothesis
  about device behaviour, each incident on our own hardware, and each file we wish we had is an issue
  with a label. The issue list is the honest map of what is and is not known.
- **Discussions** for questions and for reports from other systems that are not yet a bug or a claim.
- **Releases** with notes, tags, and a changelog.

## Evidence rules

- Statements about the file format are labelled Observed (checked by a test on every fixture),
  Inferred (the narrowest reading of the observations), or Unknown.
- Every named setting in `mk2vsc/fields.py` carries a confidence level, the evidence for it, and the
  values observed in the corpus. Promotion requires new evidence that is committed with the change.
- Every documented claim that can be checked is checked by a test in `tests/`: a format claim on every
  well-formed fixture, a fact about Systems A to D on their files. If
  your file makes one of those tests fail, that is a finding, not a nuisance; please open an issue.
- Numbers in the docs (file, block and test counts) are generated from the repository, not typed.

## Safety rules

- The library produces files. It never uploads. The decision to upload, and its consequences on a live
  battery system, are the operator's.
- The guarded writer only makes length-preserving changes to settings with CONFIRMED or HIGH confidence
  (others only with `--allow-unverified`; the grid-code settings never) on device-form downloads, and proves that nothing else in the file moved. Assistant removal and
  reinstall (`mk2vsc assistant`) produce upload-form files that reset the VE.Bus and are gated behind
  `--resets-the-vebus`. Installing an assistant on a system that never had one is in
  `mk2vsc/experimental/`, behind `--i-accept-the-risk`, with its full history in docs/ESS_INJECTION.md.
- Incidents caused by this tooling on our own systems are written up with what went wrong, what it
  cost, and what changed as a result (docs/HISTORY.md). Corrections are stated as corrections.

## Privacy and what never ships

The fixture corpus consists of real device files. It carries their save timestamps and inverter serials
replaced by pseudonyms of the real shape (docs/FIXTURES.md). It carries nothing else that identifies anyone: no VRM identifiers, no credentials, no
names. Installations are referred to by public aliases (System A to System D), never by the name of
the property or building they serve. `tools/leakscan.sh` runs before every push. It checks for shapes that
never belong here (real-format serials, VRM identifiers, credential names, email addresses, token formats)
and, on the maintainer's machine, for the names that must never be published. Those names are kept in an
untracked local file (`tools/leakscan.local`), not in the script, since a list in a public file would publish
them; without that file the scan fails. CI and contributors run `tools/leakscan.sh --generic-only`, which runs
the shape checks alone. One exception is allowed by name: the maintainer's product, Kapok Recover
(kapokrecover.com), may be named and linked. The local file lists exactly those two phrases as allowed, and the
scan still refuses every other private name. A file a contributor attaches publicly to an issue, pull
request or discussion may be added to the fixture corpus: the public attachment is the permission. A file
sent privately enters the corpus only with the contributor's written consent (docs/donate.md).

## AI assistance, disclosed

This project is developed with AI assistance (Claude, by Anthropic). Commits produced that way carry a
`Co-Authored-By` trailer. The model wrote much of the code and prose; it did not decide what is true.
Every format claim is checked by tests against real files, every live result was observed on real
hardware by the maintainer, and every doc was reviewed before merge. If you find a statement that is
not backed by a fixture, a test, or a described observation, open an issue: that is a defect.

## Releases

Semantic versioning; `0.x` while most of the settings array is unnamed. A release means a CHANGELOG
entry, a version bump, green CI on Linux, macOS and Windows, a tag, GitHub Release notes, and a PyPI
publish through the release workflow.

## How to take part

Run `mk2vsc census` on your own downloads and open a "Census report" issue with the output and what
the values should be. That report is the unit of contribution; files and screenshots follow only when a
report shows something worth chasing. See CONTRIBUTING.md.
