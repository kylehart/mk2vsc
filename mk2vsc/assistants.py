"""
READ-ONLY parsing of the assistant area that follows the settings array in a unit block.

The area starts right after setting 191 (+0x1d9 device form, +0x1e3 upload form) and is one record::

    area := u16 length | body[length] | tail

* Bare block (no assistant): length 0, then the 3 trailer bytes ``ff 00 0b`` (free-space counter 2816; 4096,
  ``ff 00 10``, on the one Quattro we hold).
* ESS: one record per block.  On the split-phase pairs of Systems A to D the length is 704 or 1152 (one
  per inverter, by role), then a 72-byte tail, and each body is byte-identical across those systems; the GUI's
  upload form writes them compact (670 / 1102).
  Other systems carry other lengths and bodies (1088 on a single unit; 1152 + 704 + 704 on one three-phase
  system; 934, 168 and 53 on another, with an 18-byte tail); docs/ASSISTANTS.md section 2.
* Container: length 6, body ``a7 fe 00 00 57 01`` (two files from an older tool build).
* Stub: length 64, the same signature + ``0xff`` filler.  VEConfigure wrote this on both inverters after
  it accepted one of our transplanted files and discarded the payload; its presence in a download is the
  signature of a failed by-file assistant install.

The four bytes before the length (``ff ff ff ff`` bare, ``f5 ff 01 01`` on ESS blocks) are VE.Bus settings
190 and 191, the grid-code / loss-of-mains words; see ``grid_code_words`` and docs/FIELDS.md.

After the record, its tail carries an id trailer and a program checksum::

    0e 00 | u16 assistant id ... | 15 00 | 4-byte checksum        (``program_checksum``, ``program_trailer``)

The id is 0x018e on every ESS record of Systems A to F, 0x0190 on G and 0x018d on H.  The checksum holds on every
record in the corpus except one 2026-07-20 System C download whose body is not the program; an edited program
whose checksum was left stale stopped the inverters with VE.Bus error 6 (docs/ASSISTANTS.md sections 1 and 4).

We do NOT understand the record body.  It looks like a compiled program (entropy ~6.2 bits/byte,
recurring 2-3 byte opcodes, embedded parameter values such as 48.00 V and 10 %).  This module reports
structure; it does not author it (`mk2vsc.assistant` removes records and reinstalls a system's own earlier ones).
"""
from __future__ import annotations

import re
import struct
from typing import Dict, Iterable, List, Optional

from .schema import grid_version
from .units import UnitBlock

CONTAINER_SIG = b"\xa7\xfe\x00\x00\x57\x01"
STUB_MAGIC = b"\x40\x00" + CONTAINER_SIG     # len 64 + signature, as it appears in the area
BUDGET = 2816                                # free-space counter + body length on bare/container/stub blocks (MultiPlus; 4096 on the Quattro)
TRAILER_RE = re.compile(rb"\x0e\x00((?:..)+?)\x15\x00(....)", re.S)     # 0e 00 | u16 ids | 15 00 | checksum


def program_checksum(body: bytes, ids: Iterable[int]) -> bytes:
    """The four checksum bytes that follow a record's id trailer ``0e 00 <u16 ids> 15 00``.

    A complement word sum.  The stream is the record body without its trailing 0xff padding (the device pads the
    record, the GUI's upload form writes it compact, and both carry the same checksum), 0xff-padded to a 4-byte
    boundary, then the trailer, itself 0xff-padded in front to a multiple of 4.  The checksum is
    -(sum of the stream's little-endian u32 words + the number of words + 1) mod 2**32, little-endian.
    """
    compact = bytes(body).rstrip(b"\xff")
    trailer = b"\x0e\x00" + b"".join(struct.pack("<H", i) for i in ids) + b"\x15\x00"
    stream = compact + b"\xff" * (-len(compact) % 4) + b"\xff" * (-len(trailer) % 4) + trailer
    words = struct.unpack("<%dI" % (len(stream) // 4), stream)
    return struct.pack("<I", -(sum(words) + len(words) + 1) & 0xFFFFFFFF)


def program_trailer(area: bytes) -> Optional[Dict]:
    """The id trailer and program checksum after the record in an assistant area.

    None when the area holds no program: a bare block, an empty container or stub, a record longer than the
    area, or no ``0e 00 ... 15 00`` trailer after it.  ``ok`` says whether the stored checksum is the one
    ``program_checksum`` computes; ``offset`` is where the four checksum bytes start in the area.
    """
    if len(area) < 2:
        return None
    length = struct.unpack_from("<H", area, 0)[0]
    body = area[2: 2 + length]
    if not length or len(body) < length or body.startswith(CONTAINER_SIG):
        return None
    m = TRAILER_RE.search(area, 2 + length)
    if not m or not 1 <= len(m.group(1)) // 2 <= 8:
        return None
    ids = struct.unpack("<%dH" % (len(m.group(1)) // 2), m.group(1))
    stored, computed = m.group(2), program_checksum(body, ids)
    return {"ids": list(ids), "stored": stored.hex(), "computed": computed.hex(), "ok": stored == computed,
            "offset": m.start(2)}


def parse_records(area: bytes):
    """Read the ``u16 length | body`` record at the start of the area.

    Returns (records, tail_offset).  ``records`` is a one-element list (or empty when the area is shorter
    than a length word) so callers can treat the area uniformly.
    """
    records: List[Dict] = []
    if len(area) < 2:
        return records, 0
    length = struct.unpack_from("<H", area, 0)[0]
    body = area[2: 2 + length]
    records.append({"offset": 0, "length": length,
                    "body_sha8": _sha8(body) if length else "", "nonpad_bytes": sum(1 for b in body if b != 0xFF),
                    "container_signature": body.startswith(CONTAINER_SIG),
                    "truncated": len(body) < length})
    return records, 2 + length


def parse_assistant_area(u: UnitBlock) -> Dict:
    """Describe the assistant area of a unit block (see the module docstring for the model)."""
    area = u.assistant_area
    records, tail_off = parse_records(area)
    tail = area[tail_off:]
    out: Dict = {"bytes": len(area), "records": records, "tail_bytes": len(tail), "tail_hex": tail[-8:].hex(" "),
                 "stub": False, "kind": "unknown", "summary": ""}
    if len(tail) >= 3 and tail[-3] == 0xFF:
        out["free"] = struct.unpack_from("<H", tail, len(tail) - 2)[0]
        out["used"] = records[0]["length"] if records else 0
        out["free_plus_used"] = out["free"] + out["used"]
    if any(r["truncated"] for r in records):
        out["kind"] = "malformed"
        out["summary"] = "record length exceeds the area (malformed)"
        return out
    rec = records[0] if records else None
    if rec is None:
        out["summary"] = f"{len(area)} unrecognised bytes"
    elif rec["length"] >= 64 and rec["container_signature"]:
        out["kind"], out["stub"] = "stub", True
        out["summary"] = "EMPTY STUB container (signature of a failed by-file install)"
    elif rec["length"] > 0 and rec["container_signature"]:
        out["kind"] = "container"
        out["summary"] = f"empty {rec['length']}-byte container (no program)"
    elif rec["length"] > 0:
        out["kind"] = "records"
        out["summary"] = f"assistant record: {rec['length']}B"
        out["program"] = program_trailer(area)
        if out["program"] and not out["program"]["ok"]:
            out["summary"] += (f"; program checksum STALE (stored {out['program']['stored']}, "
                               f"computed {out['program']['computed']})")
    else:
        out["kind"] = "none"
        out["summary"] = "no assistant"
    return out


def grid_code_words(u: UnitBlock, grid_table: Optional[bytes] = None) -> Dict:
    """Settings 81, 128, 190 and 191: the grid-code words, with the state the corpus supports.

    state: ``never`` (81 = 0 and all three words 0xffff: no grid code was ever applied), ``set`` (81 is a grid
    code; the words are populated), ``residual`` (81 = 0 but at least one word is not 0xffff: a grid code was
    applied and later removed, or reset to defaults; the firmware keeps some words).

    ``counter`` is the high byte of 128, which VEConfigure advances on every grid-code save; ``words_agree`` is
    true when 191 carries the same counter and 128's low byte is the grid code, as on every device download and
    GUI export in the corpus except those of our byte-grafted installs (docs/FIELDS.md 128 to 191). ``lom`` names
    setting 190's loss-of-mains detection where it is known.

    Given the file's grid-info table (``schema.grid_table_of``), ``version`` is the first byte of the grid code's
    entry and ``check_byte_ok`` says whether 191's low byte is the code plus that byte, modulo 256, as on the same
    blocks (docs/FIELDS.md 191); both are None when there is no code or no entry to read.  ``pair_ok`` is false
    only on a block with a grid code set whose words disagree or whose check byte is wrong: the state an
    unfinished grid-code write leaves (docs/FIELDS.md 191, issue #49).
    """
    s81, s128, s190, s191 = (u.setting(i) for i in (81, 128, 190, 191))
    words = f"128={s128:#06x} 190={s190:#06x} 191={s191:#06x}"
    if s81 == 0 and s128 == 0xFFFF and s190 == 0xFFFF and s191 == 0xFFFF:
        state, summary = "never", "no grid code"
    elif s81 == 0:
        state, summary = "residual", f"no grid code, words residual ({words})"
    else:
        state, summary = "set", f"grid code {s81} ({words})"
    agree = s128 != 0xFFFF and (s128 >> 8) == (s191 >> 8) and (s128 & 0xFF) == s81
    version = grid_version(grid_table, s81) if grid_table is not None and state == "set" else None
    check_ok = None if version is None else (s191 & 0xFF) == (s81 + version) % 256
    if state == "set" and not agree:
        summary += "; 128 and 191 disagree (counter or code), seen only on our byte-grafted installs"
    elif state == "set" and check_ok is False:
        summary += f"; 191's low byte is not the grid code plus its table version ({version})"
    return {"grid_code": s81, "w128": s128, "w190": s190, "w191": s191, "state": state, "summary": summary,
            "counter": None if s128 == 0xFFFF else s128 >> 8, "lom": LOM.get(s190), "words_agree": agree,
            "version": version, "check_byte_ok": check_ok,
            "pair_ok": state != "set" or (agree and check_ok is not False)}


def grid_pair_problem(w: Dict) -> Optional[str]:
    """Why a block's grid-code words fail ``pair_ok``, for ``validate`` and ``check``; None when they pass."""
    if w["pair_ok"]:
        return None
    if not w["words_agree"]:
        what = f"128 ({w['w128']:#06x}) and 191 ({w['w191']:#06x}) disagree on the counter or the code"
    else:
        what = f"191 ({w['w191']:#06x}) is not grid code {w['grid_code']} plus its table version {w['version']}"
    return (f"grid-code words: {what}, the state an unfinished grid-code write leaves; on 2026-09-04 such a pair "
            f"held System A's inverters in Fault (docs/HISTORY.md)")


#: Setting 190, the loss-of-mains detection chosen with the grid code (docs/FIELDS.md 190).
LOM = {0xFFF5: "LOM type B", 0xFFF6: "no LOM detection"}


def _sha8(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()[:8]
