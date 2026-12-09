"""
Read-only reader for the two files VEConfigure's tools write besides VRM downloads (docs/FORMAT.md 6):

* ``.vsc``: VEConfigure's "Save settings" file.  One unit, in the ``.rvms`` container.
* ``.vms``: VE.Bus System Configurator's system file.  The system's layout, one record per unit, no settings.

mk2vsc never writes either file: ``RvmsFile.parse`` refuses a ``.vsc`` by name (``SavedSettingsFile``), so the
writer and every ``.rvms`` reader do too.  The layouts below are O1LER's (mk2vsc-70).  What is read, and the check
behind each part, on the 18 files of Systems K and L (tests/test_vsc.py)::

    .vsc  Mk2vscInfo | BareSettingDataInfo | DatafileSection      the .rvms container and section checksums

    BareSettingDataInfo payload
      +0x00          u32 2
      +0x04          u32 firmware (0 on System Configurator demo units)
      +0x14 / +0x10  header group, format 1.33 / 1.12 (9 bytes): units per phase twice, unit mask, 3 zero bytes,
                     phase byte, flag, unit index; on System L equal to the unit's .vms record, apart from the
                     flag's high nibble and, on one set, the phase-mode bits
      end - 2304     schema: 192 ten-byte records, as BareSettingInfo
      end - 384      settings array, u16[192]: the offset at which the values best fit the schema, by 25 settings
                     over the next one in the section

    DatafileSection payload: VEConfigure's second copy of the settings, in its display units
      u32 1 | u32 firmware | n x (u16 key | f64 value) | u32 9 | "VEDatafile" | u8 check
      check: the bytes after the leading u32 sum to 0 mod 256 (every file VEConfigure wrote)
      key < 0x8000: a setting id; its value is the decoded setting times a factor fixed per setting

    .vms  14-byte header | n x 54-byte unit record | u32 4 | "VE.Bus configuration file" | u8 check
      check: all bytes sum to 0 mod 256
      header +0x01: phase mode of L2/L3 (0 fixed, 1 floating, 2 floating with return)
      record +0x00 u32 unit id; +0x09 the header group as in the .vsc; +0x1e u8 9 and the name "$" + id in hex

Not read: the rest of the ``.vsc`` header and its assistant area, the ``DatafileSection`` keys from 0x8000, the
factors themselves, and the other ``.vms`` bytes.  The settings are named from mk2vsc's field table, which was
built on 48 V MultiPlus and Quattro downloads; each ``.vsc`` is decoded with its own schema.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .sections import (RvmsFile, RvmsParseError, SectionTooShort, UnsupportedLayout, MAGIC, SECTION_MK2,
                       SECTION_VSC)
from .schema import SettingInfo, N_RECORDS, RECORD_LEN
from .units import N_SETTINGS, PHASE_LABELS
from .align import score

SECTION_DATAFILE = b"DatafileSection"
VSC_SECTIONS = (SECTION_MK2, SECTION_VSC, SECTION_DATAFILE)
VSC_HEADER_GROUP = {"1.33": 0x14, "1.12": 0x10}     # payload offset of the header group, by Mk2vscInfo version
GROUP_LEN = 9
SETTINGS_FROM_END = 2 * N_SETTINGS                    # 384
SCHEMA_FROM_END = SETTINGS_FROM_END + N_RECORDS * RECORD_LEN   # 2304
DATAFILE_TRAILER = struct.pack("<I", 9) + b"VEDatafile"

VMS_HEAD = 14
VMS_RECORD = 54
VMS_TRAILER = struct.pack("<I", 4) + b"VE.Bus configuration file"
VMS_NAME_AT = 0x1E
PHASE_MODES = {0: "fixed", 1: "floating", 2: "floating with return to the original phase"}


@dataclass(frozen=True)
class HeaderGroup:
    """The 9 bytes a ``.vsc`` header and a ``.vms`` unit record share."""
    raw: bytes

    @property
    def units_per_phase(self) -> int:
        return self.raw[0]

    @property
    def unit_mask(self) -> int:
        return self.raw[2]

    @property
    def phase_byte(self) -> int:
        return self.raw[6]

    @property
    def flag(self) -> int:
        return self.raw[7]

    @property
    def unit_index(self) -> int:
        return self.raw[8]

    @property
    def phase_label(self) -> str:
        return PHASE_LABELS.get(self.phase_byte, f"?0x{self.phase_byte:02x}")


# ------------------------------------------------------------------------------------------------------------ .vsc
@dataclass
class VscFile:
    container: RvmsFile
    version: str
    payload: bytes                      # BareSettingDataInfo
    datafile_payload: bytes             # DatafileSection

    @property
    def firmware(self) -> int:
        return struct.unpack_from("<I", self.payload, 4)[0] & 0xFFFFFF

    @property
    def group(self) -> HeaderGroup:
        at = VSC_HEADER_GROUP[self.version]
        return HeaderGroup(self.payload[at: at + GROUP_LEN])

    @property
    def settings_offset(self) -> int:
        return len(self.payload) - SETTINGS_FROM_END

    @property
    def schema(self) -> List[SettingInfo]:
        at = len(self.payload) - SCHEMA_FROM_END
        return [SettingInfo(n, *struct.unpack_from("<hhHHH", self.payload, at + RECORD_LEN * n)) for n in range(N_RECORDS)]

    def setting(self, setting_id: int) -> int:
        return struct.unpack_from("<H", self.payload, self.settings_offset + 2 * setting_id)[0]

    def settings(self) -> List[int]:
        return list(struct.unpack_from(f"<{N_SETTINGS}H", self.payload, self.settings_offset))

    @property
    def datafile(self) -> List[Tuple[int, float]]:
        """``[(key, value)]`` in file order: VEConfigure's copy, in its display units."""
        body = self.datafile_payload[8: len(self.datafile_payload) - len(DATAFILE_TRAILER) - 1]
        return [struct.unpack_from("<Hd", body, i) for i in range(0, len(body), 10)]

    @property
    def datafile_check_ok(self) -> bool:
        return sum(self.datafile_payload[4:]) % 256 == 0

    @property
    def checksums_ok(self) -> bool:
        return self.container.all_checksums_ok

    def fit(self) -> Tuple[int, int, int, int]:
        """``(in_range, scorable, best_offset, next_best)``: the schema fit at the settings array, the offset in the
        section that fits best, and the best score at any other offset."""
        schema = self.schema
        hits = [score(self.payload, o, schema)[0] for o in range(self.settings_offset + 1)]
        best = hits.index(max(hits))
        tot = score(self.payload, self.settings_offset, schema)[1]
        return hits[self.settings_offset], tot, best, max(h for o, h in enumerate(hits) if o != best)

    def out_of_range(self) -> List[int]:
        """Settings 0 to 189, flags registers excepted, whose value is outside the file's own schema range."""
        from .align import BITFIELD_IDS, N_SCORED
        return [r.id for r in self.schema[:N_SCORED]
                if not r.unused and r.id not in BITFIELD_IDS and not r.in_range(self.setting(r.id))]


def parse_vsc(data: bytes) -> VscFile:
    """Read a ``.vsc``.  Refuses, by name, a container whose sections, version, section header or trailer are not
    the ones the corpus holds."""
    f = RvmsFile.parse_container(data)
    names = tuple(s.name for s in f.sections)
    if names != VSC_SECTIONS:
        raise UnsupportedLayout(".vsc", "sections are Mk2vscInfo, BareSettingDataInfo, DatafileSection",
                                ", ".join(n.decode(errors="replace") for n in names))
    mk = f.section(SECTION_MK2).payload
    version = mk[6: 6 + int.from_bytes(mk[4:6], "little")].decode(errors="replace")
    if version not in VSC_HEADER_GROUP:
        raise UnsupportedLayout(".vsc", f"format version is one of {', '.join(VSC_HEADER_GROUP)}", version)
    pl = f.section(SECTION_VSC).payload
    need = VSC_HEADER_GROUP[version] + GROUP_LEN + SCHEMA_FROM_END
    if len(pl) < need:
        raise SectionTooShort(SECTION_VSC.decode(), len(pl), need, "the header group, the 192-record schema and the "
                              "settings array")
    if struct.unpack_from("<I", pl, 0)[0] != 2:
        raise UnsupportedLayout(SECTION_VSC.decode(), "the payload starts with u32 2", pl[:4].hex(" "))
    dfs = f.section(SECTION_DATAFILE).payload
    body = len(dfs) - 8 - len(DATAFILE_TRAILER) - 1
    if (dfs[:4] != struct.pack("<I", 1) or dfs[-len(DATAFILE_TRAILER) - 1: -1] != DATAFILE_TRAILER
            or body < 0 or body % 10):
        raise UnsupportedLayout(SECTION_DATAFILE.decode(), "u32 1, u32 firmware, ten-byte records, u32 9 "
                                "'VEDatafile' and a check byte", f"{len(dfs)} bytes ending {dfs[-16:].hex(' ')}")
    return VscFile(container=f, version=version, payload=pl, datafile_payload=dfs)


# ------------------------------------------------------------------------------------------------------------ .vms
@dataclass(frozen=True)
class VmsUnit:
    id: int
    name: str
    group: HeaderGroup


@dataclass
class VmsFile:
    data: bytes

    @property
    def mode_byte(self) -> int:
        return self.data[1]

    @property
    def phase_mode(self) -> str:
        return PHASE_MODES.get(self.mode_byte, f"?{self.mode_byte}")

    @property
    def units(self) -> List[VmsUnit]:
        out = []
        for i in range((len(self.data) - VMS_HEAD - len(VMS_TRAILER) - 1) // VMS_RECORD):
            r = self.data[VMS_HEAD + VMS_RECORD * i: VMS_HEAD + VMS_RECORD * (i + 1)]
            n = r[VMS_NAME_AT]
            out.append(VmsUnit(id=struct.unpack_from("<I", r, 0)[0], name=r[VMS_NAME_AT + 1: VMS_NAME_AT + 1 + n].decode(),
                               group=HeaderGroup(r[9: 9 + GROUP_LEN])))
        return out

    @property
    def checksum_ok(self) -> bool:
        return sum(self.data) % 256 == 0


def is_vms(data: bytes) -> bool:
    return data[-len(VMS_TRAILER) - 1: -1] == VMS_TRAILER


def parse_vms(data: bytes) -> VmsFile:
    """Read a ``.vms``.  Refuses, by name, a file whose length or unit records are not the ones the corpus holds."""
    if not is_vms(data):
        raise RvmsParseError("not a VE.Bus System Configurator file: it does not end with u32 4, "
                             "'VE.Bus configuration file' and a check byte")
    n, rest = divmod(len(data) - VMS_HEAD - len(VMS_TRAILER) - 1, VMS_RECORD)
    if rest or n < 1:
        raise UnsupportedLayout(".vms", f"the length is {VMS_HEAD} + n x {VMS_RECORD} + {len(VMS_TRAILER) + 1} bytes",
                                f"{len(data)} bytes")
    for i in range(n):
        r = data[VMS_HEAD + VMS_RECORD * i: VMS_HEAD + VMS_RECORD * (i + 1)]
        name = r[VMS_NAME_AT + 1: VMS_NAME_AT + 10]
        if r[VMS_NAME_AT] != 9 or name != b"$%08X" % struct.unpack_from("<I", r, 0)[0]:
            raise UnsupportedLayout(f".vms unit record {i}", "a 9-character name, '$' and the unit id in hex",
                                    r[VMS_NAME_AT: VMS_NAME_AT + 10].hex(" "))
    return VmsFile(data)


# ----------------------------------------------------------------------------------------------------- dispatch
def kind_of(data: bytes) -> str:
    """``"vms"``, ``"vsc"`` or ``"rvms"`` (anything else, left to the ``.rvms`` reader to accept or refuse)."""
    if is_vms(data) and not data.startswith(struct.pack("<H", len(MAGIC)) + MAGIC):
        return "vms"
    try:
        f = RvmsFile.parse_container(data)
    except RvmsParseError:
        return "rvms"
    return "vsc" if any(s.name == SECTION_VSC for s in f.sections) else "rvms"


def render(data: bytes, name: str, include_unknown: bool = False) -> str:
    """What ``mk2vsc show`` prints for a ``.vsc`` or ``.vms``."""
    if kind_of(data) == "vms":
        return render_vms(parse_vms(data), name)
    return render_vsc(parse_vsc(data), name, include_unknown)


def render_vms(v: VmsFile, name: str) -> str:
    lines = [f"{name}: VE.Bus System Configurator system file (.vms), read-only: the system's layout, no settings; "
             f"{len(v.units)} unit(s), phase mode of L2/L3 {v.phase_mode}, checksum {'OK' if v.checksum_ok else 'INVALID'}"]
    for u in v.units:
        g = u.group
        lines.append(f"  {u.name}: unit {g.unit_index}, phase byte {g.phase_byte:02x} ({g.phase_label}), flag {g.flag:02x}, "
                     f"unit mask {g.unit_mask:02x}")
    lines.append("  Each unit's settings are in its own .vsc, which carries the same unit index.")
    return "\n".join(lines)


def render_vsc(v: VscFile, name: str, include_unknown: bool = False) -> str:
    from .api import settings_table
    from .fields import fitted
    from .limits import at_limits
    schema = v.schema
    g = v.group
    hit, tot, best, runner = v.fit()
    lines = [f"{name}: VEConfigure settings file (.vsc), read-only (mk2vsc edits VRM downloads only); format {v.version}, "
             f"firmware {v.firmware}, checksums {'OK' if v.checksums_ok else 'INVALID'}",
             f"  unit {g.unit_index}, phase byte {g.phase_byte:02x} ({g.phase_label}), flag {g.flag:02x}; a .vsc carries "
             "no serial"]
    fit = f"settings array at +0x{v.settings_offset:03x}: {hit}/{tot} in the file's own ranges"
    if best != v.settings_offset:
        fit += f"; ALIGNMENT SUSPECT: +0x{best:03x} fits better, do not trust the values"
    else:
        fit += f" (no other offset in the section fits as well; next best {runner}/{tot})"
    out = v.out_of_range()
    if out:
        fit += "; outside their range: " + ", ".join(str(i) for i in out)
    lines.append("    " + fit)
    lines.append(f"    DatafileSection (VEConfigure's second copy, in its display units): {len(v.datafile)} values, "
                 f"check byte {'OK' if v.datafile_check_ok else 'WRONG'}; not used here")
    notes = {("unit", hit_.field.id): hit_.message for hit_ in at_limits(v, schema)}
    lines.extend(settings_table(fitted(schema), {"unit": v}, notes, include_unknown, schema))
    return "\n".join(lines)


def census_text(data: bytes, name: str) -> Tuple[str, bool]:
    """The ``mk2vsc census`` block for a ``.vsc`` or ``.vms``: the facts that say whether the layout above holds."""
    try:
        if kind_of(data) == "vms":
            v = parse_vms(data)
            units = "; ".join(f"unit {u.group.unit_index} group {u.group.raw.hex(' ')}" for u in v.units)
            return (f"{name}: .vms, {len(data)} bytes, checksum {'OK' if v.checksum_ok else 'INVALID'}, header "
                    f"{data[:VMS_HEAD].hex(' ')}, {len(v.units)} unit(s): {units}"), v.checksum_ok
        v = parse_vsc(data)
    except RvmsParseError as e:
        return f"{name}: PARSE FAILED: {e}", False
    hit, tot, best, runner = v.fit()
    ok = v.checksums_ok and best == v.settings_offset
    text = (f"{name}: .vsc, {len(data)} bytes, checksums {'OK' if v.checksums_ok else 'INVALID'}, format {v.version}, "
            f"firmware {v.firmware}, BareSettingDataInfo {len(v.payload)} B, header group {v.group.raw.hex(' ')}, "
            f"settings at +0x{v.settings_offset:03x} {hit}/{tot} in range (best +0x{best:03x}, next best {runner}), "
            f"DatafileSection {len(v.datafile)} values, check byte {'OK' if v.datafile_check_ok else 'WRONG'}")
    return text, ok
