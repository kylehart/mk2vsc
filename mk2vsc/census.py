"""The census report: everything needed to judge whether the format model holds on a file, without the file."""
from __future__ import annotations

from typing import Tuple

from .sections import RvmsFile, RvmsParseError
from .units import unit_blocks, check_layout, high_byte_note, firmware_note
from .assistants import parse_assistant_area, grid_code_words
from .schema import schema_of, schema_payloads, firmware_of_schema, firmware_word_of_schema, grid_table_of
from .fields import fitted

KEY_SETTINGS = [2, 3, 4, 5, 6, 11, 54, 58, 62, 64, 65]


def census_text(data: bytes, name: str) -> Tuple[str, bool]:
    """``(text, ok)``: the block ``mk2vsc census`` prints for one file.  ``ok`` is False when the file does not
    parse, a checksum fails, the schema is unusable, a block is misaligned, or there is no inverter block.  A ``.vsc``
    or ``.vms`` gets its own block (``vsc.census_text``)."""
    from . import vsc
    if vsc.kind_of(data) != "rvms":
        return vsc.census_text(data, name)
    try:
        f = RvmsFile.parse(data)
        check_layout(f)
    except RvmsParseError as e:
        return f"{name}: PARSE FAILED: {e}", False
    lines = []
    ok = True
    cks = "OK" if f.all_checksums_ok else "INVALID"
    try:
        mk = f.section(b"Mk2vscInfo").payload
        version = mk[6: 6 + int.from_bytes(mk[4:6], "little")].decode()
    except Exception:  # noqa: BLE001
        version = "?"
    try:
        sch = schema_of(f)
        info = f.section(b"BareSettingInfo").payload
        info_fw = firmware_of_schema(info)
        schema_txt = f"parsed ({len(sch)} records, firmware {info_fw}{high_byte_note(firmware_word_of_schema(info) >> 24)})"
        more = schema_payloads(f)[1:]
        if more:
            schema_txt += (f"; {len(more) + 1} BareSettingInfo sections with identical records (firmware "
                           f"{', '.join(str(firmware_of_schema(p)) for p in [info] + more)})")
    except Exception as e:  # noqa: BLE001
        sch = None
        schema_txt = f"NOT PARSED ({e})"
    units = unit_blocks(f)
    by_id = fitted(sch)
    lines.append(f"{name}: {f.length} bytes, {len(f.sections)} sections, checksums {cks}, "
                 f"format {version}, schema {schema_txt}, {len(units)} inverter(s)")
    for u in units:
        asst = parse_assistant_area(u)
        gcw = grid_code_words(u, grid_table_of(f, u))
        in_range = ""
        if sch is not None:
            from .align import check as align_check
            al = align_check(u, sch)
            in_range = ", " + al.summary
            if not al.ok:
                ok = False
        when = u.save_datetime.isoformat() if u.save_datetime else "?"
        lines.append(f"  {u.serial}: block {len(u.raw)} B, flag {u.assistant_flag:02x}, phase {u.phase_summary}, "
                     f"form {'upload' if u.is_upload_form else 'device'}, "
                     f"firmware {u.firmware_version}{firmware_note(u)}, saved {when}, "
                     f"assistant: {asst['summary']}; {gcw['summary']}{in_range}")
        cells = []
        for k in KEY_SETTINGS:
            fld = by_id[k]
            v = fld.decode(u.setting(k))
            cells.append(f"{fld.name}={v:g}{fld.unit}" if isinstance(v, float) else f"{fld.name}={v}{fld.unit}")
        lines.append("    " + "  ".join(cells))
    if not f.all_checksums_ok or sch is None or len(units) == 0:
        ok = False
    return "\n".join(lines), ok
