# Acknowledgements

mk2vsc stands on work other people published first. This page says exactly what came from where, so
that credit lands in the right place and so that a reader can go to the source. Licence text for
imported material is in NOTICE.md.

## talas9/rvsc-tools
https://github.com/talas9/rvsc-tools (MIT, Mohammed Talas, July 2026)

- The VEConfigure identifier for every setting index (`EPROM_*`), extracted from the VEConfig.exe symbol
  table: `mk2vsc.fields.EPROM_NAMES`, the "VEConfigure identifier" column in docs/FIELDS.md. It renamed
  several of our settings correctly (73 is a current limit, 70 is the ignore-AC SoC threshold).
- The VEConfigure tab / group / field placement of every setting and flag bit the GUI shows, and the
  option text of the enum settings: `mk2vsc/ui.py`, `mk2vsc fields --by-tab`, the "In VEConfigure"
  column in docs/FIELDS.md.
- The idea of scoring the settings-array offset against the file's own schema ranges (their alignment
  search): `mk2vsc/align.py`, the alignment line in `show`, `census` and `check`.
- The "at the floor or ceiling of its range" warning on charger setpoints: `mk2vsc/limits.py`.
- The case-study format: a blind prediction from the file, confirmed by the vendor tool; the way
  docs/HISTORY.md reports the 2026-09-04 cycle follows it.

## xcellsior/ve-bus-programming
https://github.com/xcellsior/ve-bus-programming

- The public account of VE.Bus setting IDs and the MK2/MK3 wire protocol that let us read our settings
  array as VE.Bus setting IDs in the first place (docs/FIELDS.md, "How the mapping was found").
- The Setting 0 and Setting 1 flag-bit maps confirmed by toggle-and-diff; the UPS-function and
  Dynamic-current-limiter placements in `mk2vsc/ui.py` cite them.
- The bench table for settings 128, 190 and 191 that identified the bytes we had read as an
  assistant-record "marker" and "subtype" as grid-code words (mk2vsc 0.8.0).
- The sweep-and-diff method (change one thing in VEConfigure, diff) that is our standard for naming a
  flag bit.

## bolchisb/openveconfig
https://github.com/bolchisb/openveconfig (MIT, October 2026)

It reverse-engineered VEConfigure; we cite its readings and test what our files can show (issues #95 to #97):

- The split of the bytes after `BareSettingInfo`'s records into attributes, a length and a grid-info table, and
  the table's format, count and offsets: `schema.tail_parts`, docs/FORMAT.md 2 (issue #6).
- Setting 191's low byte as the grid code plus the version byte of its grid-info entry, and VEConfigure writing 191
  last: `schema.grid_version`, `assistants.grid_code_words`, the grid-code check in `validate` and `check`
  (docs/FIELDS.md 191, docs/SAFETY.md).
- Names for the unit-block header from +0x13 to +0x37 (section version, VE.Bus long ID, device-version bytes,
  response character, system record), cited beside each row of docs/FORMAT.md 3.1 (tests/test_unit_header.py).

## tomjnixon/mk2.py
https://github.com/tomjnixon/mk2.py

- Independent naming of setting 70 as the Virtual Switch SoC limit, corroborating our correction. No
  code was imported (their licence is GPL-3; nothing here derives from it).

## Contributors

- **O1LER** (mk2vsc-70): 56 files from systems other than ours (single-unit, two-phase, three-phase and six-unit
  MultiPlus-II systems, a Quattro on format 1.30, a firmware-update download, `.vsc` and `.vms` files), with a
  write-up of what they show. They found the 230 V schema record for setting 46 (mk2vsc-71), the file with two
  schemas (mk2vsc-72), the firmware-update download that holds two configurations
  (`ConcatenatedConfigurations`) and the block header two bytes shorter on format 1.30 (`UnitBlock.header_shift`). Their
  37 `.rvms` and `.rvsc` files are the corpus's Systems E to J, and their `.vsc` and `.vms` files are Systems K
  and L, which `mk2vsc show` reads from their layouts (docs/FIXTURES.md, docs/FORMAT.md 6).
- **jonrisby** (mk2vsc-70): reported that a block whose header is two bytes shorter (header word 2) was read twelve
  bytes too far on, returning wrong settings with valid checksums, with a reproduction on a synthetic fixture.
  The header layout check (`units.UnitBlock`, `UnsupportedLayout`, docs/FORMAT.md 3.1) is the fix. They also
  suggested placing the header's fields by its declared lengths: the header length at +0x26 now tells the
  shorter header from the corpus one.

## Victron Energy
- "Interfacing with VE.Bus products, MK2 Protocol 3.14": the names of settings 0 to 65 and of the flag
  bits, and the definition of `CommandGetSettingInfo` that our `BareSettingInfo` schema matches.
- The ESS design and installation manual, the parallel and three-phase manual, the DVCC chapter and the
  Virtual Switch lesson, cited throughout docs/. Trademarks and non-affiliation: NOTICE.md.

## Neighbouring projects we learned from
No code or data from these is in mk2vsc; they shaped how we think about writes, verification and
rollout, and readers of this project may want them: lubosstrejcek/victron-vrm-mcp (confirm-gated
writes, offline and live test tracks), martinthebrain/venus-ess-winter-soc-service (shadow mode,
decisions that list their inhibit causes), Zepheus/multiplus_ess_controller (per-event verification,
staged rollout with a watchdog), byPARSE/victron-tools-under-linux (VEConfigure under Wine).

If you recognise your work here and the credit is wrong or missing, open an issue and it will be fixed.
