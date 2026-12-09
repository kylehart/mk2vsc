---
title: "mk2vsc diagnose: configuration problems read from the settings"
description: "The diagnose rules, their evidence, the report_version 1 JSON contract, fixes through the writer's guards, and the manual change sheet."
---

# `mk2vsc diagnose`

`diagnose` reads a Remote VEConfigure download and reports configuration problems from the settings
themselves, with the evidence for each, a proposed fix the user may take or leave, a corrected file built
through the writer's guards, and a manual change sheet for anyone who prefers to type the same change into
VEConfigure.

```
mk2vsc diagnose download.rvms
mk2vsc diagnose download.rvms --assume chemistry=lithium
mk2vsc diagnose download.rvms --fix --accept D1:HQ0000A0002
mk2vsc diagnose download.rvms --fix --accept D1:HQ0000C0001 --set absorption=56.8 float=54.0 low_shutdown=48.0
mk2vsc diagnose download.rvms --sheet --accept D2 --copy-from HQ0000A0001 --assume shared_battery=yes
mk2vsc diagnose download.rvms --json
```

Findings are observations with evidence, not verdicts: "absorption is 48.00 V, the schema minimum; default
57.60 V; a lithium bank above that voltage is never charged", never "misconfigured". Nothing is applied
silently: `--fix` writes `<FILE>.corrected.rvms` only for the finding ids named with `--accept`, the input is
never touched (a path that is the input or a link to it is refused, `--overwrite` or not), and the corrected
file goes through `set_settings` and `set_bits` with every guard they have (docs/SAFETY.md). `--sheet` runs
the same guards before printing, so a sheet never asks a human to type a value the writer would refuse. A fix
that needs a value the file cannot supply asks for it (`--set FIELD=VALUE`); no generic chemistry template is
ever proposed. A copy fix with no automatic source asks for `--copy-from`, and an explicit `--copy-from`
overrides the source a rule proposed (the LithiumBattery flag follows the source in both directions). Two
accepted findings that want different values for one setting are refused rather than resolved by order.

**A conditional finding's fix is refused until its question is answered.** D1 and V1 need the chemistry, D2
needs `shared_battery=yes`, E2 needs `ess_intended`; `--assume` answers them and the report's `assumptions`
records what was stated. Under `--assume chemistry=lead-acid` D1 and V1 do not run and D2 proposes no source;
under `shared_battery=no` D2 does not run; under `ess_intended=no` E2 recommends completing the removal
(`mk2vsc assistant remove`) instead of a reinstall. Bit writes refuse the grid-code block exactly as value
writes do (`fields.GRID_CODE_LOCKED`).

## Two confidences per finding

- **Decode confidence** is the weakest field the finding read, from the settings table (CONFIRMED, HIGH,
  MEDIUM, LOW, UNKNOWN; docs/FIELDS.md). A fix is only offered for CONFIRMED and HIGH fields.
- **Evidence class** is how sure we are of the *behavioural* claim: `device-confirmed` (a before/after on
  hardware), `vendor-documented` (a Victron citation), or `inferred` (a corpus or forensic pattern). Decode
  certainty does not transfer to behaviour.

## Chemistry

Rules that depend on the battery chemistry read it from `--assume chemistry=lithium|lead-acid` when given,
else infer lithium when any inverter of the file carries the LithiumBattery flag (setting 60 bit 4; the two
inverters of a pair share one battery), else mark their findings `conditional` and list the question. The
report's `questions` array names every such question and the findings it affects.

## The rules (Phase 0)

Every rule names the corpus fixture that triggers it, and `tests/test_diagnose.py` counts its hits over the
device-form files of Systems A to D (82 files, 164 blocks); the counts below are those tests' numbers and are regenerated with the corpus.

| id | Finding | Signature | Severity | Evidence class | Corpus hits | Fix |
|---|---|---|---|---|---|---|
| D1 | Lead-acid factory profile on a lithium bank | Lithium chemistry (stated or inferred) and two or more of: LithiumBattery flag clear; absorption or float at the schema minimum or at the lead-acid schema default; flags0 bit 11 set; charge curve 3 (adaptive + BatterySafe); low-voltage shutdown at the schema default; capacity 0 Ah; VS return at the schema default | BLOCKS when absorption sits at the schema minimum (the bank is never charged), else DEGRADES | device-confirmed (talas9's 24 V case; three of eight fleet inverters) | 48 | copy the profile from the other inverter when it is clean (zero votes and the flag set; a one-vote block passes D1 but is never a source); else enter absorption, float and low-voltage shutdown; set the LithiumBattery flag; curve to 1. Storage mode (flags0 bit 11) is reported, not written: that bit is not yet qualified |
| D2 | Paired inverters disagree on a shared battery | Different values on any CONFIRMED value field (settings 2, 3, 54 and 58: absorption, float and the two Virtual Switch voltages), or a different LithiumBattery flag | DEGRADES | device-confirmed | 44 | copy from the one clean lithium block (zero D1 votes, flag set) unless lead-acid was stated; otherwise the user names the source (`--copy-from`). Conditional on `shared_battery` |
| C1 | Setpoint at the edge of its allowed range | `mk2vsc.limits.at_limits()`: a CONFIRMED/HIGH physical setting at its schema minimum or maximum when that limit is not the default; a current at its maximum (the unit's full rating) is not flagged | DEGRADES | inferred (heuristic after talas9/rvsc-tools) | 14 | enter the intended value |
| V1 | Low-voltage shutdown at the lead-acid default | `dc_low_shutdown_V` equals the file's schema default (37.20 V on the 48 V model) with lithium chemistry | FRAGILE | inferred (fleet forensics: a blackout at 48.5 V while SOC read 39 %) | 18 | enter a floor for this battery |
| V2 | Virtual Switch return threshold unreachable | VS in an ignore-AC mode (`vs_usage` 2, 3, 5 or 6; in relay or generator mode the threshold is inert), no assistant, and `vs_accept_battery_above_V` at or above `absorption_V` or at its schema default (64.00 V on the 48 V model) | FRAGILE | inferred (a 5.6-day pass-through episode) | 1 (System C unit 1, 2026-06-23: return 53.0 V above absorption 48.0 V; the factory blocks carry 64.0 V but sit in relay mode) | enter a return voltage below absorption |
| E1 | Failed by-file assistant install (empty stub) | the `40 00 a7 fe` container signature in the assistant area | BLOCKS | device-confirmed (three corpus downloads) | 6 | on a split-phase pair, by file through `mk2vsc assistant reinstall` from an earlier download carrying the assistant (resets the VE.Bus); on any other shape, or without such a download, VEConfigure. The writer refuses the file until then |
| E2 | Assistant on some inverters but not others | records on some blocks, none on others | BLOCKS | device-confirmed (System C, 2026-07-17 to 07-20) | 10 | as E1 (split-phase pairs only); names the inverter that lacks it. Conditional on `ess_intended` |
| P3 | Upload-form file offered as device state | the 16-byte GUI export blob at +0x45 | INFO | device-confirmed | 7 files | none: diagnose a fresh device download |

Every voltage in this table is the 48 V model's number; a rule reads the file's own schema default and
range, so it holds on 12 V and 24 V units. No 12 V or 24 V device file is in the corpus; one Quattro (System I, 48 V) is. The rules run
per block on any number of inverters: on a single-unit file D1, C1, V1, V2 and E1 run and the pair rules D2 and
E2 are reported as not applicable (`not_applicable` in the report); on three-phase files every rule runs across
all blocks (tests/test_topologies.py, on the synthetic fixtures). No finding on a single-unit or three-phase
file has been confirmed against a device.

## File status

`diagnose` reports one of: `ok`, `unparseable` (every file the reader refuses by name, a duplicated serial
included; docs/ERRORS.md), `checksum_invalid`, `upload_form`, `no_schema`, `misaligned`. Rules run only on `ok`. A rule that compares inverters (D2, E2) needs two blocks; on
a one-block file it does not run and `not_applicable` says why. The file extension changes nothing.

`editable` says whether the writer would accept the file (checksums, device form, no stub, schema, nominal
voltage, alignment), and `refusal_reason` carries the writer's own words when it would not. The change sheet
is produced either way.

## Report contract (`--json`, `report_version` 1)

```
report_version: 1
files[]:     name, status, message, serials[], editable, refusal_reason, nominal_voltage, chemistry,
             chemistry_source (stated | flag:<serials> | unknown), assumptions{}, not_applicable{rule: why}
findings[]:  id (stable: RULE or RULE:SERIAL[:FIELD]), rule, title, severity (BLOCKS | DEGRADES | FRAGILE | INFO),
             decode_confidence, evidence_class, conditional[] (question ids), serials[],
             evidence[]: serial, field, label, unit, raw, value, schema_min, schema_max, schema_default, confidence, vote,
             message, file, note,
             fix: null
                | {kind: "copy",   source | null, candidates[], targets[], fields[], bit_edits[]}
                | {kind: "values", needs_value[]: {serial, field, unit, current, schema_min, schema_max, schema_default},
                                   edits[]: {serial, field, value}, bit_edits[]: {serial, field, bit, set}}
                | {kind: "gui",    text, lacks[]}
questions[]: id, text, affects[] (finding ids)
assumptions: on each file, the answers stated with --assume (chemistry, shared_battery, ess_intended)
intent:      {edits[], bit_edits[]}   only after --fix or --sheet. <out>.intent.json holds the same edits plus the
             form `mk2vsc check --intent` reads (settings per field, serials); bit edits are listed but not checkable there
```

A page or script refuses a `report_version` it does not know.

## The manual change sheet

`--fix` and `--sheet` print, per inverter, where the setting lives in VEConfigure (tab › group › label, from
`Field.ui`, docs/FIELDS.md "In VEConfigure"), the value now and the value after. A field with no known
placement prints "(tab unknown)" rather than a guess. A flag bit prints as the box's ticked/unticked state,
honouring boxes that are ticked when the bit is clear.

## Nominal voltage

`mk2vsc.schema.nominal_voltage()` reads 12, 24 or 48 V from the absorption record's minimum in the file's
own schema and refuses anything else. The writer scales the plausibility bounds of the DC battery settings
(`fields.DC_VOLT_IDS`: absorption, float, low shutdown and restart, the VS thresholds, sustain) by nominal/48, so a
24 V correction is in range; AC settings such as the inverter output voltage keep their fixed bounds. Observed:
48 V on every download and GUI export in the corpus (Systems A to I). Inferred: 24 and 12 V from the schema
convention (talas9's 24 V unit reads absorption 24.00 to 32.00 V).

## Bit-level writes

`set_bits` sets or clears one bit of a flag register. The target bit must be inside the register's settable
mask (the schema's `max` for a flag register); the whole-word range check is skipped because observed
flags0 words have bit 15 set (0x81f4, 0x89b4, 0x89f4, 0x81b4 and 0x817c on Systems A to D), outside the 0x6ffc
mask. Without an override only qualified bits
are written: a bit qualifies when the corpus or a device holds a before/after flip of exactly that bit,
authored by VEConfigure or the device, on a system that subsequently ran, with no other bit of the register
changing. Today that is the LithiumBattery bit (setting 60 bit 4), on System A unit 1's commissioning
download. Flags0 bit 11 (storage mode: System E's VEConfigure chain flips exactly that bit, but in exported files,
not on a system that then ran) and bit 8 (DisableAES) wait for such a flip.

## What Phase 0 has not done

- No file from outside Systems A to D has produced a finding confirmed in VEConfigure; the findings on the
  contributed files (Systems E to I) have not been checked there. That is the exit criterion before the rules
  are treated as validated beyond this fleet.
- Storage mode on lithium (C4), absorption above the module limit (C3), and the remaining catalogue rules
  wait for a fixture that exhibits them or for a qualified bit.
