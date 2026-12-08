# Changelog

## Unreleased

* Correction: setting 81 is the grid code's number, not a 0/1 flag. We described it as 0 on every bare block and 1 on every GUI-authored ESS block, which is Systems A to D (1 is "Other"). The contributed files read 5 (VDE-AR-N 4105, internal NS protection) and 17 (EN 50549-1), each next to the file before it in the contributor's VEConfigure chain (tests/test_toggle_chain.py). Also corrected: release 0.9.0 recorded VEConfigure's grid-code options keyed 0 to 22 in `mk2vsc.ui.ENUMS` as if the key were the stored value; it is the list position, and EN 50549-1, 12th in that list (index 11), is stored as 17. The list is now `mk2vsc.ui.GRID_CODE_LIST` (display order only) and `ENUMS["EPROM_GridCode"]` holds the four stored values known. Nothing printed the list. docs/FIELDS.md.
* Correction: we said the assistant area's free-space counter plus the record length is always 2816. It is 2816 on every block of Systems A to H (MultiPlus and MultiPlus-II) and 4096 on both blocks of the System I Quattro (mk2vsc-70). The upload-form transforms, which write the 2816 budget, take split-phase MultiPlus pairs only. docs/ASSISTANTS.md 1, docs/FORMAT.md 5.
* Correction: we said the assistant flag at +0x36 takes f4, f5, e4 or e5, its low nibble 4 or 5 following the slot. That described Systems A to D. On every device download and GUI export of Systems A to I the low nibble is `(phases - 1) << 2 | the unit index of the block's phase master` (O1LER's reading, mk2vsc-70): 0 on a single unit, 4/5 on two-phase and split-phase pairs, 8/9/a on three-phase systems, where the second unit on a phase carries its master's number. The high nibble is e or f on format 1.33 and 5 on the format 1.30 Quattro (meaning Unknown). docs/FORMAT.md 3.1.1.
* The 37 files O1LER attached to mk2vsc-70 are in the corpus as Systems E to J (docs/FIXTURES.md): a two-phase MultiPlus pair with a 28-file VEConfigure toggle chain, a single MultiPlus-II with ESS (`.rvsc`), two three-phase systems (three and six units), a Quattro on format 1.30, and the firmware-update download, which the tests assert is refused (`REFUSED` in tests/conftest.py). 129 real files, 252 blocks. Claims that held only because Systems A to D were all we had are now scoped to them, stated as corrections: every ESS system carries one 704 and one 1152-byte record, and the 1152-byte body is identical on every system (both true on A to D only; docs/ASSISTANTS.md 2 tabulates Systems E to H); `BareSettingInfo` is byte-identical in every file and `Mk2vscInfo` reads 1.33 in every file (per firmware, and 1.30 on System I; docs/FORMAT.md 1). So are the slot bytes (`00`,`00`)/(`86`,`01`) in every file, the values of words 190 and 191, the assistant-area shapes, the 4001-byte schema, setting 1 reading 0x4dfe and setting 49 reading 0 on every block (docs/FORMAT.md 3.1, 5 and 7; docs/FIELDS.md; System I's Quattro reads 130 in setting 49); `diagnose`'s hit counts are over the 82 device-form files of Systems A to D. Five format claims the new files disprove are rescoped here and replaced in the entries below. The section-order test allows a second `BareSettingInfo` (System G).
* Reads blocks whose header is two bytes shorter, as on a format 1.30 Quattro download attached to mk2vsc-70: the phase byte, flag, unit index, serial, form marker, timestamp and settings array (+0x57) all sit two bytes earlier. Found by where the serial sits (`UnitBlock.header_shift`), device form only; the upload form with that header is refused as `UnsupportedLayout`, and the assistant transforms keep to the corpus header. Settings edits work and carry the untested-on-hardware notice. Previously such a file was refused. docs/FORMAT.md 3.1.
* `mk2vsc edit`, `mk2vsc diagnose --fix` and `Config.untested_on_hardware` say when a file differs from the systems every uploaded edit ran on (split-phase pairs of 48 V, 120 V MultiPlus units on firmware 2729560, format 1.33), naming each difference. The writer still edits such files when every guard passes; no upload of one has been tested (`writer.untested_on_hardware`). docs/SAFETY.md.
* `mk2vsc assistant remove` / `reinstall`, `upload_form.to_upload_form` and the experimental graft now require a split-phase pair (slots (00, 0) and (86, 1), `units.split_phase_pair_refusal`), the only shape they were derived and run on. Previously they checked only the assistant flags e4/e5, which two-phase pairs also carry, so a two-phase file was transformed without a word; and single-unit or three-phase files that carry an assistant were refused with "no assistant on every inverter", the wrong reason. The refusal now names the shape (mk2vsc-73). docs/ASSISTANTS.md 8.
* `ConcatenatedConfigurations` (a `RvmsParseError`): a file holding several configurations one after the other, each with its own magic header, as a VRM download made during a firmware update does, is refused by name with the offset of each header. Previously the section walk failed at the second header with "implausible section name" (mk2vsc-70). docs/ERRORS.md, docs/FORMAT.md 1.
* Correction (mk2vsc-71): we said setting 46 (highest acceptable mains voltage) is stored minus 100. That holds on the 120 V units of Systems A to D only: 230 V units carry offset +200 in their own schema, so mk2vsc read them 100 V low (270 V shown as 170 V) and an edit wrote a value 100 V away from the one asked for, inside the device's raw range. Readers and the writer now take each setting's offset from the file's own schema for every field at MEDIUM or above (`fields.fit`, `fields.fields_of`); a scale the schema contradicts is marked `!` in `show`, `schema_mismatch` in `decode`, and refused by the writer. docs/FIELDS.md.
* `ConflictingSchemas` (a `RvmsParseError`): a file with more than one `BareSettingInfo` is read only when their records are identical, and refused by name when they differ, since nothing in a block says which schema it follows. Previously the first schema was used for every block without a word. `census` says when a file carries several identical schemas (mk2vsc-72). Correction: docs/FORMAT.md 1 said the sections always appear in the order `Mk2vscInfo`, `BareSettingInfo`, then the blocks; a three-unit download attached to mk2vsc-70 carries a second `BareSettingInfo` after its first block. docs/ERRORS.md, docs/FORMAT.md 1.
* `UnsupportedLayout` (a `RvmsParseError`): an inverter block is read only when its header passes four checks (header word 3 at +0x13; an 11-character `HQ` serial at +0x3a after its length; ten zeros or the GUI blob at +0x45; `0x0180` directly before the settings array), all Observed on every block we hold. Previously a block whose header was two bytes shorter read as upload form and every reader (API, JSON decoder, `show`) returned settings from twelve bytes too far on (+0x63 instead of +0x57), with valid checksums (mk2vsc-70, reported by jonrisby). docs/ERRORS.md, docs/FORMAT.md 3.1.
* Tests: a corpus test either states a format claim, run on every well-formed device file, or a fact about Systems A to D (two-inverter pairs, firmware 2729560, 120 V, installed values, diagnose hit counts), run on their files only through the new `home_files` fixture. Schema checks use each file's own `BareSettingInfo` instead of the first fixture's. `MK2VSC_EXTRA_FIXTURES=<dir>` adds files that may not be committed to the corpus for one run, with manifest entries derived from the files; a file the reader refuses fails `tests/test_private_fixtures.py` with the reason. Assistant removal is tested to refuse topologies other than split-phase pairs. CONTRIBUTING.md, "Files you may not publish".
* Contributed files: a file attached publicly to a GitHub issue, pull request or discussion may join the fixture corpus on that attachment alone; a file sent privately still needs the contributor's consent sentence (docs/donate.md). Either way its serials are pseudonymised first. `tools/leakscan.sh` matches serials of every production year (`HQ1...` as well as `HQ2...`) and scans `.rvsc`, `.vsc` and `.vms` fixtures as well as `.rvms`. docs/PRACTICES.md, CONTRIBUTING.md.
* **Inverter parity check** (`mk2vsc/parity.py`). Every inverter block is compared on all 192 registers, named or not, against Victron's documented per-unit exception list (grid code 81 and 128-191, Virtual Switch, DC low shutdown). `check_parity()` / `check_parity_bytes()` RAISE `ParityMismatch` on a difference outside that list and `ParityNotComparable` when the file cannot be judged (fewer than two blocks, a short block, duplicate serials), so a caller must handle both or ask for the report form (`parity_report_bytes()`). Differences in settings that act on the shared battery are classed as probable commissioning errors. Written for N >= 2 inverters so three-phase files are checked rather than refused, but **only pairs are exercised against real hardware; N > 2 is untested and unsupported** (`docs/PARITY.md`). New CLI `mk2vsc parity FILE...` (exit 2 on mismatch, 1 when a file could not be read or compared); `mk2vsc show` prints the parity report when the units differ. Firmware is compared as well as settings (units must run the same version), and the block-length guard reserves the section checksum so a slightly short block cannot read checksum bytes as settings 190/191.
* Single-unit `.rvsc` and three-phase `.rvms` files. `fixtures/synthetic/`: a single-unit file (the byte prefix of a System A download), a three-unit and a six-unit three-phase file (one System A ESS block cloned with serials HQ0000A0003.., phase bytes 00/04/08, unit index, flags e8/e9/ea), built by `tools/gen_synthetic_fixtures.py` and checked against it; manifest origin `synthetic`, excluded from the corpus claim tests. `UnitBlock.phase_byte`, `unit_index`, `phase_label`, `phase_summary` decode +0x35/+0x37; `census`, `show` and the JSON print `phase L2, unit 1`. `has_assistant_flag` reads the flag's high nibble (e = records) instead of the pair values e4/e5. `firmware_version` and `schema.firmware_of_schema` return the low 24 bits of the firmware word; `firmware_word` and `firmware_word_high_byte` expose the rest and `census`/`show` say `(word high byte 0xc7)` when it is set; corpus output unchanged. `diagnose`: rules declare `min_units`; D2 and E2 do not run on a one-block file and the report carries `not_applicable {rule: why}` (files[] in the `report_version` 1 JSON; the `unverified_format` key and the `.rvsc` note are gone: the extension changes nothing). `tools/validate_dir.py <dir>`: the structural checks over a directory of files that cannot enter the repository, printing aggregate counts only (one of its checks is `records_imply_assistant_flag`: a block carrying assistant records always has flag high nibble `e`, and the converse does not hold, since stub, container and empty areas sit behind an `e` nibble too). An unrecognised `Mk2vscInfo` version string is bucketed rather than printed, the phase-model check requires a contiguous unique unit-index set, and `--strict` makes a value finding (alignment, census) set the exit status as a CI caller wants; docs/QA.md carries the table for ten files from other systems (1 to 6 units, four firmware families, format 1.30 to 1.33). docs/FORMAT.md 3.1.1 (phase/unit bytes per topology) and 3.3 (the firmware word's high byte, one file); README limits rewritten (covered: VE.Bus inverter/chargers behind a GX, `.rvsc` and `.rvms`, Venus 3.60 `/data/conf/` backups; not covered: VictronConnect and VEConfigure `.vsc`, MK3-only installs); the two offline checks (VEConfigure 3 in a VM; `mk2vsc -L -f` on a GX) in docs/QA.md and CONTRIBUTING.md; docs/donate.md.
* `SectionTooShort` (a `RvmsParseError`): a file whose sections and checksums are fine but whose `BareSettingInfo` or `BareSettingData` payload is shorter than the layout mk2vsc reads is refused by name, with the bytes found, the bytes needed and the record count a short schema holds, by `show`, `census`, `check`, `verify`, `diagnose`, `history` and `mk2vsc.load`; `validate` stays container and checksums only. `mk2vsc.units.check_layout(file)` runs the check; `schema.parse_schema` raises it. The 192-record schema length is not generalised (evidence and TODO in `mk2vsc/schema.py`). A one-block file cut from a corpus fixture is a byte prefix of it and parses, validates, aligns and round-trips (tests/test_short_files.py).
* `mk2vsc.census.census_text(data, name)`, `mk2vsc.api.verify_bytes(prepared, redownload)` and `mk2vsc.history.snapshots_from_bytes([(name, data)])`: the `census`, `verify` and `history` verbs on bytes already in hand, for callers that hold files in memory; the CLI runs through them, so the two cannot disagree.
* `mk2vsc diagnose`: configuration problems read from the settings themselves, with evidence, a fix to take or leave, a corrected file through the writer's guards (`--fix --accept ID`, `--set FIELD=VALUE`, `--copy-from SERIAL`) and a manual change sheet (`--sheet`); `--json` is the `report_version` 1 contract. Eight rules: D1 lead-acid profile on a lithium bank, D2 pair disagreement, C1 range edge (over `limits`), V1 low-voltage shutdown at the lead-acid default, V2 unreachable Virtual Switch return, E1 stub, E2 assistant on some inverters but not others, P3 upload form. Every finding carries decode confidence and an evidence class (device-confirmed / vendor-documented / inferred). A conditional finding's fix is refused until its question is answered (`--assume chemistry=`, `shared_battery=`, `ess_intended=`); a copy source is proposed only from a clean lithium block; conflicting values for one setting are refused; `--sheet` runs the writer's guards; an output that is the input or a link to it is refused; `--json` stays one document under `--fix`; the intent sidecar is readable by `check --intent`. Corpus hit counts are asserted by the tests (82 device-form files, 164 blocks). docs/DIAGNOSE.md.
* `mk2vsc.schema.nominal_voltage()`: 12, 24 or 48 V from the absorption record's minimum; the writer's DC voltage plausibility bounds (`fields.DC_VOLT_IDS`) scale with it instead of assuming a 48 V system (synthetic 24 V and 12 V twins accept absorption 28.4 V and the AC output voltage unchanged).
* `set_bits`: set or clear one bit of a flag register, target bit checked against the schema's settable mask; only qualified bits without an override (today the LithiumBattery bit, setting 60 bit 4).
* The writer refuses the grid-code block and its validity words, settings 81, 128, 129-189, 190 and 191 (`fields.GRID_CODE_LOCKED`), with no override flag; `EDITABLE` excludes them. Observed 2026-09-04: a live System A took a device-form file that changed only setting 191 (0x0101 -> 0xff00); it was not refused before the reset began, the dialog ran "Resetting VE.Bus products", and the GX went offline within ten seconds (docs/HISTORY.md, docs/SAFETY.md); cause Unknown pending the re-download. 128/191 descriptions carry VEConfigure's GridSettingsValidCheckerA/B name. mk2vsc-36 reading (a) recorded as tested: a 191-only mismatch is not a pre-write gate. The CLI flag is `--allow-unverified` in every doc.
* The +0x4f timestamp is a file-generation stamp, not an acceptance gate: four System B fixtures from 2026-09-04 (three downloads of unchanged content with increasing stamps, and a back-stamped file the device accepted) and a test. mk2vsc-36 rewritten around the observed rejections; the fixtures show the device had written its grid-code words (190/191) during the August attempts and the archived files it refused carried the earlier words, but a device-form file with differing words was accepted on 2026-08-14, so the cause is recorded as unknown with both readings. Rule 2 kept as practice. 92 fixtures.

## 0.10.0 (2026-09-04)

* `mk2vsc assistant remove` and `mk2vsc assistant reinstall`: remove an assistant from a system, or reinstall the one an earlier download of the same system carried, as upload-form files. Proven on one live system on 2026-09-04 (ESS removed and put back; re-downloads verified). Uploading them resets the VE.Bus, as any assistant change does, GUI included; `--resets-the-vebus` acknowledges that.
* The upload-form transform moved from `mk2vsc.experimental` to `mk2vsc.upload_form`; `experimental to-upload-form` is gone, `experimental graft` (first-time install from another system's records) stays gated and unproven.
* Four System D fixtures from the cycle (post-T5 ESS download, the accepted removal file, the bare re-download, the ESS re-download); 88 files.
* Settings 128/191 also take 0x0201 and 0x0301 (System D); descriptions updated.
* docs: during a Remote VEConfigure operation, GX-based monitoring can report the site disconnected for under a minute and carry a stale inverter state while the MK2 tunnel holds the VE.Bus port (observed on two systems; inverter behaviour not measured independently); not a file fault; health checks must allow for the window (WORKFLOW "Monitoring during a remote operation", CHANGE_CONTROL Rule 4).

## 0.9.0 (2026-09-04)

* VEConfigure placement for every setting and flag bit the GUI shows (`mk2vsc/ui.py`): tab, group and field label, from the layout talas9/rvsc-tools observed on VEConfigure 1.33 (MIT, credited), keyed by identifier. `Field.ui`, `mk2vsc fields --by-tab`, and an "In VEConfigure" column in docs/FIELDS.md. 62 settings and 32 bits placed; 7 GUI fields are computed by the GUI from other settings; 6 have no known setting. The Ignore AC input tab (settings 52 to 59, 70) is placed from our own screenshot; UPS function (setting 0 bit 3, inverted) and Dynamic current limiter (setting 1 bit 12) from Victron's MK2 document and xcellsior's toggle-and-diff. NOTICE.md gains a third-party section with the MIT notice.
* Flag bits 3 to 9 of setting 60 named from VEConfigure's identifiers; VEConfigure option text for the grid-code list (0 to 22) recorded in `mk2vsc.ui.ENUMS`.

## 0.8.0 (2026-09-04)

* The settings array is 192 entries. Settings 190 and 191 are grid-code words (0xffff until a grid code is set; then 190 = 0xfff5 and 128 = 191 = 1 or 0x0101, set per inverter; partly retained after a grid code is removed). They were previously read as the assistant record's "marker" and "subtype"; the assistant area now starts at +0x1d9 as `u16 length | body | tail`. `grid_code_words()` reports never / set / residual; `census` prints it; `show` lists 190/191. Settings 128/190/191 descriptions updated. Issue #24 re-stated: the differing word is setting 191, set per inverter by the grid-code step; System C's two inverters carry different values.

## 0.7.0 (2026-09-04)

* `show` prints the alignment self-check under each inverter and marks any physical setting sitting at the minimum or maximum of its own schema range when that limit is not the default (`mk2vsc.limits`). On the fixture corpus this marks exactly the blocks commissioned with absorption = float = 48.00 V.
* `check` fails a block whose settings array does not align with the device schema and warns on at-limit settings.

## 0.6.0 (2026-09-04)

* Fixture serials are pseudonyms (`HQ0000A0001` style); every other byte unchanged, checksums recomputed. The leak scan refuses real-format serials.
* Alignment self-check (`mk2vsc.align`): the settings-array offset is scored against the file's own schema ranges; `census` reports it and the writer refuses files whose array is not where the layout model expects.
* CI checks that the generated settings table in docs/FIELDS.md matches `fields.py` (`tools/check_generated.py`).

## 0.5.1 (2026-09-04)

* Documentation site at https://kylehart.github.io/mk2vsc/ (GitHub Pages from `docs/`), CITATION.cff, NOTICE.md (interoperability and trademark notice, editing guards stated), PyPI project links, README opening rewritten around the terms people search for. No code changes.

## 0.5.0 (2026-09-04)

* Every setting index 0 to 191 now carries VEConfigure's own identifier (`Field.eprom`, `EPROM_NAMES`), from the identifier table published by talas9/rvsc-tools (MIT). Settings above 65 renamed from those identifiers: `fs_ubat_start_V` .. `fs_ubat_stop_delay_s`, `vs_dont_ignore_soc_below_pct` (= vs2StartOnSOC), `inverter_current_limit_during_assist_A` (73 was mislabelled a voltage), `abs_to_float_soc_reset_pct`, `ubat_dont_charge_V`, `grid_settings_valid_checker_a`, reserved and grid-code slots.
* `vs_usage` and `charge_characteristic` enum option text from VEConfigure.
* README: related projects; the "no prior art" statement corrected.

## 0.4.1 (2026-09-04)

* `mk2vsc census` is now the self-check report contributors are asked for: structure, checksum status, schema parse, settings-in-range count, key values per inverter, and the reporting hint. Contribution docs and issue forms lead with it; the fixture form is replaced by a census-report form.
* Frequency decode fixed (Hz = 2500000 / raw).

## 0.4.0 (2026-09-04)

* Settings 0 to 65 and all flag bits now carry Victron's own names from the public MK2 Protocol 3.14 document; 63 of 80 named fields are HIGH confidence. New: Virtual Switch relay-mode settings 15 to 43, mains voltage window 44 to 47, assist boost factor 48, AES current limit 50/51, low-battery pre-alarm offset 63, three-phase mode 14, slave count 13.
* Renamed: `grid_code_active` -> `grid_code`, `solar_wind_priority_flags` -> `flags2`, absorption timers gain `_min`.
* Values with a schema offset (durations, pre-alarm offset, highest mains voltage) decode and encode correctly.

## 0.3.0 (2026-09-04)

* `BareSettingInfo` decoded as the device settings schema: one 10-byte record per setting with scale, offset, default, min and max (`mk2vsc.schema`). The writer now refuses raw values outside the device's own range; the fields table shows each setting's default and range.
* From the schema: Virtual Switch durations are `raw - 1` seconds/minutes (MEDIUM, editable with `--allow-unverified`), setting 62 is the output frequency (60.00 Hz, stored as a period), charge efficiency is `(raw + 1) / 256`, settings 63/71 are signed offsets, 70/74 percentages, 81 a 0..32 grid-code index.
* Field values now honour the schema offset (e.g. `vs_udc_below_for_s=20`).

## 0.2.1 (2026-09-04)

* Virtual Switch block decoded from the VEConfigure tab and the same-period download (issue #8): load thresholds are current in 0.01 A (`vs_load_high`, `vs_load_low`, HIGH, editable), SoC-lower is setting 51 at x0.5 % (MEDIUM), SoC-higher 50 (LOW), durations 53/55/57/59 located but encoding unknown. Settings 16 to 18 and 28 to 30 identified as a second copy of the same conditions.
* Installations are referred to by public aliases System A to D. Fixture directories and files are
  `system_a` ... `system_d`; the manifest key `site` is now `system` with values `A` ... `D`.
  `tools/leakscan.sh` refuses the former names.

## 0.2.0 (2026-09-04)

Redesigned for first use. No backward compatibility with 0.1.x command names.

* CLI is now `show`, `edit`, `verify`, `check` (the loop), plus `diff`, `history`, `validate`, `fields`,
  `census`, `experimental`. `edit` writes `<file>.edited.rvms` next to the input and never overwrites it;
  `check --expect field=value` needs no intent file; `verify` is the one-command post-upload proof.
* Field aliases: `absorption`, `float`, `charge_current`, `ac_limit`, `low_shutdown`, `restart_offset`,
  `vs_entry`, `vs_return`, `capacity`, `soc_bulk_end`, `grid_code`; numeric setting IDs accepted.
* Python facade: `mk2vsc.load()`, `Config.set/set_many/save/check/diff/summary`, `Unit[...]`, `mk2vsc.verify()`.
* `show` groups settings by function, hides low-confidence entries unless `--all`, flags inverter disagreement.
* Removed: `info`, `decode`, `set`, `qualify`, `fix` (use the library for checksum repair).

## 0.1.1 (2026-09-04)

* Packaging only: release workflow renamed to `release.yml` to match the PyPI trusted publisher; first PyPI publish. No code changes.

## 0.1.0 (2026-09-03)

Initial extraction into a standalone repository from the tooling we built while operating four
MultiPlus systems between June and September 2026.

* Section parser and serializer with byte-exact round trip (`mk2vsc/sections.py`).
* Integrity checksum: a plain 32-bit little-endian word sum over every section from its length prefix.
  This replaces the earlier description "sum from block offset 2 plus the constant 0x6142000F"; the
  constant was the section's own first word.
* Per-inverter block model with device-form and upload-form detection (`mk2vsc/units.py`).
* Settings table keyed by VE.Bus setting ID (array of 190 u16 at block offset +0x59) with a
  confidence level per field (`mk2vsc/fields.py`). The earlier field `vs_soc_pct` at +0x10a is retracted;
  that byte is the high byte of setting 88.
* Decoder, by-serial diff with bookkeeping classification, guarded length-preserving writer,
  intent-based qualifier, read-only assistant-area parser, and the `mk2vsc` CLI.
* Experimental package `mk2vsc.experimental` (ESS graft, device-to-upload-form transform), gated behind
  `--i-accept-the-risk`, with regression tests against the August 2026 attempt files; docs/ESS_INJECTION.md
* Corpus of 84 unique fixture files with manifest, and 468 tests that check every documented claim
  against it.
* Documentation: FORMAT, FIELDS, CHANGE_CONTROL, WORKFLOW, SAFETY, QA, ASSISTANTS, ERRORS, HISTORY,
  FIXTURES.
