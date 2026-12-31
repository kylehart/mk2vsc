---
title: "How to decide whether to trust mk2vsc"
description: "The test suite, the fixture corpus, and how to verify the claims on your own system."
---

# QA: how to decide whether to trust this

Trust in a tool that writes configuration to a battery inverter has to be earned by evidence you
can re-run yourself. This page lists what we test, what the evidence does and does not cover, and
a recipe for verifying the toolkit on your own system before you let it write anything.

## The test suite

Everything runs against the real device files in `fixtures/` (see docs/FIXTURES.md). The three files
under `fixtures/synthetic/` are built from those blocks to exercise the single-unit and three-phase shapes;
they are not evidence for any Observed claim and the corpus tests exclude them.

A corpus test has one of two scopes. A claim about the file format runs on every well-formed device file and
must hold on any file mk2vsc reads. A fact about Systems A to D (two-inverter pairs, firmware 2729560, 120 V,
the values their installer chose, the exact hit counts of the diagnose rules) runs on their files only, and its
test name says so. A file from another system can break the first kind, and that is a finding; it cannot break
the second.

| file | what it proves |
|---|---|
| `tests/test_sections.py` | Every good fixture parses, every section checksum validates, the pointer chain is contiguous and ends at EOF, parse then serialize is byte-exact, rebuilding pointers and checksums from payloads reproduces the input byte-for-byte, the historical formula (`sum32(block[2:]) + 0x6142000F`) equals the plain word sum, `Mk2vscInfo` has the same shape in every file, `BareSettingInfo` is one template per firmware (Systems A to D: one format version, one schema), the three deliberately broken files are detected, the firmware-update download is refused as `ConcatenatedConfigurations` while each of its parts parses alone, and every `.vsc` is refused as `SavedSettingsFile` by the download readers and the writer, with `edit` writing nothing. |
| `tests/test_claims.py` | Every checkable claim in docs/FIELDS.md and `mk2vsc/units.py`, checked on all 252 inverter blocks of the 125 well-formed fixtures: serial position, firmware word (a seven-digit number; 2729560 on Systems A to D), slot bytes, assistant-flag encoding, the +10 upload-form shift (setting 5 lies inside its own schema range on every block under the offset model; 120 V on Systems A to D), timestamps are plausible unix times, CONFIRMED/HIGH fields decode to the values installed on Systems A to D, the grid code is 0 or 1 on Systems A to D, the byte at +0x10a (20, which reads like a 20 % SoC threshold) is the high byte of setting 88, settings 129 to 189 are the grid code's parameter block (0xffff unless a named standard is selected, the same words for one code on every block), and the field table itself is internally consistent (every CONFIRMED/HIGH entry states evidence). |
| `tests/test_toggle_chain.py` | The VEConfigure files contributed in mk2vsc-70, one option changed per file on the L1 unit: setting 81 stores the number of the grid code selected (1 Other, 5 VDE-AR-N 4105, 17 EN 50549-1, 0 after a reset), the L2 unit keeps its code, and the corpus holds no other value; settings 128 and 191 count every grid-code save and 190 follows the loss-of-mains choice; each of the chain's 27 steps changes exactly the bits and settings listed, on the L1 unit only, and every flag bit it moves has a confirmed VEConfigure placement; setting 0 bit 11 is storage mode, not the charge curve. |
| `tests/test_writer.py` | Edit then revert reproduces the original file byte-for-byte; an edit to all inverters changes only the intended bytes plus checksums; edits on ESS blocks leave the assistant area untouched; unverified fields, flag registers, unknown serials, out-of-range values, upload-form input and corrupt input are refused; the archived prepared files from the 2026-07-20 charge-profile corrections are reproduced exactly from their baselines. |
| `tests/test_diff.py` | Two real consecutive downloads differ only in bookkeeping; the pair whose blocks swapped file position is invisible when compared by serial while a positional diff shows dozens of differences; a stub download is reported as a content change; a GUI export and the device's re-download of it agree on every setting. |
| `tests/test_qualify.py` | Inverter disagreement fails; intended values pass on the corrected file and fail on the mismatched one; wrong-system serials fail; the stub fails; the rollback file that caused the month-long regression is caught. |
| `tests/test_assistants.py` | Bare blocks have the empty header and the free-space counter relation holds; every block of every ESS download carries one record; on Systems A to D GUI-installed ESS has exactly one 704 and one 1152 byte record per system and the 1152 byte body is identical across them; the records of Systems E to H as tabulated in docs/ASSISTANTS.md 2; the stub is detected on all six stub blocks. |
| `tests/test_manifest.py` | Every fixture, `.vsc` and `.vms` included, is in the manifest with a matching sha256 and size, and no two fixtures have the same content. |
| `tests/test_vsc.py` | The `.vsc` and `.vms` files of Systems K and L, read-only (docs/FORMAT.md 6): the `.vsc` settings array is where the file's own schema fits best (138/138 on K, 136/138 on L, next best 113); the schema records have System A's scales on 190 of 192; VEConfigure's second copy of the settings (`DatafileSection`) is each decoded setting times a factor fixed per setting in every file VEConfigure wrote, and its check byte holds in those files and fails in the hand-edited `test_b`; the contributor's two edits sit where the reader places setting 4 and key 4; each `.vsc` header group equals its `.vms` record by unit index; the `.vms` mode byte matches the file names; `show`, `validate` and `census` read both and the reader refuses layouts it has not seen. Not covered: what VEConfigure or a device does with any of these files. |
| `tests/test_cli.py` | Exit codes and output of every subcommand. |
| `tests/test_topologies.py` | The synthetic single-unit and three-phase files (built by `tools/gen_synthetic_fixtures.py`, checked byte for byte against it): one, three and six inverters parse, validate, align and round-trip; the single-unit file is the byte prefix of its source; the phase and unit bytes decode per block and appear in `census`, `show` and the JSON; `diagnose` runs the per-block rules on one unit and reports D2 and E2 as not applicable; the writer edits absorption and float on the single-unit file with only those bytes and the checksum changing, and the revert is byte-exact; the firmware number is the low 24 bits of the word (a corpus block with the high byte set reads 2729560 and `census` says so); the assistant flag is read by its high nibble; `tools/validate_dir.py` prints aggregates and nothing identifying. |

Run it:

```sh
python -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/pytest
```

1045 tests, under eight seconds: 1044 pass, and the private-fixture refusal test is skipped unless `MK2VSC_EXTRA_FIXTURES` names
a directory holding a file the reader refuses.

## The corpus and its limits

129 unique files (125 well-formed with 252 inverter blocks, 3 negative controls, 1 refused file) from ten systems:

- 92 files from our own Systems A to D: 8 inverters in 4 two-inverter split-phase systems, one firmware version
  (2729560), one format version (1.33), downloads spanning June to September 2026;
- 37 files contributed in mk2vsc-70 from Systems E to J: two-phase, single-unit, three-phase (three and six units)
  and a Quattro split-phase pair, 15 inverters (14 in the readable files), five firmware versions among the readable files,
  format versions 1.30 and 1.33 (1.32 in the refused firmware-update download),
  including 30 VEConfigure exports (docs/FIXTURES.md);
- 18 `.vsc` and `.vms` files contributed in mk2vsc-70 as Systems K and L: one 12 V MultiPlus and VE.Bus System
  Configurator demo units. They are not downloads; tests/test_vsc.py reads them and the corpus tests do not.
Three files are deliberately broken and listed in `tests/conftest.py` `KNOWN_BAD` with the reason: a file with
deliberately stale checksums (a negative control for the validator), a 2026-07-21 graft whose pointer chain is
broken (never uploaded), and a 2026-07-20 file whose last pointer lands inside the file (refused as mk2vsc-49).

What the corpus does not cover, and therefore what the tests cannot promise:

- Uploads to anything but Systems A to D. Every file the device accepted from this toolkit was a split-phase
  MultiPlus pair on firmware 2729560; the contributed files are read and decoded, never uploaded by us.
- Firmware versions other than those listed in docs/FIXTURES.md, and format versions other than 1.30 and 1.33
  (the one 1.32 file is refused as two configurations).
- One Quattro only, and it is bare.
- Assistants other than ESS.

A claim test failing on a file from outside this envelope is the expected way to learn something.

### Files outside the repository: the aggregate evidence

Files from other people's systems are committed when their owner attached them publicly to an issue, pull request or
discussion (docs/PRACTICES.md); others are not (docs/donate.md says what we do with a donated file).
They are run through `tools/validate_dir.py`, which prints counts only: no file name, serial, timestamp or
full firmware number, and through the whole test suite with `MK2VSC_EXTRA_FIXTURES` (CONTRIBUTING.md,
"Files you may not publish"), whose log names the files and so stays local. The table below is that output for the set held on 2026-09-11: ten files posted
publicly by their owners on the Victron Community, used here for testing only. "phase_model" is the
per-slot byte pattern in docs/FORMAT.md 3.1.1 (not scored on two-unit files); "records_imply_assistant_flag"
is the one direction of the flag/area relation that holds on our corpus (a block carrying assistant records
always has flag high nibble `e`; the converse is false). The one alignment failure in the table is a
GUI-saved three-unit file with setting 85 at 0xffff, above its schema maximum (docs/FORMAT.md 3.3). The run
predates the tolerance of one out-of-range setting (`mk2vsc.align.MAX_OUT_OF_RANGE`), under which such a
setting is listed on an `alignment OK` line; the table has not been regenerated, since the files are not in
the repository.

Run on 2026-09-11 (`python tools/validate_dir.py <dir> --markdown`):

10 files, 20 inverter blocks (aggregate only; no names, serials or timestamps)

By unit count
| units | files |
|---|---|
| 1 | 6 |
| 2 | 1 |
| 3 | 2 |
| 6 | 1 |

By format version (Mk2vscInfo)
| format | files |
|---|---|
| 1.3 | 2 |
| 1.30 | 1 |
| 1.32 | 3 |
| 1.33 | 4 |

By firmware family (first two digits of the block firmware number)
| fw_family | files |
|---|---|
| 19 | 1 |
| 20 | 3 |
| 26 | 5 |
| 27 | 1 |

By form
| form | files |
|---|---|
| device | 8 |
| upload | 2 |

Facts
| fact | files |
|---|---|
| assistant records present | 6 |
| grid code set (setting 81 != 0) | 6 |
| firmware word high byte set | 1 |
| schema firmware differs from block firmware | 4 |
| diagnose status ok | 8 |
| diagnose status upload_form | 2 |
| diagnose status other | 0 |

Checks (pass / fail / not applicable)
| check | pass | fail | n/a |
|---|---|---|---|
| parse | 10 | 0 | 0 |
| checksums | 10 | 0 | 0 |
| round_trip | 10 | 0 | 0 |
| layout | 10 | 0 | 0 |
| schema_192 | 10 | 0 | 0 |
| alignment | 9 | 1 | 0 |
| census | 9 | 1 | 0 |
| diagnose_ok_or_upload_form | 10 | 0 | 0 |
| records_imply_assistant_flag | 10 | 0 | 0 |
| phase_model | 9 | 0 | 1 |

note: alignment failed on 1 file(s): a value outside its schema range; `mk2vsc census` on that file names the setting; --strict makes that set the exit status

## Two offline checks for hardware classes with no upload history

No file mk2vsc edited has been uploaded to a single-unit or three-phase system. Before the first such upload
of your own, two checks that need no target hardware and touch no VE.Bus:

1. **VEConfigure 3 in a Windows VM.** It opens any `.rvsc` or `.rvms` from disk and shows the values on its
   tabs; open the edited file, read the tabs, close without saving. Evidence that this works on files from
   systems the PC is not connected to: Victron's Remote VEConfigure manual describes editing the downloaded
   file offline, and Victron Community threads show Victron staff editing a stranger's downloaded `.rvsc` on
   their own PC for the owner to upload (observed 2026-09-11). What it proves: the file is well formed for
   Victron's own reader and the values decode as this tool says. What it does not prove: that the device
   accepts it.
2. **`mk2vsc -L -f <file>` on a GX you own.** The GX-side program that serves Remote VEConfigure and the
   Venus OS 3.60+ VE.Bus backup, `/opt/victronenergy/mk2vsc/mk2vsc`, has a list mode that parses a file and
   prints its firmware version, or reports the file as corrupt, without a VE.Bus operation. Evidence:
   venus-platform's `src/vebus_backup.cpp` (open source) calls `mk2vsc -L -f` on every backup in `/data/conf/`
   and parses the `Firmware version = N` line, logging "Discarding corrupt file" otherwise. Run it over SSH on
   any GX; the file need not be for that GX's system. What it proves: Victron's parser accepts the container.
   What it does not prove: the serial, unit-count and firmware gates of an upload (docs/ERRORS.md), which are
   checked against the connected system.

The same `/data/conf/` directory holds the VE.Bus backups Venus OS 3.60+ writes (`<firmware>-<name>-<tty>.rvsc`
or `.rvms`); they are the same file format as a Remote VEConfigure download, produced by the same program
(venus-platform source; Cerbo GX manual, VE.Bus Settings Backup & Restore), and are a second source of files
for the checks in this page.

## The live-verification protocol we used

For each of the five live uploads of 2026-07-20 that established the writer:

1. Fresh download into the change folder.
2. Prepared file built with the writer; self-verification proved only the intended bytes and the
   section checksums changed.
3. Upload through VRM Remote VEConfigure; "Success. The system has been configured."
4. Re-download; `diff` against the prepared file reports only the save timestamp, pointers and
   checksums; every setting verbatim.
5. VRM device page shows the new value; no VE.Bus errors; the battery charges to the new voltage
   on the next cycle.

The first was float 54.0 to 54.1 V on both inverters of one system (2026-07-20), chosen because a
0.1 V change cannot hurt anything and is unambiguous to read back. The same day the charge
profiles of four systems were corrected the same way.

## Review discipline

Code changes to the parser, writer or field table are reviewed independently before merge, with
the test suite green and, for anything touching the writer, an edit-and-revert byte-identity
check on every fixture. We treat a new field-table entry at CONFIRMED as requiring a live
read-back, and at HIGH as requiring a corpus-wide consistency check plus a public reference or a
matching GUI screenshot.

## Confidence summary

| area | status | evidence |
|---|---|---|
| Section grammar and checksum | proven | every section of the 125 well-formed corpus files and both parts of System J; the live uploads of July and September 2026 accepted (docs/HISTORY.md); byte-exact round trip on every fixture |
| Settings array as VE.Bus setting IDs 0 to 191 | strong | absorption/float anchor IDs 2/3; IDs 5, 6, 65, 73, 81, 88 corroborate on every block of Systems A to D; the contributed systems read their own values (setting 5 at 230 V or 120 V) |
| Individual fields | mixed | all 192 IDs carry VEConfigure's identifier; decode confidence 4 CONFIRMED (written and read back live), 68 HIGH, 10 MEDIUM, 11 LOW, 99 UNKNOWN (reserved and grid-code slots, mostly 0 or 0xffff); docs/FIELDS.md lists each with its evidence |
| Guarded writer | proven for its surface | edit-and-revert byte identity on every fixture; reproduces the archived prepared files; the live uploads of July and September 2026 |
| By-serial diff and bookkeeping model | proven | real consecutive downloads, including the swapped-order pair |
| Qualifier | proven against its motivating incident | catches the 2026-08-14 rollback file (fixture); the 2026-08-21 one-inverter GUI write is the case the agreement check was written for, but we hold no fixture from that day |
| Assistant records | read; remove and reinstall | record framing, sizes, the stub signature and the program checksum; `mk2vsc assistant` removed and reinstalled ESS on one live system (2026-09-04) with re-downloads verified; edited ESS programs, built outside this repository, were installed on Systems A to D (2026-10 and 2026-11, docs/ASSISTANTS.md 4); the record body is not understood |
| First-time assistant install (graft) | experimental, gated | `mk2vsc.experimental` behind `--i-accept-the-risk`; reproduces three of the August 2026 attempt files byte-for-byte; the device stored them and no system started (docs/ESS_INJECTION.md) |
| Grid code | read; never edited | setting 81 is the code's number; the writer refuses 81 and 128 to 191 with no override, and 5, 44 to 47 and 62 on a block with a named grid code; the dealer password is out of scope by policy |
