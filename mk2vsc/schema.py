"""
The device's own settings schema, read from the ``BareSettingInfo`` section.

``BareSettingInfo`` (4001 bytes on Systems A to D, identical in every file of one firmware) starts with an 11-byte header
(``04 00 00 00`` | u32 firmware version | ``02 80 07``) followed by one 10-byte record per setting::

    record := i16 scale | i16 offset | u16 default | u16 min | u16 max

192 records (settings 0 to 191; 190 and 191 carry only a default).  The engineering value of a raw
u16 is::

    value = (raw + offset) / |scale|     if scale < 0      (divisor)
    value = (raw + offset) * scale       if scale > 0      (multiplier, e.g. 15-minute units)
    value = raw                          if scale == 0     (unused setting)

Checks that hold on every corpus block: absorption/float (scale -100, 48.00 to 64.00 V, defaults 57.60
and 55.20), charge current (0 to 35 A on this model), output voltage (95 to 128 V), AC input limit
(scale -10, 1.0 to 100.0 A), charge efficiency (scale -256, offset +1: 255 -> 1.000), SoC fields
(scale -2), the Virtual Switch durations (offset -1, seconds or minutes), output frequency as a period
(setting 62: 41667/2500 ms = 16.667 ms = 60 Hz, range 45 to 65 Hz), and the flags register whose "max"
is the mask of settable bits.  189 of the 190 bounded settings (0 to 189) in the corpus fall inside their own [min, max]; the
exception is that flags mask.

The bytes after the records come in three parts (``tail_parts``; docs/FORMAT.md section 2, issue #6): 276 attribute
bytes, not decoded; a u16 that counts the bytes after it; and a grid-info table that runs to the end of the payload
(1792 bytes on Systems A to D, empty on System I).  The table starts with a format byte at 2 and a grid-code count at
3, then one u16 offset per grid code, each pointing at that code's entry inside the table.

``HEADER_LEN``, ``RECORD_LEN`` and ``N_RECORDS`` are the values Observed on the corpus firmware (2729560) and
on every file run through tools/validate_dir.py (10 files, four firmware families, format 1.30 to 1.33; the
payload after the records varies, 2209 to 4001 bytes in total, 2209 on System I).  A payload shorter than they imply is refused
as ``SectionTooShort`` with the observed length and the record count it would hold.  Evidence that some file
may differ: talas9/rvsc-tools (MIT) reads its reference file, a 4562-byte single-unit save from a MultiPlus
24/1200 on firmware 2667558 with VEConfigure 1.33, by searching the ``BareSettingInfo`` header length
(``info_header_search_range``) and treating ``BareSettingInfo`` as a master table of which ``BareSettingData``
covers a window (its rvsc.py, ``find_alignment``; its FORMAT.md section 2).  We have not seen that file
(issues #16 other firmware, #36 schema signature per firmware; docs/donate.md).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .sections import RvmsFile, SECTION_INFO, SectionTooShort, ConflictingSchemas

HEADER_LEN = 11
RECORD_LEN = 10
N_RECORDS = 192
SCHEMA_LEN = HEADER_LEN + N_RECORDS * RECORD_LEN     # 1931: the payload length the 192-record schema needs
ATTRIBUTES_LEN = 276      # the attribute bytes between the records and the grid-info table's length (issue #6)
GRID_TABLE_FORMAT, GRID_TABLE_COUNT, GRID_TABLE_OFFSETS = 2, 3, 5    # table bytes: format, grid codes, first offset


@dataclass(frozen=True)
class SettingInfo:
    id: int
    scale: int      # signed: <0 divisor, >0 multiplier, 0 unused
    offset: int     # signed, added to the raw value before scaling
    default: int
    min: int
    max: int

    def decode(self, raw: int) -> float:
        if self.scale < 0:
            return (raw + self.offset) / -self.scale
        if self.scale > 0:
            return (raw + self.offset) * self.scale
        return raw

    def encode(self, value: float) -> int:
        if self.scale < 0:
            raw = round(value * -self.scale) - self.offset
        elif self.scale > 0:
            raw = round(value / self.scale) - self.offset
        else:
            raw = int(value)
        return int(raw)

    def in_range(self, raw: int) -> bool:
        return self.min <= raw <= self.max

    @property
    def unused(self) -> bool:
        return self.scale == 0 and self.max == 0


def check_payload(info_payload: bytes) -> None:
    """Raise ``SectionTooShort`` unless the payload holds the 11-byte header and 192 records."""
    if len(info_payload) < SCHEMA_LEN:
        implied = max(0, (len(info_payload) - HEADER_LEN) // RECORD_LEN)
        raise SectionTooShort(SECTION_INFO.decode(), len(info_payload), SCHEMA_LEN,
                              f"room for {implied} whole {RECORD_LEN}-byte records after the {HEADER_LEN}-byte header; "
                              f"the schema mk2vsc reads has {N_RECORDS}")


def parse_schema(info_payload: bytes) -> List[SettingInfo]:
    check_payload(info_payload)
    out = []
    for n in range(N_RECORDS):
        o = HEADER_LEN + RECORD_LEN * n
        scale, offset, dflt, mn, mx = struct.unpack_from("<hhHHH", info_payload, o)
        out.append(SettingInfo(n, scale, offset, dflt, mn, mx))
    return out


def tail_parts(info_payload: bytes) -> Optional[Tuple[bytes, bytes]]:
    """The bytes after the 192 records, as ``(attributes, grid_table)``.

    Observed on every corpus section: 276 attribute bytes, then a u16 equal to the number of bytes after it, then
    the grid-info table, which runs to the end of the payload.  None when a payload does not have that shape, so
    nothing is read from a guessed boundary.  Reading the settings never needs it.
    """
    tail = info_payload[SCHEMA_LEN:]
    at = ATTRIBUTES_LEN
    if len(info_payload) < SCHEMA_LEN or len(tail) < at + 2 or struct.unpack_from("<H", tail, at)[0] != len(tail) - at - 2:
        return None
    return tail[:at], tail[at + 2:]


def grid_table_offsets(grid_table: bytes) -> List[int]:
    """The u16 offset of each grid code's entry, from byte 5 on; as many as the count at byte 3.  Empty for an
    empty table or one too short for its own count."""
    if len(grid_table) < GRID_TABLE_OFFSETS:
        return []
    n = grid_table[GRID_TABLE_COUNT]
    if len(grid_table) < GRID_TABLE_OFFSETS + 2 * n:
        return []
    return list(struct.unpack_from("<%dH" % n, grid_table, GRID_TABLE_OFFSETS))


def grid_version(grid_table: bytes, code: int) -> Optional[int]:
    """The first byte of grid code ``code``'s entry in a grid-info table, or None when the table has no entry for
    it (an empty or short table, format 0, a code beyond the count, an offset outside the table).

    Setting 191's low byte is the grid code plus this byte on every complete grid block in the corpus
    (tests/test_gridcode_words.py, docs/FIELDS.md 191).  Reading it as the version of the code's parameter set is
    bolchisb/openveconfig's (``ParamSetVersion``, pkg/gridcode/checker.go), reverse-engineered from VEConfigure.
    """
    offsets = grid_table_offsets(grid_table)
    if not offsets or grid_table[GRID_TABLE_FORMAT] < 1 or not 0 <= code < len(offsets):
        return None
    off = offsets[code]
    return grid_table[off] if off < len(grid_table) else None


def grid_table_of(f: RvmsFile, u) -> Optional[bytes]:
    """The grid-info table a unit block reads: that of the ``BareSettingInfo`` whose firmware is the block's second
    firmware word (+0x22 names one of the file's schemas on every block, docs/FORMAT.md 3.4), else the first.
    None when the file has no schema or its tail does not split (``tail_parts``)."""
    payloads = schema_payloads(f)
    if not payloads:
        return None
    p = next((p for p in payloads if firmware_of_schema(p) == u.firmware_version_2), payloads[0])
    parts = tail_parts(p)
    return parts[1] if parts else None


def schema_payloads(f: RvmsFile) -> List[bytes]:
    """The payload of every ``BareSettingInfo`` section, in file order.  One in every file from Systems A to D;
    a file from another system carries two (mk2vsc-72)."""
    return [s.payload for s in f.sections if s.name == SECTION_INFO]


def schema_of(f: RvmsFile) -> List[SettingInfo]:
    """The file's schema.  ``KeyError`` when there is no ``BareSettingInfo``; ``ConflictingSchemas`` when there
    are several and their records differ.  Several with identical records read as one (the records are what
    decoding and range checks use; the firmware number in each header may differ)."""
    payloads = schema_payloads(f)
    if not payloads:
        raise KeyError(SECTION_INFO)
    schemas = [parse_schema(p) for p in payloads]
    first = schemas[0]
    differ = sorted({r.id for other in schemas[1:] for r, q in zip(first, other) if r != q})
    if differ:
        raise ConflictingSchemas(tuple(firmware_of_schema(p) for p in payloads), tuple(differ))
    return first



def firmware_word_of_schema(info_payload: bytes) -> int:
    """The u32 at header offset 4 as stored."""
    return struct.unpack_from("<I", info_payload, 4)[0]


def firmware_of_schema(info_payload: bytes) -> int:
    """The seven-digit firmware number in the schema header: the low 24 bits of the word (``units.FIRMWARE_MASK``).
    The high byte is 0 on every corpus file; one GUI-saved file outside the corpus carries 0xc7 there and in
    every block's firmware word (docs/FORMAT.md 3.3)."""
    return firmware_word_of_schema(info_payload) & 0xFFFFFF


NOMINALS = (12, 24, 48)


def nominal_voltage(schema: List[SettingInfo]) -> int:
    """The system's nominal battery voltage, read from the file's own schema.

    The absorption record's minimum is the nominal voltage on every Victron model we know of (48.00 V
    on the 48 V MultiPlus in the corpus; 24.00 V on talas9's 24 V unit).  Returns 12, 24 or 48, or raises
    ``ValueError`` when the minimum is not within 10 % of one of those, so a caller never scales a bound
    by a guess.  Observed on the corpus: 48 on every file.  Inferred: 24 and 12 from the schema convention.
    """
    from .fields import BY_NAME
    r = schema[BY_NAME["absorption_V"].id]
    if r.scale == 0:
        raise ValueError("schema record 2 (absorption) is unused; cannot infer the nominal voltage")
    v = r.decode(r.min)
    for nom in NOMINALS:
        if abs(v - nom) <= nom * 0.10:
            return nom
    raise ValueError(f"absorption minimum {v:g} V is not near a Victron nominal (12/24/48 V); cannot infer the nominal voltage")
