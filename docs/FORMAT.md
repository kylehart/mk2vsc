---
title: "The Victron VEConfigure .rvms file format"
description: "Section grammar, per-section checksum, per-inverter block layout, device and upload forms, assistant area, and what remains unknown."
---

# The `.rvms` file format, as far as we understand it

This is the specification a Victron Community thread asked Victron to publish and never received. It is
reverse-engineered from device downloads, not from any Victron source, so every statement here carries
one of three labels:

* **Observed**: true of every file in our corpus, checked by the test suite (`tests/`).
* **Inferred**: the narrowest reading of the observations that we have not verified independently.
* **Unknown**: bytes we can locate but cannot explain.

The corpus behind every Observed claim: 129 device files from ten systems (`fixtures/`, see `docs/FIXTURES.md`).
92 are from our own four two-inverter split-phase systems (MultiPlus-II class, 48 V battery, 120 V output,
firmware 2729560, shown as "v560" in VRM, format "1.33"). 37 were contributed in mk2vsc-70 from six others:
two-phase, single-unit, three-phase of three and six units, and a Quattro split-phase pair, 230 V and 120 V,
format "1.30" and "1.33". §6 rests on 18 further contributed files that are not downloads. Three synthetic files
built from those blocks (`fixtures/synthetic/`) exercise the single-unit and three-phase shapes. Files from
other systems that we may not publish (single-unit, parallel, three-phase; four firmware families; format
versions 1.30 to 1.33) were run through `tools/validate_dir.py`; where a statement below rests on them it says
so with the file count, and the aggregate table is in docs/QA.md. Anything outside that envelope is untested.

### Names: `.rvsc`, `.rvms`, and "mk2vsc"

Victron's Remote VEConfigure manual calls the file `.rvsc` throughout, including the archive copy of a
multi-unit system; the software and the community use `.rvsc` for a single-unit file and `.rvms` for a
multi-unit one. Both are the same container described here; the only difference is the number of
`BareSettingData` sections. "mk2vsc" is the name of the program on the GX device that produces and consumes
the file (`/opt/victronenergy/mk2vsc/mk2vsc`, called by venus-platform's `vebus_backup.cpp`; Venus issue 1431
"Modify mk2vsc to allow single unit replace (included in v1.32)"), and the version string in `Mk2vscInfo`
is that program's version, so it follows the GX firmware rather than the VEConfigure build.

## 1. File grammar

**Observed.** A file is a magic header followed by a chain of sections. Every multi-byte integer is
little-endian.

```
file     := magic section*
magic    := u16 name_len(29) | "VEConfig setting section file"
section  := u16 name_len | name | u32 next | payload | u32 checksum
next     := absolute offset of the NEXT section's u16 prefix; equals file length for the last section
checksum := sum of 32-bit LE words over [section_start, checksum_start), mod 2**32
```

In every corpus file the sections appear in this order:

| Section | Payload | Count |
|---|---|---|
| `Mk2vscInfo` | 10 bytes: `u32 1`, `u16 4`, `"1.33"` (`"1.30"` on System I) | 1 |
| `BareSettingInfo` | the settings schema (scale, offset, default, min, max per setting); byte-identical in every file of one firmware | 1 (2 in one System G download, below) |
| `BareSettingData` | one inverter's configuration | one per inverter (2 on Systems A to E and I, 1 on System F, 3 on G, 6 on H; 1, 3 and 6 in the synthetic files) |

**Observed** on System J, a VRM download made during a firmware update and attached to mk2vsc-70, which the
tests keep as a file the readers must refuse: two complete configurations one after the other, each with its own magic header, `Mk2vscInfo`,
`BareSettingInfo` and `BareSettingData`, and with section pointers counted from the start of its own part (cut at
the second header, both parts parse and every checksum holds). mk2vsc refuses such a file as
`ConcatenatedConfigurations` (docs/ERRORS.md), naming where each configuration starts.

**Observed** on one download of System G, a three-unit system (mk2vsc-70): a second
`BareSettingInfo` after the first block (`Mk2vscInfo, BareSettingInfo, BareSettingData, BareSettingInfo,
BareSettingData, BareSettingData`), from firmware 2623570 where the first is from 2698570. The 192 records of the
two are identical. **Unknown:** which blocks each one describes. +0x22 names one of the two on every block (§3.4),
but with identical records nothing shows whether a block follows the schema it names. mk2vsc reads a file with several schemas when their records are identical, and refuses it as
`ConflictingSchemas` (docs/ERRORS.md) when they differ, so no block is decoded or range-checked against the wrong
schema. tests/test_two_schemas.py builds both cases from a corpus download.

A real header, from `fixtures/system_a/system_a_2026-07-20_download_bare_deviceform_1.rvms`:

```
00000000: 1d00 5645 436f 6e66 6967 2073 6574 7469  ..VEConfig setti
00000010: 6e67 2073 6563 7469 6f6e 2066 696c 650a  ng section file.
00000020: 004d 6b32 7673 6349 6e66 6f3d 0000 0001  .Mk2vscInfo=....
00000030: 0000 0004 0031 2e33 33fa 1758 6c0f 0042  .....1.33..Xl..B
00000040: 6172 6553 6574 7469 6e67 496e 666f f70f  areSettingInfo..
00000050: 0000 0400 0000 58a6 2900 0280 0701 0000  ......X.).......
```

Reading it with the grammar: `1d 00` + 29-byte magic; `0a 00` + `Mk2vscInfo`; `3d 00 00 00` = next section at
0x3d (the `=` that looks like part of the name is the low byte of that pointer); payload
`01 00 00 00 | 04 00 | "1.33"`; checksum `fa 17 58 6c`. Then `0f 00` + `BareSettingInfo`; next `f7 0f 00 00`
= 0xff7, which is where the first `BareSettingData` prefix sits.

The section table of that file as our parser reports it:

| name | start | next | payload bytes | checksum |
|---|---|---|---|---|
| Mk2vscInfo | 0x1f | 0x3d | 10 | 6c5817fa |
| BareSettingInfo | 0x3d | 0xff7 | 4001 | 1ecb0fba |
| BareSettingData | 0xff7 | 0x11db | 459 | 4b7bc06c |
| BareSettingData | 0x11db | 0x13bf (= file length) | 459 | a465c475 |

### 1.1 The checksum

**Observed.** The last four bytes of every section are the 32-bit little-endian word sum of the section
from its length prefix up to those four bytes, modulo 2**32, with a trailing partial word zero-padded on
the high side. This validates on every section of the 125 well-formed corpus files, both parts of the System J
download and the 12 `.vsc` files, with the three deliberately broken files in `fixtures/` as negative controls. `mk2vsc.sections.sum32_le` is the
whole implementation.

Checking aid: read from its length prefix, the first word of a `BareSettingData` section is `0f 00 42 61`
(little-endian 0x6142000F). A sum that starts at the `B` instead must add that word to agree.

The checksum is linear and is not a CRC: between two downloads of an unchanged system, the only body bytes
that move are the save timestamp, and the checksum moves by exactly those byte deltas, in position.

### 1.2 What the checksum is not

**Inferred.** It is an integrity check against corruption in transit, not authentication. Nothing in the
file is signed. The device's rejections that mention a "grid code password" (`mk2vsc-36`) are not about
this field; see `docs/ERRORS.md` and `docs/ASSISTANTS.md`.

## 2. `Mk2vscInfo` and `BareSettingInfo`

**Observed.** `Mk2vscInfo`'s payload is `u32 1`, `u16 4`, `"1.33"` in every corpus file but System I's, which
carries `"1.30"`, including files written by two different VEConfigure/System Configurator builds. It is the version of the GX-side `mk2vsc`
program (see "Names" above). **Observed** on files outside the corpus (10 files, `tools/validate_dir.py`): the
string is `"1.3"`, `"1.30"`, `"1.32"` or `"1.33"`, and the `u16` before it is its length; the container and
the block layout are the same under all four.

**Observed.** `BareSettingInfo`'s payload is byte-identical in every file of one firmware (4001 bytes on Systems A
to D, firmware 2729560; 3970 on System E, 2209 on System I); files of other firmwares carry their own. It is the settings
schema for the firmware, the same record Victron's MK2 protocol returns for `CommandGetSettingInfo`
(document 'Interfacing with VE.Bus products, MK2 Protocol 3.14', section 7.3.8): an 11-byte header (`04 00 00 00` | u32 firmware 2729560 | `02 80 07`; the `02`, byte 8, is the +0x2e byte of every unit block, §3.1), then 192
records of 10 bytes, one per setting ID:

```
record := i16 scale | i16 offset | u16 default | u16 min | u16 max
value   = (raw + offset) / |scale|   when scale < 0      (divisor: -100 for centivolts, -10, -2, -256, -2500)
value   = (raw + offset) * scale     when scale > 0      (unit: 15-minute, 60-minute, 360-minute steps)
```

**Observed:** the records differ by firmware. On the 230 V units of Systems E to H setting 46 has offset +200
where the 120 V units of Systems A to D and I have +100 (tests/test_schema.py), and ranges follow the unit's voltage; mk2vsc decodes each
file with its own offsets (docs/FIELDS.md, "The device's own schema"; mk2vsc-71).

Setting 2 (absorption) reads scale -100, default 5760, min 4800, max 6400. 189 of the 190 bounded settings (0 to 189) in the
corpus lie inside their own range; the flags register's "max" is a settable-bits mask. `mk2vsc.schema`
parses it; docs/FIELDS.md shows each setting's default and range.

**Observed.** The bytes after the records come in three parts (`mk2vsc.schema.tail_parts`, tests/test_schema.py):

| Part | Length | Content | Status |
|---|---|---|---|
| attributes | 276 | bytes 0x00, 0x01, 0x50, 0x80, 0x81 and 0xc0 | Observed; meaning Unknown (Inferred by bolchisb/openveconfig, which reverse-engineered VEConfigure: access-related) |
| length | u16 | the number of bytes after it, to the end of the payload | Observed |
| grid-info table | the length above | 1792 bytes on Systems A to D; empty on System I | Observed; see below |

The table's byte 2 is a format number and byte 3 a count of grid codes; from byte 5 come that many u16 offsets,
each pointing inside the table (Observed). `f5 ff 3e 0f` recurs inside the entries. **Inferred**, after
bolchisb/openveconfig (`pkg/gridcode/checker.go`): each offset is a grid code's entry, whose first byte is the version
of that code's parameter set; setting 191's low byte is the grid code plus that byte on every complete grid block in
the corpus (docs/FIELDS.md 191). **Unknown:** bytes 0, 1 and 4 of the table, the rest of each entry, and what the
attribute bytes mean.

## 3. `BareSettingData`: one inverter's block

Offsets below are relative to the section's **name start** (the `B`), because that is how every note and
change record in this project addressed them. The section proper begins two bytes earlier at the length
prefix, so the section-relative offset is always +2.

The same System A file, first unit block:

```
00000ff8: 0f 0042 6172 6553 6574 7469 6e67 4461 7461  ..BareSettingData
00001008: db11 0000 0300 0000 7b20 1b7a 58a6 2900      next=0x11db  3  unit-const  fw 2729560
00001018: ff01 0158 a629 0006 0008 1900 00fa 1b02      (unknown header bytes)
00001028: 0101 0300 0000 00f4 000b 0048 5132 3431      slot=00 flag=f4 slot=00 ... "HQ0000A0001"
00001038: 3455 3646 564e 0000 0000 0000 0000 0000
00001048: d86b 5e6a 0000 0000 8001 f481 fe4d e015      save ts 0x6a5e6bd8  0x0180  settings[0..]
```

### 3.1 Layout (device form)

| Offset | Size | Content | Status |
|---|---|---|---|
| +0x00 | 15 | `BareSettingData` | Observed |
| +0x0f | u32 | next-section pointer (see grammar) | Observed |
| +0x13 | u32 | value 3 in every block. bolchisb/openveconfig reads it as the section's version (1 to 3 exist; 3 adds +0x1f and +0x20) | Observed; meaning Unknown |
| +0x17 | u32 | per-unit constant: one value per serial, shared with no other, on every device download and GUI export (tests/test_unit_header.py); bytes +0x18..0x19 track the serial's date code (2022-built units → `19`, 2024-built units → `1b`). bolchisb/openveconfig reads it as the unit's VE.Bus long ID | Observed; Inferred: identifies the unit, not its firmware |
| +0x1b | u32 | firmware word: low 24 bits = the seven-digit firmware number (2729560 = "v560" on the corpus); the high byte is 0 on every corpus block (§3.3) | Observed |
| +0x1f | 3 | `ff 01 01` on every block of Systems A to H, `ff 00 01` on System I. bolchisb/openveconfig reads a letter index, the configuration-protocol byte and an identify flag | Observed; meaning Unknown |
| +0x22 | u32 | second firmware word (`firmware_version_2`): its low 24 bits are the firmware of one of the file's `BareSettingInfo` sections on every block; equal to +0x1b on most blocks (below) | Observed |
| +0x26 | u16 | `6`: the number of header bytes that follow it before +0x2e (`4` on the shorter header, below). bolchisb/openveconfig reads it as the length of the device-version bytes | Observed; Inferred (jonrisby, mk2vsc-70): a declared length |
| +0x28 | 6 | e.g. `08 19 00 00 fa 1b`. bolchisb/openveconfig reads device-version bytes, bit 2 of the second marking internal NS protection (grid code 5 rather than 4) | Unknown |
| +0x2e | u8 | `02` on Systems A to E, `2f` on F to H (`03` on System I, at +0x2c): on every block, byte 8 of the file's `BareSettingInfo` header (§2). bolchisb/openveconfig reads the unit's response character | Observed; meaning Unknown |
| +0x2f | u8 | units on the block's phase, on the phase master (`units_per_phase`); `ff` on the other units of the phase | Observed |
| +0x30 | u8 | the same byte as +0x2f | Observed; meaning Unknown |
| +0x31 | u8 | unit mask: one bit per unit in the system, `(1 << units) − 1`: `01`, `03`, `07`, `3f` (`unit_mask`) | Observed |
| +0x32 | 3 | zero | Observed |
| +0x35 | u8 | phase byte: `00` or `86` on the corpus pairs (§3.1.1 for other topologies) | Observed |
| +0x36 | u8 | assistant flag: high nibble `f` = no assistant, `e` = assistant present; low nibble is a phase/role code (`4` with +0x35=`00`, `5` with `86` on the corpus) | Observed |
| +0x37 | u8 | unit index: `00` or `01` | Observed |
| +0x38 | u16 | `11`, the length of the serial that follows | Observed |
| +0x3a | 11 | ASCII inverter serial `HQ...` | Observed |
| +0x45 | 10 | zeros (device form); see §4 for the upload form | Observed |
| +0x4f | u32 | Unix timestamp stamped when the file was generated (each download of unchanged content carries a new value; the GUI stamps its export). Not an acceptance gate: the device accepted older-stamped files with current content | Observed |
| +0x53 | u32 | zero on every device-form block (bolchisb/openveconfig reads +0x4f to +0x56 as one 8-byte timestamp) | Observed |
| +0x57 | u16 | `0x0180` in every block | Observed; Inferred: the settings array's length in bytes (384 = 192 x 2) |
| +0x59 | u16[192] | the settings array; entry *n* is VE.Bus setting ID *n* (see `docs/FIELDS.md`). Entries 190 and 191 are the grid-code / loss-of-mains words (`ff ff ff ff` with no grid code; once one is set, 190 is the loss-of-mains detection and 191 carries a save count and the code plus the version byte of its grid-info entry, §2 and docs/FIELDS.md) | Observed |
| +0x1d9 | var | assistant area (§5) | Observed |
| last 4 | u32 | section checksum (§1.1) | Observed |

bolchisb/openveconfig reads +0x2f to +0x37 as one 9-byte record, the unit's VE.Bus system configuration; the fields we name there
sit inside it.

**Observed.** Slot bytes on Systems A to D: in every file but our early prepared grafts the two blocks differ,
one being (`00`,`00`) and the other (`86`,`01`). The other systems are tabulated in §3.1.1.

**The layout check.** mk2vsc reads a block only when five header facts hold: the word at +0x13 is 3; the header
length at +0x26 is 6, or 4 on the shorter header below; an 11-character serial starting `HQ` sits after its length
where that header length puts it (+0x3a, or two bytes earlier); +0x45 holds ten zero bytes (device form) or the GUI
blob `01 00 08 00 4a 39 81 80 4e 93 d7 0c` (upload form, §4); and `0x0180` sits directly before the settings array.
All five hold on every block in the corpus and in every file from other systems we have read. A block that fails one is refused with
`UnsupportedLayout` (docs/ERRORS.md) before any setting is read. Without the check, a block whose header was two
bytes shorter and carried header word 2 (mk2vsc-70) read as upload form, because its timestamp fell where the blob
test looked, and every reader returned settings from twelve bytes too far on (+0x63 instead of +0x57) while all
checksums held.

**The shorter header.** **Observed** on System I, a format 1.30 download from a pair of Quattros attached to
mk2vsc-70: header word 3, and two bytes fewer than the corpus header between the firmware
words and the unit-count field. Against the corpus header the u16 at +0x2c (`fa 1b` in the dump above) is absent,
and the header length at +0x26 reads 4 instead of 6: it counts exactly the bytes up to +0x2e (+0x2c here) on both
headers. So every field from there on sits two bytes earlier:

| Field | Corpus header | Shorter header |
|---|---|---|
| header length at +0x26 | 6 | 4 |
| units per phase, unit mask | +0x2f, +0x31 | +0x2d, +0x2f |
| phase byte, assistant flag, unit index | +0x35, +0x36, +0x37 | +0x33, +0x34, +0x35 |
| serial length, serial | +0x38, +0x3a | +0x36, +0x38 |
| ten zero bytes (device form) | +0x45 | +0x43 |
| timestamp | +0x4f | +0x4d |
| `0x0180`, settings array | +0x57, +0x59 | +0x55, +0x57 |

On both blocks of that file the settings array at +0x57 scores 136 of 136 scorable settings inside the file's own
schema ranges, and no other offset from +0x53 to +0x63 scores above 110 (`mk2vsc/align.py`,
tests/test_short_header.py); the decoded values fit
the system the contributor describes (120 V output, 60 Hz, an AC input 2 limit). mk2vsc tells the two headers apart
by the header length at +0x26 (`UnitBlock.header_shift`), as jonrisby suggested in mk2vsc-70, and requires the
serial to sit where that length puts it; not by the version string, because other files of format 1.30 carry
the corpus header (docs/QA.md). jonrisby reports headers with header word 2 whose lengths run to five or six bytes
in their own exports; none is in the corpus, and mk2vsc refuses header word 2. **Unknown:** what the two absent bytes hold, and the upload form with this header,
which has not been seen and is refused. The assistant transforms (`mk2vsc assistant`, the graft) take the corpus
header only. The block's flag reads `55`/`54` there, whose high nibble is neither `e` nor `f` (Unknown); its
assistant area is the bare five bytes `00 00 ff 00 10`.

#### 3.1.1 Phase and unit bytes on other topologies

**Observed** on files outside the corpus, run through `tools/validate_dir.py` (counts are files; the aggregate
table is in docs/QA.md):

| topology | +0x35 | +0x37 | flag +0x36 | files (blocks) |
|---|---|---|---|---|
| single unit | `00` | `00` | `f0` without, `e0` with assistant records | 6 (6) |
| two units, parallel, 230 V | `00` on both | `00` and `03` | `e0` on both | 1 (2) |
| three units, one per phase | `00` / `04` / `08` | `00` / `01` / `02` | `e8` / `e9` / `ea` | 2 (6) |
| six units, two per phase | `00` / `04` / `08`, each twice | `00`..`05`; +0x35 = 4 × (+0x37 mod 3) | `e8` / `e9` / `ea` | 1 (6) |
| two units, split phase (corpus) | `00` / `86` | `00` / `01` | `f4` / `f5`, `e4` / `e5` | 89 (178) |


On every one of those 198 blocks the flag's high nibble is `e` on a block that carries assistant records and
`f` on a bare one (`UnitBlock.has_assistant_flag`). The converse does not hold: our own corpus holds `e` blocks
whose area is a failed-install stub, an empty container or empty, and two 2026-06 downloads with a 6-byte
container behind an `f` nibble, so the nibble says the block is configured for an assistant, not that records
are present (`tests/test_topologies.py`). On the 12 three-phase blocks the flag's low nibble is `8 + +0x35 / 4`. **Inferred.** +0x35 encodes the phase the unit serves (`00` L1, `04` L2, `08` L3; `86`
the 180-degree leg of a split-phase pair) and +0x37 is the unit's index in the system; `mk2vsc census` and
`show` print them as `phase L2, unit 1`. The `00`/`03` index pair on the parallel file is one observation and
is not explained.

**Observed** in the corpus on the files contributed in mk2vsc-70 (`tests/test_claims.py`):

| system | topology | +0x35 | +0x37 | flag +0x36 |
|---|---|---|---|---|
| E | two units, two-phase, 230 V | `00` / `04` (120°) or `00` / `08` (240°) | `00` / `01` | `f4` / `f5`, `e4` / `e5` |
| F | single unit | `00` | `00` | `e0` |
| G | three units, one per phase | `00` / `04` / `08` | `00` / `01` / `02` | `e8` / `e9` / `ea` |
| H | six units, two per phase | `00` / `04` / `08`, each twice | `00`..`05`; +0x35 = 4 × (+0x37 mod 3) | `e8` / `e9` / `ea` |
| I | two units, split phase, Quattro, format 1.30 | `00` / `c6` | `00` / `01` | `54` / `55` |

**Observed.** On every device download and GUI export in the corpus (the files of Systems A to I) the flag's low
nibble is `(phases − 1) << 2 | m`, where `phases` is the number of distinct phase bytes in the file and `m` is the
unit index of the master of the block's phase, the lowest +0x37 among the blocks that share its +0x35. So `0`
on a single unit, `4`/`5` on a two-phase or split-phase pair, `8`/`9`/`a` on three-phase systems, and on System
H's six units the second unit on each phase carries its master's number. This reading is O1LER's (mk2vsc-70);
it also gives the `0` seen on the single units and the parallel pair outside the corpus. The 240° file shows the
number is the phase master's, not the L-phase: its L3 unit carries `5`. Our prepared files are excluded: some
known-defective early grafts put both blocks in slot (`00`, 0).

**Observed.** On the same blocks, +0x2f is the number of units on the block's phase on the phase master (the block
whose unit index the flag's low two bits name) and `ff` on the other units of the phase, +0x30 repeats it, and
+0x31 has one bit per unit in the file: `01 01 01` on System F's single unit, `01 01 03` on every pair, `01 01 07`
on System G, and `02 02 3f` on System H's three phase masters with `ff ff 3f` on its other three units
(O1LER's reading, mk2vsc-70; `tests/test_claims.py`). `UnitBlock.units_per_phase` and `unit_mask` read them.

**Observed.** The high nibble is `e` or `f` on every format 1.33 block and `5` on both blocks of the format 1.30
file (System I, bare). **Unknown.** What `5` means and what a 1.30 block with an assistant carries.

**Observed.** `86` is not the only split-phase value: the System I Quattro's second unit carries `c6`. The phase
byte has two parts, as O1LER read it (mk2vsc-70):

* **Angle.** The low nibble is the angle of the unit's phase in 30° steps: `0` L1, `4` 120°, `6` 180° (the split-phase
  leg), `8` 240°. Observed on every block of Systems A to I against each system's topology: 0° and 180° on the
  split-phase pairs (A to D, I), 0°, 120° and 240° on the three-phase systems (G, H), and on System E the 120° or
  240° its files are named after (`tests/test_claims.py`); and on every `.vsc` of System L (`tests/test_vsc.py`).
* **Mode.** Bits 7 and 6 are the phase mode set in System Configurator: none fixed, bit 7 floating, bits 7 and 6
  floating with return to the original phase. Observed on System L, whose `.vms` files name the mode in their header
  byte and whose `.vsc` files carry the matching bits on every unit but L1 (`tests/test_vsc.py`), and on System I,
  whose `c6` file is named "floating with return". The L1 unit carries no mode bits (`00` in every mode).

So `86`, on every split-phase block of Systems A to D, is the floating 180° leg, and a fixed split-phase leg reads `06`.
The two-phase and three-phase systems E, G and H read fixed. `UnitBlock.phase_angle` and `phase_mode` read the two
parts, and `decode` gives them; `mk2vsc` labels `c6` as it does `86`.

The synthetic three-phase fixtures (`fixtures/synthetic/`) carry these byte patterns on cloned corpus blocks,
so the decoding has a test in the repository; they are not evidence for the pattern, the files above are.

**Observed.** Block order is **not** stable. The two blocks of the same system swap file position between
downloads taken minutes apart, and the length in the "B to next B" convention follows the position (484
then 482 bytes) rather than the inverter. A positional byte diff of two consecutive downloads therefore
shows dozens of differences; compared by serial there are exactly six bookkeeping bytes per block
(pointer, timestamp) plus the checksum. `mk2vsc diff` always compares by serial.

### 3.2 The timestamp

**Observed.** The u32 at +0x4f decodes to a plausible UTC time on every device-form block (2026-06 to
2026-11 in our corpus) and the two blocks of one download differ by a few seconds. Two same-hour re-saves
of an unchanged system differ only here (and in the checksum), and three downloads of unchanged content
minutes apart carry three increasing values (`system_b_2026-09-04_download_ess_deviceform_1/2/3`,
tests/test_timestamp_not_a_gate.py): the stamp is the time the file was generated. **Observed.** The
device does not use it as an acceptance gate: on 2026-09-04 System B accepted the three-hour-old `_1`
after `_2` had been taken, and then `system_b_2026-09-04_prepared_ess_deviceform_1` (the `_2` content
stamped 16:00, before a file it had just accepted).
The `mk2vsc-36` rejections of archived files have another cause (docs/ERRORS.md). Build every edit on a
fresh download anyway: it carries the device's current settings and grid-code words.

### 3.3 The firmware word's high byte

**Observed** on one GUI-saved three-unit file outside the corpus (1 of 10 files run through
`tools/validate_dir.py`; none of the 125 readable corpus files): the u32 at +0x1b reads `eb 17 28 c7`, and the schema header's
firmware word (`BareSettingInfo` payload offset 4) carries the same `c7` high byte, on all three blocks. The
copy of the firmware number at +0x22 in the same blocks reads `eb 17 28 00`, and byte +0x2b, `00` on every
other file, reads `c7`. The low 24 bits are 2627563, a seven-digit number in the same family as the 2627560
of another file from the same product class.

**Inferred** (1 file). Bits 24..31 of the firmware word are not part of the firmware number: a seven-digit
number is below 2^24 (9,999,999 < 16,777,216), so no firmware number ever needs them. `UnitBlock.firmware_version`
and `schema.firmware_of_schema` return the low 24 bits; `firmware_word` and `firmware_word_high_byte` expose the
rest, and `census` / `show` append `(word high byte 0xc7)` when it is set. The writer does not touch the word.
On the corpus nothing changes (the high byte is 0 on every corpus block; tests/test_claims.py asserts it on
Systems A to D). **Unknown.** What the byte
means; whether it is the "firmware subversion number" that the GX-side `mk2vsc -L` prints (venus-platform
parses that line); whether a device accepts the file as saved. The same file also has setting 85 at 0xffff,
above its schema maximum of 65534, which `census` lists as out of range on the alignment line: that is a value
outside its range at the expected offset, not a shifted array, and is independent of the firmware word.

**Observed** on 4 of the 10 outside files (single units on old-microcontroller firmware, 19xx/20xx numbers):
the block's firmware number and the schema header's firmware number differ (block 20xx552, schema 27xx552;
block 19xx508, schema 26xx508).

### 3.4 The second firmware word

**Observed** on every block of Systems A to I and of both parts of System J (`tests/test_claims.py`): the low 24
bits of the u32 at +0x22 are the firmware number of one of the file's `BareSettingInfo` sections. The word at
+0x1b is not, on three files:

| file | +0x1b | +0x22 | `BareSettingInfo` |
|---|---|---|---|
| System I, format 1.30 Quattro pair, both blocks | 2053459 | 2753459 | 2753459 |
| System J, first part (before the firmware update) | 1971508 | 2671508 | 2671508 |
| System G, three-phase: first and third block / second block | 2623570 / 2623570 | 2698570 / 2623570 | 2698570, then 2623570 |

On every other block the two words are equal. **Inferred** (O1LER, mk2vsc-70): +0x22 is the firmware the unit runs
and +0x1b can carry an older type code (2053 and 2753 being the old- and new-processor numbers of one Quattro
model), which fits the outside files above. **Unknown.** Whether, on a file with two schemas whose records
differed, each block follows the schema its +0x22 names: on System G the two schemas' records are identical, and
mk2vsc refuses a file whose schemas differ (`ConflictingSchemas`). `UnitBlock.firmware_version` stays the +0x1b
number; `census` and `show` add `(+0x22: …)` where the second word differs.

## 4. Device form and upload form

**Observed.** Files come in two forms.

* **Device form**: what VRM's Remote VEConfigure *download* produces. Bytes +0x45..+0x4e are ten zeros.
* **Upload form**: what VEConfigure / VE.Bus System Configurator *writes* for upload. The ten zeros are
  replaced by a 16-byte blob followed by four zeros, so everything after +0x45 shifts by +10: the save
  timestamp sits at +0x59 and the settings array starts at +0x63.

```
device : ... serial ... | 00×10                                   | ts(4) | 00×4 | 80 01 | settings
upload : ... serial ... | 01 00 08 00 4a 39 81 80 4e 93 d7 0c ts'(4) | 00×4 | ts(4) | 00×4 | 80 01 | settings
```

The 12 leading blob bytes are identical on every upload-form block in the corpus, the 32 GUI exports of Systems C,
E and F included (tests/test_claims.py). The trailing u32 `ts'` is another Unix timestamp; in the System C export
of 2026-07-21 and both System F exports it is later than the block stamps (by minutes and by nearly two hours), so
we read it as the export time. In System C's 2026-07-13 export it differs between blocks and does not read as a
time near the save; **Unknown** why.

**Observed.** The GUI also writes assistant records in a compact form (the 1152-byte device record is a
1102-byte record in the export; 704 becomes 670) and a shorter trailer; the device stores the padded form.
When VRM adopts an upload-form file and the device is next downloaded, the result is device form again,
so the blob never survives a round trip.

**Observed.** The two forms otherwise agree on every setting: `mk2vsc diff` of a GUI export against the
subsequent device download reports no setting differences.

Detection: `UnitBlock.is_upload_form` is true when any of the ten bytes at +0x45 is non-zero. The writer
refuses upload-form input because the only files we have ever uploaded after editing were device
downloads, and because a file that carries the blob is a GUI artifact, not a statement of device state.

**Unknown.** What the 12 constant bytes mean, and whether the blob is required for the device to run an
assistant *install* procedure (see `docs/ASSISTANTS.md`).

## 5. The assistant area

**Observed.** After the 192 settings the block continues with one record and a tail:

```
area   := len(2) | body[len] | tail
```

The four bytes before `len` are settings 190 and 191, the grid-code / loss-of-mains words (0xffff = not
applicable; 0xfff5 or 0xfff6 and the code with a save count once a grid code has been applied; see docs/FIELDS.md). They are
settings, not part of the record.

Every block of Systems A to D fits one of these shapes (settings 190/191 shown first for orientation). The
records of the other systems are in docs/ASSISTANTS.md 2; System I's bare blocks end `ff 00 10`, the 4096 budget.

| Shape | Bytes | Where seen |
|---|---|---|
| bare | `ff ff ff ff` \| `00 00` + `ff 00 0b` | every well-formed block without an assistant and without a grid code |
| bare, grid code removed | `f5 ff 00 00`, `f5 ff 00 ff` or `ff ff 00 00` \| `00 00` + `ff 00 0b` | bare blocks on which a grid code was once applied: some words stay (residual) |
| 6-byte container | `ff ff ff ff` \| `06 00` + `a7 fe 00 00 57 01` + `ff fa 0a` | two files written by an older tool build (see docs/FIXTURES.md) |
| stub | `ff ff ff ff` \| `40 00` + `a7 fe 00 00 57 01` + 56 × `ff` + `c0 0a`, then `ff 40 0a` | what VEConfigure wrote on both inverters after accepting a transplanted assistant and discarding it |
| GUI-installed ESS | `f5 ff` + a word with low byte 1 and high byte 0 to 3 (settings 190/191) \| `c0 02` + 704-byte body, or `80 04` + 1152-byte body, then a 72-byte tail | every working ESS install (one record per inverter; the pair holds one of each). On Systems A to D settings 128 and 191 read 0x0001 to 0x0301 (grid code 1, a per-inverter save count), equal to each other on every GUI-authored block |

**Observed.** On bare, container and stub blocks the tail is `ff` + u16, and that u16 plus the body length
is 2816 on every block of Systems A to H and 4096 on both blocks of the System I Quattro. **Inferred.** The u16 is a remaining-space counter over an
assistant budget that depends on the model (2816 bytes on MultiPlus and MultiPlus-II, 4096 on this Quattro).

**Observed.** On device-form ESS blocks of Systems A to G the 72-byte tail is `ff` padding followed by
`0e 00 <u16 assistant id> 15 00 <4 bytes> ff 00 00`. The 4 bytes are a checksum over the record body without its
0xff padding and the trailer (docs/ASSISTANTS.md 1, `assistants.program_checksum`). Blocks that carry the same body
carry the same 4 bytes: `20 51 b8 4d` after every 1152-byte record and `76 c4 e8 db` after every 704-byte record of
Systems A to D, in the GUI export too. The upload form carries the same 10 bytes from `0e 00` through the checksum,
then `00 00 00`. **Inferred.** The u16 is the assistant id the GX reports (docs/ASSISTANTS.md 2). **Unknown.** The
closing `ff 00 00` / `00 00 00`.

**Observed.** The 1152-byte body is byte-identical across Systems A to D, and so is the 704-byte body. Other systems carry other lengths and bodies
(docs/ASSISTANTS.md 2).
**Inferred.** The assistant payload is a program template chosen by VEConfigure for the installation type and
its version, not something compiled per unit.
**Unknown.** The body's encoding. It has the statistics of code (entropy about 6.2 bits/byte, recurring
2-3 byte patterns) and contains recognisable parameter values (48.00 V, 10 %). `mk2vsc` reports the records;
it does not author record bodies; it removes records and reinstalls the system's own earlier ones (`docs/ASSISTANTS.md` section 8).

## 6. The `.vsc` and `.vms` files

VEConfigure's File, Save writes a `.vsc`. VE.Bus System Configurator writes a `.vms` for the system and a `.vsc`
for each unit. Neither is a VRM download, and mk2vsc never writes either. `mk2vsc show`, `validate` and `census`
read them (`mk2vsc/vsc.py`). Every other command, and the writer, refuse a `.vsc` by name (`SavedSettingsFile`,
docs/ERRORS.md). The layouts are O1LER's (mk2vsc-70). The evidence is the 18 files of Systems K and L
(docs/FIXTURES.md), and tests/test_vsc.py asserts every Observed line below.

### 6.1 `.vsc`

**Observed.** The `.rvms` container and checksums, with three sections: `Mk2vscInfo` (format `1.33` on System K,
`1.12` on System L), `BareSettingDataInfo` and `DatafileSection`. There is no serial and no `BareSettingData`
block.

| `BareSettingDataInfo` payload | Content | Status |
|---|---|---|
| +0x00 | u32 `2` | Observed |
| +0x04 | u32 firmware: 2661556 on System K, 0 on the demo units of System L | Observed |
| +0x14 (1.33), +0x10 (1.12) | header group, 9 bytes, as at +0x2f in a download (§3.1): units per phase twice, unit mask, three zero bytes, phase byte, flag, unit index | Observed; on System L the same bytes as the unit's `.vms` record (§6.2) |
| after the group | the rest of the header and the assistant area | Unknown |
| end − 2304 | schema: 192 ten-byte records, as in `BareSettingInfo` | Observed: scale and offset equal System A's on 190 of the 192 records. The exceptions are 46, whose offset differs as on other 230 V units (mk2vsc-71), and 85 |
| end − 384 | settings array, u16[192] | Observed: of every offset in the section, the one whose values best fit the file's own schema. 138/138 settings fit on System K and 136/138 on System L (74 and 85 fall outside), against 113 at the next-best offset |

The flag's low nibble follows §3.1.1, `(phases − 1) << 2 | unit index`, and its high nibble is `f` in every `.vsc`.

The `DatafileSection` payload is u32 `1`, u32 firmware, records of u16 key and f64 value, then u32 `9`,
`VEDatafile` and one check byte.

* **Observed:** the check byte makes the bytes after the leading u32 sum to 0 mod 256 in every file VEConfigure
  wrote.
* **Observed:** a key below 0x8000 is a setting id. Its value is the setting decoded with the file's own schema,
  times a factor fixed per setting. The factor is the same in every file VEConfigure wrote, although the 12 V unit
  and the demo units hold different raw values for 39 of those settings. It is 1 for 80 settings. Among them are 7
  to 9, which come out in minutes (raw × 15, × 360 and × 60), 62, the period in ms, and 72, (raw + 1)/256. It is
  1680 for the twelve voltage settings of these 12 V units, 60 for 23 settings (19 to 27, 31 to 35, 38 to 42, 53,
  55, 67 and 69), 6 for charge current, 10 for setting 6, 2300 for six current settings (16, 28, 50 to 52 and 56),
  and one value each for settings 12 (11445), 45 (26.714...), 47 (53) and 87 (-1000). A setting that decodes to 0
  gives no factor (8 of the 135 below 190).
* **Observed:** for setting 87 the factor, -1000, gives -raw / 12.8, the mV/°C that O1LER read on VEConfigure's
  screen (829 = -64.8). For settings 50 and 51 the factor is 2300 on System K too, whose setting 5 reads 231 V, so
  the copy does not scale them by the output voltage (`tests/test_vsc.py`).
* **Unknown:** what the other factors above 1 mean (O1LER reads 1680 as VEConfigure's unit for volts: 14.00 V is
  23520), and the keys from 0x8000 (35 on System K, 38 on System L; O1LER infers checkbox and selector states).

**What the contributor's A/B test shows, and what it does not.** O1LER changed setting 4 in the settings array of
a saved file (31 → 25, `test_a`). Separately, they changed key 4 in its `DatafileSection` (186 → 120, `test_b`).
They fixed each section checksum and report that VEConfigure showed 25 A for `test_a` and 31 A for `test_b`. The
tests confirm that each file differs from the saved one only at those bytes and that section's checksum. `test_b`
leaves the `DatafileSection` check byte as it was, so its result cannot tell "VEConfigure ignores this section"
from "VEConfigure rejected the section as corrupt and used the settings array". We have not run VEConfigure on any
of these files. mk2vsc does not edit `.vsc` files, so neither reading changes what it does.

### 6.2 `.vms`

**Observed.** A `.vms` is not a section file. It is a 14-byte header, one 54-byte record per unit, then u32 `4`,
`VE.Bus configuration file` and one check byte, which makes all the bytes sum to 0 mod 256.

| Offset | Content | Status |
|---|---|---|
| header +0x01 | phase mode of L2 and L3: `00` fixed, `01` floating, `02` floating with return to the original phase | Observed: matches the contributor's file names, and the mode bits (6–7) of the phase byte in the non-L1 units' `.vsc` |
| header, other bytes | `02` or `04` at +0x00 on the split- and three-phase files, constants, and a word that changes with the mode | Unknown |
| record +0x00 | u32 unit id; the name at +0x1e (u8 length 9) is `$` and the id in hex | Observed |
| record +0x09 | the header group, as in the `.vsc` | Observed: equal to the unit's `.vsc` header group, matched by unit index. Two differences: the flag's high nibble is `e` here and `f` in the `.vsc`, and on the split-phase floating sets the phase byte stays `06` here while the `.vsc` carries `86` or `c6` |
| other record bytes | | Unknown |

A `.vms` saved before the units were linked (`split_unconfigured`) lists both units at L1 with unit index 0.

## 7. Observed / Inferred / Unknown, collected

**Observed** (asserted by tests on every good fixture)

* section grammar, pointer chain contiguous and ending at EOF, every checksum a plain word sum
* `BareSettingInfo` constant per firmware; `Mk2vscInfo` `"1.33"` on every file but System I's (`"1.30"`)
* after the schema records: 276 attribute bytes, a u16 counting the bytes after it, then the grid-info table to the
  end of the payload; the table's u16 offsets, as many as its count byte, all point inside it (§2)
* serial at +0x3a (+0x38 on the shorter header), a seven-digit firmware number at +0x1b, `3` at +0x13, `0x0180`
  directly before the settings; firmware 2729560 with bits 24..31 clear on every block of Systems A to D
* `ff 01 01` or `ff 00 01` at +0x1f; +0x17 one value per unit on every download and export; the byte after the
  device-version bytes equal to byte 8 of the `BareSettingInfo` header; +0x53 zero on device-form blocks
  (tests/test_unit_header.py)
* assistant flag: low nibble `(phases − 1) << 2 | phase master's unit index` on every device download and GUI
  export; high nibble `e`/`f` on format 1.33, `5` on the one 1.30 file; {f4, f5, e4, e5} on Systems A to D
* a one-block file is the byte prefix of the two-block file up to the second block: the first block's pointer
  already equals its own end (tests/test_short_files.py, fixtures/synthetic/)
* upload-form shift of exactly 10 bytes; setting 5 lies inside its schema range on every block under the
  shifted or unshifted offset (120 V on Systems A to D and I, 230 V on E to H), which is how the shift was pinned
* save timestamp plausible on every device-form block
* assistant area shapes as tabulated; free + body = 2816 on non-ESS blocks (4096 on the Quattro); one record per
  block on every ESS download, 704/1152 only on Systems A to D
* block order not stable; content identical by serial
* with a grid code set, on every device download and GUI export but those of our byte-grafted installs: 128 and 191
  carry the same counter, 128's low byte is the code, and 191's low byte is the code plus the first byte of the
  code's grid-info entry (§2; tests/test_gridcode_words.py)
* the `.vsc` and `.vms` layouts of §6, on the 18 files of Systems K and L

**Observed on files outside the corpus** (10 files: 6 single-unit, 1 parallel pair, 3 three-phase, two of three units and one of six; four firmware
families; format 1.30 to 1.33; `tools/validate_dir.py`, aggregate table in docs/QA.md)

* the same container, checksum, 192-record schema and block layout on every file; every checksum validates and
  every file round-trips byte for byte
* phase and unit bytes and flag nibbles as tabulated in §3.1.1
* the firmware word's high byte set on one file (§3.3); block and schema firmware numbers differing on four

**Inferred**

* +0x17 identifies the unit (its bytes track the serial's date code; firmware is elsewhere); bolchisb/openveconfig
  reads it as the VE.Bus long ID
* +0x35 is the phase served and +0x37 the unit index (§3.1.1); the firmware number is the low 24 bits of the
  word at +0x1b (§3.3, one file)
* the +0x4f stamp is the file-generation time and not an acceptance gate (tests/test_timestamp_not_a_gate.py)
* the trailer u16 is a free-space counter over a per-model budget (2816 bytes; 4096 on the Quattro)
* the assistant body is a template per installation type and version

**Unknown**

* the 276 attribute bytes after the schema records in `BareSettingInfo`, and the grid-info table beyond the
  version byte of each entry
* what +0x13, +0x1f to +0x21, +0x28 to +0x2d and +0x2e mean; §3.1 gives bolchisb/openveconfig's readings
* the 12 constant blob bytes of the upload form and whether they gate an install
* the ESS record body encoding and the 13-byte ESS trailer
* settings 129..189, the grid code's parameter block (0xffff unless a named standard is selected, docs/FIELDS.md): what each word means
* the `00`/`03` unit index pair on the one parallel file; the flag's high nibble `5` on format 1.30 (§3.1.1)
* the firmware word's high byte (§3.3): meaning, and whether a device accepts a file that carries it
* schema lengths on firmware outside the families seen: every file so far carries the 192-record schema (`BareSettingInfo` payload 2209 bytes on System I to 4001; the bytes after the records vary in length); a shorter payload is refused as `SectionTooShort` (docs/ERRORS.md). talas9/rvsc-tools reads its 4562-byte single-unit file from a MultiPlus 24/1200 on firmware 2667558 by searching the `BareSettingInfo` header length and treating that section as a master table of which `BareSettingData` covers a window (its rvsc.py `find_alignment`, FORMAT.md section 2); we have not seen that file
* Quattro files (a second AC input): what setting 49 does on them. It reads 130 on both System I blocks and 0 on
  every other block (tests/test_claims.py); one file outside the corpus populates it on a single unit
* whether the GX checks the section checksum before writing (untested on hardware by anyone we know of)
* in a `.vsc`: the header after the group, the assistant area, the `DatafileSection` factors and its keys from
  0x8000, and whether VEConfigure reads or checks that section; in a `.vms`: the bytes §6.2 marks Unknown

If you hold a file outside our envelope, `mk2vsc validate` and `mk2vsc census` on it are the most useful
contributions you can make; see `CONTRIBUTING.md` and docs/donate.md.
