"""
The settings table: what each u16 in the per-inverter settings array means, and how sure we are.

Every ``BareSettingData`` block carries a flat array of 192 little-endian u16 values starting at
block offset +0x59 (device form).  Entry *n* of that array is VE.Bus **setting ID n** as documented by
the community MK2/MK3 protocol work (github.com/xcellsior/ve-bus-programming, "Persistent Settings
IDs 0-255").  We established the mapping by noticing that the two fields we had confirmed
independently (absorption at +0x5d, float at +0x5f) sit exactly where setting IDs 2 and 3 land,
then checking the rest of the array against that reference across the 178 blocks of the 89 well-formed files of
Systems A to D:

* ID 5 reads 120 in every device-form block (our inverters are 120 V units)
* ID 6 reads 500 = 50.0 A (AC input current limit, /10)
* ID 65 reads 190 or 196 = 95 % or 98 % (SoC at bulk end, x0.5) as the reference predicts on every block with a battery
  capacity set, and 170 = 85 %, the schema's default, on the 19 blocks whose capacity (ID 64) reads 0
* ID 81 (the grid code) reads 0 in bare blocks and 1 in blocks with a grid code (5 and 17 on other systems)
* ID 73 reads 6300 = the 63.00 V protection threshold that appears in our alarm history

Confidence vocabulary (be honest, and be specific):

    CONFIRMED  written by our tool, applied to a live system through Remote VEConfigure, and read back;
               or matched to a VEConfigure screen showing the value.
    HIGH       reference ID + scale reproduce a value that is physically sensible on every corpus block
               and that we can tie to a known property of the installation.
    MEDIUM     reference ID exists but we have not verified the scale/meaning against the system.
    LOW        we can name a plausible meaning from context only.
    UNKNOWN    observed values are recorded; meaning unknown.

A CONFIRMED entry is safe to edit with the writer.  Everything else is safe to *read*; editing it means
you are the first person to test that offset on hardware.  The writer refuses to touch anything below
HIGH unless you pass ``--allow-unverified``.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional

CONFIRMED, HIGH, MEDIUM, LOW, UNKNOWN = "CONFIRMED", "HIGH", "MEDIUM", "LOW", "UNKNOWN"
CONFIDENCE_ORDER = (CONFIRMED, HIGH, MEDIUM, LOW, UNKNOWN)

# Settings whose volts are battery (DC) volts, so their plausibility bounds scale with the nominal voltage.
# AC settings (inverter output, mains) keep their fixed bounds on every nominal.
DC_VOLT_IDS = frozenset({2, 3, 11, 12, 17, 18, 54, 58, 68, 88})


def format_value(v, unit: str = "") -> str:
    """An engineering value for humans: ``56.8 V``, ``35 A``, ``3``; floats print with ``:g``."""
    return (f"{v:g} {unit}" if isinstance(v, float) else f"{v} {unit}").strip()


@dataclass(frozen=True)
class Field:
    id: int                      # VE.Bus setting ID == index in the settings array
    name: str                    # short machine name
    label: str                   # what VEConfigure calls it, where known
    scale: float = 1.0           # value = raw / scale
    unit: str = ""
    confidence: str = UNKNOWN
    description: str = ""        # what it does in a Victron system
    evidence: str = ""           # why we believe the mapping
    observed: str = ""           # values seen in the corpus
    source: str = ""             # 'xcellsior' (public MK2 protocol reference) / 'ours' / both
    bits: Optional[Dict[int, str]] = None   # for flag registers: bit -> meaning when SET
    lo: Optional[float] = None   # plausibility range in engineering units, written for a 48 V system; the writer
                                 # scales voltage bounds by nominal/48 (mk2vsc.schema.nominal_voltage) and refuses outside
    hi: Optional[float] = None
    raw_offset: int = 0          # added to the raw value before scaling: the offset word of the Systems A to D schema;
                                 # fit() replaces it with each file's own for fields that follow_schema
    period: bool = False         # value = scale / raw (a period stored where a frequency is shown)
    multiplier: int = 1          # value = (raw + raw_offset) x multiplier: the schema's positive scale, a step such as
                                 # 15 minutes (settings 7 to 9)
    schema_mismatch: str = ""    # set by fit(): this file's schema record contradicts the fixed scale, so decode()
                                 # is unverified on this file and the writer refuses to encode it

    @property
    def eprom(self) -> str:
        """VEConfigure's internal identifier for this setting (see EPROM_NAMES)."""
        return EPROM_NAMES[self.id] if self.id < len(EPROM_NAMES) else ""

    @property
    def ui(self):
        """Where this setting appears in VEConfigure (tab, group, label), or None; see mk2vsc.ui."""
        from .ui import ui_for_setting
        return ui_for_setting(self.eprom)

    @property
    def offset(self) -> int:
        """Device-form block offset (add 10 for upload-form blocks)."""
        return 0x59 + 2 * self.id

    def decode(self, raw: int):
        if self.period:
            return round(self.scale / raw, 4) if raw else 0
        v = raw + self.raw_offset
        if self.multiplier != 1:
            return v * self.multiplier
        return v / self.scale if self.scale != 1.0 else v

    def encode(self, value) -> int:
        if self.period:
            raw = int(round(self.scale / value))
        elif self.multiplier != 1:
            raw = int(round(value / self.multiplier)) - self.raw_offset
        else:
            raw = int(round(value * self.scale)) - self.raw_offset
        if not 0 <= raw <= 0xFFFF:
            raise ValueError(f"{self.name}: {value} does not fit in u16 after scaling")
        return raw


# VEConfigure's own identifier for every setting index, from the Delphi RTTI symbol table of the
# VEConfig.exe binary as extracted and published by talas9/rvsc-tools (MIT, 2026; core/settings.json,
# validated against two independent tables in the binary with zero mismatches over 192 entries).
# Index n here is VE.Bus setting ID n.  A name is an identity, not a meaning: "NotDefinedYet" and
# "GridSettingsInt" say what the vendor calls the slot, nothing more.
EPROM_NAMES = ["EPROM_FlagsWord0", "EPROM_FlagsWord1", "EPROM_UBatAbs", "EPROM_UBatFloat", "EPROM_IBatBulk", "EPROM_UInvSetpoint", "EPROM_IMainsLimit", "EPROM_EqualiseQuarters", "EPROM_FloatDays", "EPROM_AbsorptionHours", "EPROM_ChargeCharacteristic", "EPROM_UBat2Low", "EPROM_UBat2LowMargin", "EPROM_NrOfSlaves", "EPROM_SpecialThreePhase", "EPROM_vsUsage", "EPROM_vsonIInvHigh", "EPROM_vsonUBatHigh", "EPROM_vsonUBatLow", "EPROM_vstonIInvHigh", "EPROM_vstonUBatHigh", "EPROM_vstonUBatLow", "EPROM_vstonNotCharging", "EPROM_vstonFanOn", "EPROM_vstonTemperatureAlarm", "EPROM_vstonLowBatteryAlarm", "EPROM_vstonOverloadAlarm", "EPROM_vstonUBatRippleAlarm", "EPROM_vsoffIInvLow", "EPROM_vsoffUBatHigh", "EPROM_vsoffUBatLow", "EPROM_vstoffIInvLow", "EPROM_vstoffUBatHigh", "EPROM_vstoffUBatLow", "EPROM_vstoffCharging", "EPROM_vstoffFanOff", "EPROM_vstoffChargeBulkFinished", "EPROM_vstoffNoVSOnCondition", "EPROM_vstoffNoACInput", "EPROM_vstoffTemperatureAlarm", "EPROM_vstoffLowBatteryAlarm", "EPROM_vstoffOverloadAlarm", "EPROM_vstoffUBatRippleAlarm", "EPROM_vsMinimumOnTime", "EPROM_UMains2LowForFine", "EPROM_UMains2LowForFineHysterese", "EPROM_UMains2High", "EPROM_UMains2HighHysterese", "EPROM_AssistBoostFactor", "EPROM_IMainsLimitAC1", "EPROM_IInv2AES", "EPROM_IInvAESHysterese", "EPROM_vs2onILoadHigh", "EPROM_vs2tonILoadHigh", "EPROM_vs2onUBatLow", "EPROM_vs2tonUBatLow", "EPROM_vs2offILoadLow", "EPROM_vs2toffILoadLow", "EPROM_vs2offUBat", "EPROM_vs2toffUBat", "EPROM_FlagsWord2", "EPROM_FlagsWord3", "EPROM_vsInverterPeriodTime", "EPROM_UBatLowPreAlarmOffset", "EPROM_BatteryCapacity", "EPROM_ChargePercentageResetValueForBatteryMonitor", "EPROM_fsUBatStart", "EPROM_fsUBatStartDelay", "EPROM_fsUBatStop", "EPROM_fsUBatStopDelay", "EPROM_vs2StartOnSOC", "EPROM_vllTempCompensation", "EPROM_ChargeEfficiency", "EPROM_IInvLimitDuringAssist", "EPROM_AbsToFloatSOCReset", "EPROM_IBatForStopAbsorption", "EPROM_InvertRedundancy", "EPROM_ExpectedPresenceFlags0", "EPROM_ExpectedPresenceFlags2", "EPROM_RelativePhaseInfo", "EPROM_MyShortID", "EPROM_GridCode", "EPROM_PermanentFlags0", "EPROM_SOCStopInvert", "EPROM_SOCStartInvert", "EPROM_InfoID0", "EPROM_TBatStopCharge", "EPROM_TempCompensationSlope", "EPROM_UBatDontCharge", "EPROM_CurrentSensorFactor", "EPROM_NotDefinedYet37", "EPROM_NotDefinedYet36", "EPROM_NotDefinedYet35", "EPROM_NotDefinedYet34", "EPROM_NotDefinedYet33", "EPROM_NotDefinedYet32", "EPROM_NotDefinedYet31", "EPROM_NotDefinedYet30", "EPROM_NotDefinedYet29", "EPROM_NotDefinedYet28", "EPROM_NotDefinedYet27", "EPROM_NotDefinedYet26", "EPROM_NotDefinedYet25", "EPROM_NotDefinedYet24", "EPROM_NotDefinedYet23", "EPROM_NotDefinedYet22", "EPROM_NotDefinedYet21", "EPROM_NotDefinedYet20", "EPROM_NotDefinedYet19", "EPROM_NotDefinedYet18", "EPROM_NotDefinedYet17", "EPROM_NotDefinedYet16", "EPROM_NotDefinedYet15", "EPROM_NotDefinedYet14", "EPROM_NotDefinedYet13", "EPROM_NotDefinedYet12", "EPROM_NotDefinedYet11", "EPROM_NotDefinedYet10", "EPROM_NotDefinedYet9", "EPROM_NotDefinedYet8", "EPROM_NotDefinedYet7", "EPROM_NotDefinedYet6", "EPROM_NotDefinedYet5", "EPROM_NotDefinedYet4", "EPROM_NotDefinedYet3", "EPROM_NotDefinedYet2", "EPROM_NotDefinedYet1", "EPROM_NotDefinedYet0", "EPROM_GridSettingsValidCheckerA", "EPROM_GridSettingsInt0", "EPROM_GridSettingsInt1", "EPROM_GridSettingsInt2", "EPROM_GridSettingsInt3", "EPROM_GridSettingsInt4", "EPROM_GridSettingsInt5", "EPROM_GridSettingsInt6", "EPROM_GridSettingsInt7", "EPROM_GridSettingsInt8", "EPROM_GridSettingsInt9", "EPROM_GridSettingsInt10", "EPROM_GridSettingsInt11", "EPROM_GridSettingsInt12", "EPROM_GridSettingsInt13", "EPROM_GridSettingsInt14", "EPROM_GridSettingsInt15", "EPROM_GridSettingsInt16", "EPROM_GridSettingsInt17", "EPROM_GridSettingsInt18", "EPROM_GridSettingsInt19", "EPROM_GridSettingsInt20", "EPROM_GridSettingsInt21", "EPROM_GridSettingsInt22", "EPROM_GridSettingsInt23", "EPROM_GridSettingsInt24", "EPROM_GridSettingsInt25", "EPROM_GridSettingsInt26", "EPROM_GridSettingsInt27", "EPROM_GridSettingsInt28", "EPROM_GridSettingsInt29", "EPROM_GridSettingsInt30", "EPROM_GridSettingsInt31", "EPROM_GridSettingsInt32", "EPROM_GridSettingsInt33", "EPROM_GridSettingsInt34", "EPROM_GridSettingsInt35", "EPROM_GridSettingsInt36", "EPROM_GridSettingsInt37", "EPROM_GridSettingsInt38", "EPROM_GridSettingsInt39", "EPROM_GridSettingsInt40", "EPROM_GridSettingsInt41", "EPROM_GridSettingsInt42", "EPROM_GridSettingsInt43", "EPROM_GridSettingsInt44", "EPROM_GridSettingsInt45", "EPROM_GridSettingsInt46", "EPROM_GridSettingsInt47", "EPROM_GridSettingsInt48", "EPROM_GridSettingsInt49", "EPROM_GridSettingsInt50", "EPROM_GridSettingsInt51", "EPROM_GridSettingsInt52", "EPROM_GridSettingsInt53", "EPROM_GridSettingsInt54", "EPROM_GridSettingsInt55", "EPROM_GridSettingsInt56", "EPROM_GridSettingsInt57", "EPROM_GridSettingsInt58", "EPROM_GridSettingsInt59", "EPROM_GridSettingsInt60", "EPROM_GeneralGridSettingsInt", "EPROM_GridSettingsValidCheckerB"]

XC = "xcellsior/ve-bus-programming FINDINGS.md"
RT = "VEConfigure identifier table (talas9/rvsc-tools, from VEConfig.exe RTTI)"
MK2 = "Victron 'Interfacing with VE.Bus products - MK2 Protocol 3.14' section 7.3.13"   # public PDF
SCH = "device schema (BareSettingInfo = CommandGetSettingInfo records)"

# Flag bits.  Victron numbers flags 0..63: Flags[0..15] are bits of setting 0, [16..31] of setting 1,
# [32..47] of setting 60, [48..63] of setting 61.  Bit meanings are the SET state.
FLAGS0_BITS = {0: "MultiPhaseSystem", 1: "MultiPhaseLeader", 2: "60 Hz", 3: "Disable wave check (UPS function off)",
               4: "DoNotStopAfter10HrBulk", 5: "AssistEnabled (PowerAssist)", 6: "DisableCharge",
               7: "inverse of bit 3", 8: "DisableAES", 9: "not promoted", 10: "not promoted",
               11: "EnableReducedFloat (storage mode): VEConfigure's 'storage mode' sets it (contributed pair 18->19, mk2vsc-70); not the adaptive-charge reading, since it is set with curve 2 and clear with curve 3 in that chain", 12: "not promoted", 13: "Disable ground relay", 14: "Weak AC input",
               15: "Remote overrules AC2"}
FLAGS1_BITS = {0: "vsonBulkProtection", 1: "vsonTemperaturePreAlarm", 2: "vsonLowBatteryPreAlarm",
               3: "vsonOverloadPreAlarm", 4: "vsonUBatRipplePreAlarm", 5: "vsoffTemperaturePreAlarm",
               6: "vsoffLowBatteryPreAlarm", 7: "vsoffOverloadPreAlarm", 8: "vsoffUBatRipplePreAlarm",
               9: "vsonWhenGeneralFailure", 10: "vsInvert", 11: "Accept wide input frequency",
               12: "Dynamic current limiter", 13: "Tubular plate traction battery curve (VEConfigure's 'use equalization' sets it, contributed pair 19->20)",
               14: "Remote overrules AC1", 15: "Low power shutdown in AES (VEConfigure's 'AES type: search mode' sets it, contributed pair 00->01)"}
FLAGS2_BITS = {0: "vs2offWhenAC1Available", 1: "vs2Invert", 2: "vsSetInverterPeriodTime", 3: "vsInverterPeriodTimeOnUBat",
               4: "LithiumBattery", 5: "AllowEnableFeedIn", 6: "AllowIMainsHigherThanMaxRelayCurrent",
               7: "ConfiguredForVEBusBMS", 8: "DisableVSense", 9: "PreferRenewableEnergy"}   # 3-9 from VEConfigure identifiers (talas9/rvsc-tools)


def _f(id, name, label, scale=1, unit="", conf=UNKNOWN, desc="", ev="", obs="", src="", **kw):
    return Field(id, name, label, scale, unit, conf, desc, ev, obs, src, **kw)


def _vs_level(id, name, victron, what, obs, scale=100, unit="V", conf=HIGH):
    return _f(id, name, f"{victron}", scale, unit, conf,
              f"Virtual Switch (relay mode, settings 15 to 43): {what}.", f"{MK2}: {victron}; {SCH}.", obs, "mk2")


def _vs_time(id, name, victron, what, obs, unit="s"):
    long = "minutes" if unit == "min" else "seconds (1/60 minute units)"
    return _f(id, name, f"{victron}", 1, unit, HIGH,
              f"Virtual Switch (relay mode): {what}, {long}, raw - 1.", f"{MK2}: {victron} (Time); {SCH}: offset -1.",
              obs, "mk2", raw_offset=-1)


FIELDS: List[Field] = [
    _f(0, "flags0", "Flags0", 1, "bitmask", HIGH,
       "Bit register of on/off options; see the bit table. The schema's max (0x6ffc) is the mask of settable bits.",
       f"{MK2} 7.3.13.3 flag table (bits 0-15).", "0x81f4 (most), 0x89f4, 0x89b4, 0x817c, 0x81b4", "mk2", bits=FLAGS0_BITS),
    _f(1, "flags1", "Flags1", 1, "bitmask", HIGH,
       "Bit register: Virtual Switch relay-mode alarm conditions (bits 0-10) and general options (bits 11-15).",
       f"{MK2} flag table (bits 16-31).", "0x4dfe on Systems A to D, F and G; 0x5dfe on H and I; 0xcdfe on E's downloads, four other values along E's "
       "toggle chain", "mk2", bits=FLAGS1_BITS),
    _f(2, "absorption_V", "UBatAbsorption", 100, "V", CONFIRMED,
       "Charger absorption voltage. With a CAN-bus BMS and DVCC active the BMS charge-voltage limit overrides it.",
       f"Written by us on four systems via Remote VEConfigure and read back; {MK2}: UBatAbsorption; schema 48.00 to 64.00 V.",
       "5600, 5650, 5680, 5760 (also 4800 on a mis-commissioned unit)", "ours + mk2", lo=40.0, hi=66.0),
    _f(3, "float_V", "UBatFloat", 100, "V", CONFIRMED, "Charger float voltage.",
       f"Written by us (54.0 -> 54.1 V on two inverters, uploaded, read back); {MK2}: UBatFloat.",
       "5400, 5410, 5420, 5520", "ours + mk2", lo=40.0, hi=66.0),
    _f(4, "charge_current_A", "IBatBulk", 1, "A", HIGH, "Maximum battery charge current.",
       f"{MK2}: IBatBulk; schema 0 to 35 A on this model.", "35", "mk2", lo=0, hi=300),
    _f(5, "inverter_output_V", "UInvSetpoint", 1, "V", HIGH, "Nominal AC output voltage.",
       f"{MK2}: UInvSetpoint; schema 95 to 128 V; 120 on every block.", "120", "mk2", lo=100, hi=250),
    _f(6, "ac1_input_limit_A", "IMainsLimit (AC1)", 10, "A", HIGH,
       "AC input 1 current limit (the persistent value; the GX can override at runtime).",
       f"{MK2}: IMainsLimit (AC1), 0.1 A units; schema 1.0 to 100.0 A.", "500", "mk2", lo=0, hi=200),
    _f(7, "repeated_absorption_time_min", "Repeated Absorption Time", 1, "min", HIGH,
       "Duration of the repeated absorption, in minutes, stored in 15-minute steps (raw x 15). VEConfigure shows hours "
       "in 0.25 h steps.",
       f"{MK2}; schema scale 15, 1 to 96 (15 min to 24 h). VEConfigure's DatafileSection holds raw x 15 in every .vsc "
       "it wrote (Systems K and L, docs/FORMAT.md 6.1); the contributor's VEConfigure screens show hours (mk2vsc-70).",
       "2, 4", "mk2", multiplier=15),
    _f(8, "repeated_absorption_interval_min", "Repeated Absorption Interval", 1, "min", HIGH,
       "Interval between repeated absorptions, in minutes, stored in 6-hour steps (raw x 360). VEConfigure shows days "
       "in 0.25-day steps (minutes / 1440).",
       f"{MK2}; schema scale 360, 1 to 180 (6 h to 45 days). VEConfigure's DatafileSection holds raw x 360 in every .vsc "
       "it wrote (Systems K and L, docs/FORMAT.md 6.1); the contributor's VEConfigure screens show days (mk2vsc-70).",
       "4, 28", "mk2", multiplier=360),
    _f(9, "max_absorption_time_min", "(Maximum) Absorption duration", 1, "min", HIGH,
       "Maximum absorption time, in minutes, stored in 1-hour steps (raw x 60). VEConfigure shows hours.",
       f"{MK2}; schema scale 60, 1 to 24 (1 to 24 h). VEConfigure's DatafileSection holds raw x 60 in every .vsc it "
       "wrote (Systems K and L, docs/FORMAT.md 6.1); the contributor's VEConfigure screens show hours, and ticking "
       "'Configured for VE.Bus BMS', which they report sets 1 h absorption, sets raw 1 (contributed pair 20->21, "
       "mk2vsc-70).",
       "1, 8", "mk2", multiplier=60),
    _f(10, "charge_characteristic", "Charge characteristic", 1, "enum", HIGH,
       "Charge curve: 1 = Fixed, 2 = Adaptive, 3 = Adaptive + BatterySafe (VEConfigure's option text). Our lithium systems read 1.",
       f"{MK2}; option text from VEConfigure via {RT}.", "1, 3", "mk2 + rtti"),
    _f(11, "dc_low_shutdown_V", "UBatLowLimit for Inverter", 100, "V", HIGH,
       "Battery voltage at which the inverter shuts down.", f"{MK2}; schema 37.20 to 52.00 V.", "4850, 3720, 4800", "mk2", lo=36.0, hi=56.0),
    _f(12, "dc_low_restart_offset_V", "UBatLow hysteresis for Inverter", 100, "V", HIGH,
       "Hysteresis above the low limit before the inverter restarts. VEConfigure shows the absolute restart level, setting 11 + this (O1LER, mk2vsc-70; not seen by us).", f"{MK2}; schema 1.00 to 24.00 V; display: contributor's VEConfigure screens.", "200, 640", "mk2", lo=0.0, hi=12.0),
    _f(13, "number_of_slaves", "Number of slaves connected", 1, "", HIGH, "Number of slave units in a parallel set.",
       f"{MK2}; schema unused on this model; 0.", "0", "mk2"),
    _f(14, "three_phase_setting", "Special three phase setting", 1, "enum", HIGH,
       "0 = 3 phase, 1 = split phase 180, 2 = 2-leg 3-phase 120.", f"{MK2}; schema unused on this model; 0.", "0", "mk2"),
    _f(15, "vs_usage", "vsUsage", 1, "enum", HIGH,
       "Virtual Switch usage: 0 do not use, 1 drive the aux relay, 2 ignore AC input, 3 dedicated ignore AC input, "
       "4 dedicated generator control, 5 relay + dedicated ignore AC, 6 ignore AC input (VS off = ignore). Our systems read 3.",
       f"{MK2} (0 to 2); options 3 to 6 from VEConfigure's UI via {RT}.", "0, 1, 3", "mk2 + rtti"),
    # Virtual Switch, relay mode (15 to 43): documented names; values on our systems are defaults.
    _vs_level(16, "vs_on_inverter_current_high_A", "vsonIInvHigh", "on when inverter current higher than (0.01 A; VEConfigure shows watts = A x output voltage)", "2125", scale=100, unit="A"),
    _vs_level(17, "vs_on_ubat_high_V", "vsonUBatHigh", "on when battery voltage higher than (relay mode; 6400 is the schema default and is unchanged on every block, as is 4700 for 18; xcellsior reads 17 as a 64 V over-voltage threshold)", "6400"),
    _vs_level(18, "vs_on_ubat_low_V", "vsonUBatLow", "on when battery voltage lower than", "4700"),
    _vs_time(19, "vs_ton_inverter_current_high", "vstonIInvHigh", "time for vsonIInvHigh", "0"),
    _vs_time(20, "vs_ton_ubat_high", "vstonUBatHigh", "time for vsonUBatHigh", "0"),
    _vs_time(21, "vs_ton_ubat_low", "vstonUBatLow", "time for vsonUBatLow", "0"),
    _vs_time(22, "vs_ton_not_charging", "vstonNotCharging", "on after not charging for", "0"),
    _vs_time(23, "vs_ton_fan_on", "vstonFanOn", "on after fan on for", "0"),
    _vs_time(24, "vs_ton_temperature_alarm", "vstonTemperatureAlarm", "on after temperature alarm for", "2"),
    _vs_time(25, "vs_ton_low_battery_alarm", "vstonLowBatteryAlarm", "on after low battery alarm for", "2"),
    _vs_time(26, "vs_ton_overload_alarm", "vstonOverloadAlarm", "on after overload alarm for", "2"),
    _vs_time(27, "vs_ton_ubat_ripple_alarm", "vstonUBatRippleAlarm", "on after ripple alarm for", "2"),
    _vs_level(28, "vs_off_inverter_current_low_A", "vsoffIInvLow", "off when inverter current lower than (0.01 A; VEConfigure shows watts = A x output voltage)", "531", scale=100, unit="A"),
    _vs_level(29, "vs_off_ubat_high_V", "vsoffUBatHigh", "off when battery voltage higher than", "6400"),
    _vs_level(30, "vs_off_ubat_low_V", "vsoffUBatLow", "off when battery voltage lower than", "4700"),
    _vs_time(31, "vs_toff_inverter_current_low", "vstoffIInvLow", "time for vsoffIInvLow", "0"),
    _vs_time(32, "vs_toff_ubat_high", "vstoffUBatHigh", "time for vsoffUBatHigh", "0"),
    _vs_time(33, "vs_toff_ubat_low", "vstoffUBatLow", "time for vsoffUBatLow", "0"),
    _vs_time(34, "vs_toff_charging", "vstoffCharging", "off after charging for", "0"),
    _vs_time(35, "vs_toff_fan_off", "vstoffFanOff", "off after fan off for", "0"),
    _vs_time(36, "vs_toff_bulk_finished", "vstoffChargeBulkFinished", "off after bulk finished for", "0", unit="min"),
    _vs_time(37, "vs_toff_no_on_condition", "vstoffNoVSOnCondition", "off after no on-condition for", "1", unit="min"),
    _vs_time(38, "vs_toff_no_ac_input", "vstoffNoACInput", "off after no AC input for", "0"),
    _vs_time(39, "vs_toff_temperature_alarm", "vstoffTemperatureAlarm", "off after temperature alarm cleared for", "0"),
    _vs_time(40, "vs_toff_low_battery_alarm", "vstoffLowBatteryAlarm", "off after low battery alarm cleared for", "0"),
    _vs_time(41, "vs_toff_overload_alarm", "vstoffOverloadAlarm", "off after overload alarm cleared for", "0"),
    _vs_time(42, "vs_toff_ubat_ripple_alarm", "vstoffUBatRippleAlarm", "off after ripple alarm cleared for", "0"),
    _f(43, "vs_minimum_on_time", "vsMinimumOnTime", 1, "min", HIGH, "Virtual Switch (relay mode): minimum on time, minutes; 0 = no minimum.",
       f"{MK2}; schema 0 to 1200, offset 0.", "0", "mk2"),
    _f(44, "mains_lowest_acceptable_V", "Lowest acceptable UMains", 1, "V", HIGH, "Lowest AC input voltage accepted.",
       f"{MK2}; 90 V here.", "90", "mk2"),
    _f(45, "mains_low_hysteresis_V", "Hysteresis for parameter 44", 1, "V", HIGH, "Hysteresis on the low mains limit. VEConfigure shows the AC low connect level, setting 44 + this (O1LER, mk2vsc-70; not seen by us).", f"{MK2}; display: contributor's VEConfigure screens.", "7", "mk2"),
    _f(46, "mains_highest_acceptable_V", "Highest acceptable UMains", 1, "V", HIGH,
       "Highest AC input voltage accepted, stored minus the schema's offset: +100 on the 120 V units here (raw 40 = "
       "140 V, range 120 to 140 V), +200 on 230 V units (raw 70 = 270 V, range 230 to 270 V).",
       f"{MK2}; {SCH}: offset +100 on firmware 2729560; +200 on the 230 V downloads attached to mk2vsc-70 (mk2vsc-71).",
       "40", "mk2", raw_offset=100),
    _f(47, "mains_high_hysteresis_V", "Hysteresis for parameter 46", 1, "V", HIGH, "Hysteresis on the high mains limit. VEConfigure shows the AC high connect level, setting 46 - this (O1LER, mk2vsc-70; not seen by us).", f"{MK2}; display: contributor's VEConfigure screens.", "5", "mk2"),
    _f(48, "assist_current_boost_factor", "Assist current boost factor", 16, "", HIGH,
       "PowerAssist boost factor: raw / 16 (32 = 2.0; schema 0.25 to 3.5).", f"{MK2}; {SCH}: scale -16.", "32", "mk2"),
    _f(49, "ac2_input_limit_A", "IMainsLimit (AC2)", 10, "A", HIGH, "AC input 2 current limit (Quattro).",
       f"{MK2}; in the corpus, set only on the System I Quattro.", "130 on System I, 0 on every other block", "mk2"),
    _f(50, "aes_low_current_limit_A", "Low current limit for switching to AES", 100, "A", HIGH,
       "AC load current below which the inverter enters AES (search/low-power mode). VEConfigure shows watts, which O1LER reads as these amps times the inverter output voltage, setting 5 (mk2vsc-70; not seen by us). VEConfigure's second copy in a .vsc stores amps x 2300 on every unit, the 231 V one of System K included, so that copy does not follow setting 5 (docs/FORMAT.md 6.1).", f"{MK2}; schema /100, 0.21 to 2.55 A, default 0.60.", "60", "mk2"),
    _f(51, "aes_current_hysteresis_A", "Hysteresis on AES current limit", 100, "A", HIGH,
       "AES leaves when current exceeds settings 50 + 51. Shown in watts, as setting 50 is.", f"{MK2}; schema /100, default 0.40.", "40", "mk2"),
    # Virtual Switch, ignore-AC-input mode (vs2, settings 52 to 59)
    _f(52, "vs_dont_ignore_load_above_A", "vs2onILoadHigh", 100, "A", HIGH,
       "Ignore-AC mode: do not ignore the AC input when the AC load current is higher than this (VEConfigure shows watts: W = A x output voltage).",
       f"{MK2}: vs2onILoadHigh (Level); the tab's 1000 W on a 120 V inverter = 8.33 A = raw 833 in the same-period download.",
       "833, 1250, 1750, 2125", "mk2 + ours", lo=0, hi=100),
    _f(53, "vs_load_above_for_s", "vs2onILoadHigh (time)", 1, "s", HIGH, "Duration for the load-high condition, seconds (raw - 1).",
       f"{MK2}: vs2onILoadHigh Time; {SCH}: offset -1, 1/60 min units.", "0, 4, 6", "mk2", lo=0, hi=254, raw_offset=-1),
    _f(54, "vs_ignore_ac_below_V", "vs2onUBatLow", 100, "V", CONFIRMED,
       "Ignore-AC mode: do not ignore the AC input when the battery voltage is lower than this.",
       f"Matched to the VEConfigure tab (51.40 V), written by us; {MK2}: vs2onUBatLow.", "5100, 4700", "ours + mk2"),
    _f(55, "vs_udc_below_for_s", "vs2onUBatLow (time)", 1, "s", HIGH, "Duration for the Udc-low condition, seconds (raw - 1).",
       f"{MK2}: vs2onUBatLow Time; schema offset -1; raw 21 = 20 s, the value on the tab.", "0, 6, 21", "mk2", lo=0, hi=254, raw_offset=-1),
    _f(56, "vs_ignore_load_below_A", "vs2offILoadLow", 100, "A", HIGH,
       "Ignore-AC mode: ignore the AC input again when the AC load current is lower than this.",
       f"{MK2}: vs2offILoadLow; 750 W on the tab = 6.25 A = raw 625.", "531, 625, 833, 1500", "mk2 + ours", lo=0, hi=100),
    _f(57, "vs_load_below_for_min", "vs2offILoadLow (time)", 1, "min", HIGH, "Duration for the load-low condition, minutes (raw - 1).",
       f"{MK2}; schema offset -1; raw 2 = 1 min.", "0, 2", "mk2", lo=0, hi=254, raw_offset=-1),
    _f(58, "vs_accept_battery_above_V", "vs2offUBatHigh", 100, "V", CONFIRMED,
       "Ignore-AC mode: ignore the AC input again when the battery voltage is higher than this. Victron: if the high byte "
       "is 0, low byte 0 means 'when bulk finished' and 1 'when absorption finished' instead of a voltage. A value the "
       "battery cannot reach (64.00 V on a 48 V LFP) makes grid pass-through permanent.",
       f"Tab match (53.00 V), written by us; {MK2}: vs2offUBatHigh.", "5250, 5300, 5450, 6400", "ours + mk2"),
    _f(59, "vs_udc_above_for_min", "vs2offUBatHigh (time)", 1, "min", HIGH, "Duration for the Udc-high condition, minutes (raw - 1).",
       f"{MK2}; schema offset -1; raw 2 = 1 min.", "0, 2", "mk2", lo=0, hi=254, raw_offset=-1),
    _f(60, "flags2", "Flags2", 1, "bitmask", HIGH, "Bit register; bits 0 to 2 named by Victron (MK2 flags 32 to 34), bits 3 to 9 by VEConfigure identifiers (talas9/rvsc-tools); see the bit table. Schema max 1022.",
       f"{MK2} flags 32-34 (bits 0 to 2); {RT} (bits 3 to 9).", "0, 16, 48", "mk2 + rtti", bits=FLAGS2_BITS),
    _f(61, "flags3", "Flags3", 1, "bitmask", HIGH, "Bit register; no documented bits.", f"{MK2}: Flags3.", "0", "mk2", bits={}),
    _f(62, "output_frequency_Hz", "vsInverterPeriodTime", 2_500_000, "Hz", HIGH,
       "Inverter output frequency, stored as the period in 1/2500 ms: 41667 = 16.667 ms = 60 Hz (Hz = 2500000 / raw). Applied when Flags2 bit 2 (vsSetInverterPeriodTime) is set.",
       f"{MK2}: vsInverterPeriodTime; schema range 45 to 65 Hz.", "41667, 41666", "mk2", lo=45, hi=65, period=True),
    _f(63, "ubat_low_prealarm_offset_V", "UBat low pre-alarm offset", 100, "V", HIGH,
       "Signed offset added to (UBatLowLimit + hysteresis) to set the low-battery pre-alarm level; stored with 0x8000 added. VEConfigure shows the absolute level, settings 11 + 12 + this (O1LER, mk2vsc-70; not seen by us).",
       f"{MK2}: 'this offset can be positive or negative; 0x8000 is added'.", "32668 (-1.00 V), 32768 (0)", "mk2", raw_offset=-32768),
    _f(64, "battery_capacity_Ah", "Battery capacity", 1, "Ah", HIGH, "Capacity for the built-in battery monitor; 0 disables it.",
       f"{MK2}; 200 / 300 Ah match the installed modules.", "200, 300, 0", "mk2"),
    _f(65, "soc_at_bulk_end_pct", "SoC when bulk finished", 2, "%", HIGH,
       "State of charge the built-in monitor assumes when the charge state changes from bulk to absorption.",
       f"{MK2}; schema /2, 30 to 100 %.", "170, 190, 196", "mk2"),
    # Beyond 65 Victron's public document stops.  Identifiers come from VEConfigure's own symbol table (RT);
    # scales and ranges from the device schema; meanings inferred from the identifier and marked as such.
    _f(66, "fs_ubat_start_V", "fsUBatStart", 100, "V", MEDIUM, "Battery voltage at which the 'fs' function starts (57.72 V here; the prefix is not expanded in any public source).", f"{RT}; {SCH}: 0 to 70.00 V.", "5772", "rtti + schema"),
    _f(67, "fs_ubat_start_delay_s", "fsUBatStartDelay", 1, "s", MEDIUM, "Delay for fsUBatStart, seconds (raw - 1).", f"{RT}; {SCH}: 1/60 min, offset -1.", "3", "rtti + schema", raw_offset=-1),
    _f(68, "fs_ubat_stop_V", "fsUBatStop", 100, "V", MEDIUM, "Battery voltage at which the 'fs' function stops (54.00 V here).", f"{RT}; {SCH}.", "5400", "rtti + schema"),
    _f(69, "fs_ubat_stop_delay_s", "fsUBatStopDelay", 1, "s", MEDIUM, "Delay for fsUBatStop, seconds (raw - 1).", f"{RT}; {SCH}.", "3", "rtti + schema", raw_offset=-1),
    _f(70, "vs_dont_ignore_soc_below_pct", "vs2StartOnSOC", 2, "%", HIGH,
       "Ignore-AC mode battery condition on state of charge: do not ignore the AC input when SoC is below this.",
       f"{RT}: vs2StartOnSOC; {SCH}: /2, 0 to 100 %. 25 % on every configured block, the fleet-wide setpoint the installer's note describes.",
       "50, 0", "rtti + schema + installer note", lo=0, hi=100),
    _f(71, "vll_temp_compensation", "vllTempCompensation", 1, "", LOW, "Signed value centred on 32768 (schema +/-800); 0 here. Meaning of 'vll' unknown.", f"{RT}; {SCH}.", "32768", "rtti + schema", raw_offset=-32768),
    _f(72, "charge_efficiency", "ChargeEfficiency", 256, "", HIGH, "Battery charge efficiency as a fraction (raw + 1)/256: 255 = 1.000, 242 = 0.949.", f"{RT}; {SCH}: scale -256, offset +1.", "250, 242, 255", "rtti + schema", raw_offset=1),
    _f(73, "inverter_current_limit_during_assist_A", "IInvLimitDuringAssist", 100, "A", HIGH, "Inverter current limit while PowerAssist is active: 63.00 A on every block.", f"{RT}; {SCH}: /100, 8.03 to 106.00.", "6300", "rtti + schema"),
    _f(74, "abs_to_float_soc_reset_pct", "AbsToFloatSOCReset", 2, "%", HIGH, "SoC the battery monitor is set to when the charger goes from absorption to float (100 % here; schema 30 to 100 %, default 85 %). A VEConfigure reset to defaults leaves it at 200 (100 %), not its default, while setting 65 returns to its default 170; VEConfigure does not show it (O1LER).", f"{RT}; {SCH}; contributed toggle chain, step 30 (mk2vsc-70).", "200", "rtti + schema"),
    _f(75, "ibat_for_stop_absorption", "IBatForStopAbsorption", 1, "", LOW, "Battery current at which absorption stops (schema unused on this model).", f"{RT}.", "0", "rtti"),
    _f(76, "invert_redundancy", "InvertRedundancy", 1, "", LOW, "", f"{RT}; schema unused here.", "0", "rtti"),
    _f(77, "expected_presence_flags0", "ExpectedPresenceFlags0", 1, "bitmask", LOW, "", f"{RT}; schema unused here.", "0", "rtti", bits={}),
    _f(78, "expected_presence_flags2", "ExpectedPresenceFlags2", 1, "bitmask", LOW, "", f"{RT}; schema unused here.", "0", "rtti", bits={}),
    _f(79, "relative_phase_info", "RelativePhaseInfo", 1, "", LOW, "", f"{RT}; schema unused here.", "0", "rtti"),
    _f(80, "my_short_id", "MyShortID", 1, "", LOW, "", f"{RT}; schema unused here.", "0", "rtti"),
    _f(81, "grid_code", "GridCode", 1, "enum", HIGH,
       "Grid code: the number of the country / grid code standard, set with the dealer password in VEConfigure. 0 = none, "
       "1 = Other (not compliant to any standard), 5 = Germany VDE-AR-N 4105:2018-11 with internal NS protection, "
       "17 = Europe EN 50549-1:2019 (5 and 17 as selected in VEConfigure by the contributor of the mk2vsc-70 files). "
       "The number is not the option's position in VEConfigure's list (mk2vsc.ui.GRID_CODE_LIST). Schema 0 to 32.",
       f"{RT}: GridCode; contributed fixture pairs (System E 08->09, 23->24, 25->30; System F download -> 40); "
       "0 or 1 on every block of Systems A to D.", "0, 1, 5, 17", "rtti + contributed"),
    _f(82, "permanent_flags0", "PermanentFlags0", 1, "bitmask", MEDIUM, "Permanent flags; bit 0 = ShortCircuitIsFatal (VEConfigure identifier), VEConfigure's 'do not restart after short-circuit': clearing that box clears the bit (contributed pair 04->05, mk2vsc-70). 0 on Systems A to D.", f"{RT}; contributed VEConfigure pair.", "0, 1", "rtti + contributed", bits={0: "ShortCircuitIsFatal"}),
    _f(83, "soc_stop_invert_pct", "SOCStopInvert", 2, "%", MEDIUM, "SoC at which inverting stops; VEConfigure's 'shut-down on SOC', on when 83 and 84 are above 0, shown as raw / 2 %. Unused in the schema of Systems A to D.", f"{RT}; contributed toggle chain, step 03: 20 to 0 when the option is turned off (mk2vsc-70).", "0", "rtti"),
    _f(84, "soc_start_invert_pct", "SOCStartInvert", 2, "%", MEDIUM, "SoC at which inverting restarts after 'shut-down on SOC' (see 83). Unused in the schema of Systems A to D.", f"{RT}; contributed toggle chain, step 03: 40 to 0 (mk2vsc-70).", "0", "rtti"),
    _f(85, "info_id0", "InfoID0", 1, "", LOW, "Schema: scale 50, offset 1069, default 3000, min 2400; 65535 here.", f"{RT}; {SCH}.", "65535", "rtti + schema"),
    _f(86, "tbat_stop_charge", "TBatStopCharge", 1, "", LOW, "Battery temperature at which charging stops: VEConfigure's 'stop charger below', on when above 0. Unused in the schema of Systems A to D.", f"{RT}; contributed toggle chain, step 09: 51 to 0 when the option is turned off (mk2vsc-70).", "0", "rtti"),
    _f(87, "temp_compensation_slope", "TempCompensationSlope", 12800, "", LOW, "Charge-voltage temperature compensation slope (schema /12800, 0 to 1536, default 829 = 0.0648). VEConfigure shows -raw / 12.8 mV/degC (829 = -64.8 mV/degC): O1LER read that on the screen (mk2vsc-70), and VEConfigure's second copy in every .vsc it wrote stores exactly that number (docs/FORMAT.md 6.1).", f"{RT}; {SCH}; .vsc DatafileSection, Systems K and L.", "829", "rtti + schema"),
    _f(88, "ubat_dont_charge_V", "UBatDontCharge", 100, "V", HIGH, "Battery voltage below which the charger does not charge (52.00 V here; VEConfigure shows it as the sustain voltage).", f"{RT}; {SCH}: 48.00 to 64.00 V; {XC} calls it the solar & wind priority voltage.", "5200", "rtti + schema"),
    _f(89, "current_sensor_factor", "CurrentSensorFactor", 1, "", LOW, "", f"{RT}; schema unused here.", "0", "rtti"),
    _f(128, "grid_settings_valid_checker_a", "GridSettingsValidCheckerA", 1, "", MEDIUM,
       "Grid-code word A. 0xffff on blocks that never had a grid code. Low byte: the grid code (setting 81). High byte: rises by "
       "one on every grid-code save in VEConfigure, a loss-of-mains-only change included (the contributed chain counts 0 to 5; "
       "Inferred: a change counter); it equals 191's high byte on every block with a grid code set, in every device download and GUI export except the "
       "downloads of our byte-grafted installs (Systems A and D, 2026-08-13/14). Units of one system may carry different counts (System C: "
       "0 and 1; System D: 2 and 3; System G: 0, 2 and 0). xcellsior's bench unit read 1 with LOM type B and 257 with no LOM "
       "detection: the counter, which a LOM change advances; the LOM mode itself is setting 190. "
       "0 or 0xffff on bare blocks after a grid code was removed; 0x0500 after a VEConfigure reset to defaults. "
       "Named GridSettingsValidCheckerA by VEConfigure (Inferred: the firmware's validity check on the grid-code block, with 191). "
       "Refused by set_settings with no override (GRID_CODE_LOCKED).",
       f"{RT}; xcellsior FINDINGS 7.4; corpus, contributed toggle chain (mk2vsc-70).",
       "65535, 1, 257, 513, 769, 65281, 0, 17, 273, 785, 1041, 1280, 5, 261, 517", "rtti + xcellsior + ours + contributed"),
    _f(190, "general_grid_settings_int", "GeneralGridSettingsInt", 1, "", MEDIUM,
       "Grid-code word B, firmware-managed (wire writes are silently dropped per xcellsior): the loss-of-mains detection chosen "
       "with the grid code. 0xffff on blocks that never had a grid code; 0xfff5 = LOM type B (every grid-coded block of Systems A "
       "to D); 0xfff6 = no LOM detection (set and cleared by the contributor's 'LOM off' / 'LOM B' saves, mk2vsc-70); 0xfff5 or "
       "0xffff on bare blocks after a grid code was removed.",
       f"{RT}; xcellsior FINDINGS 7.4/9 (0xfff5 / 0xfff6); corpus; contributed toggle chain (mk2vsc-70).", "65535, 65525, 65526",
       "rtti + xcellsior + ours + contributed"),
    _f(191, "grid_settings_valid_checker_b", "GridSettingsValidCheckerB", 1, "", MEDIUM,
       "Grid-code word C. 0xffff on blocks that never had a grid code. High byte: the same counter as 128's (see 128). Low byte: "
       "the grid code plus the first byte of that code's entry in the file's own grid-info table (docs/FORMAT.md 2), modulo 256, "
       "on every block with a grid code set in every device download and GUI export except the downloads of our byte-grafted "
       "installs. That byte is 0 for codes 1 and 5 and 1 for 17, so 128 == 191 for codes 1 and 5 and 191 = 128 + 1 for 17 "
       "(schema.grid_version, assistants.grid_code_words). Inferred, after bolchisb/openveconfig (reverse-engineered from "
       "VEConfigure): the byte is the version of the code's parameter set, and VEConfigure writes 191 last, after the code, 128 "
       "and the parameter words, so a write that stops partway leaves 128 and 191 disagreeing; such a pair held System A's "
       "inverters in Fault on 2026-09-04 (docs/HISTORY.md, issue #49). 0 or 0xff00 on bare blocks after a grid code was removed. "
       "Refused by set_settings with no override (GRID_CODE_LOCKED; docs/SAFETY.md, docs/HISTORY.md 2026-09-04).",
       f"{RT}; xcellsior FINDINGS 7.4 (1 / 257 / residual 512); corpus and each file's grid-info table "
       "(tests/test_gridcode_words.py); bolchisb/openveconfig issue 9 and ParamSetVersion; contributed toggle chain (mk2vsc-70).",
       "65535, 1, 257, 513, 769, 65281, 0, 65280, 18, 274, 786, 1042, 1280, 5, 261, 517", "rtti + xcellsior + ours + contributed"),
]
FIELDS += [_f(n, f"not_defined_yet_{127 - n}", EPROM_NAMES[n], 1, "", UNKNOWN, "Reserved slot; 0 on every block.", RT, "0", "rtti") for n in range(90, 128)]
FIELDS += [_f(n, f"grid_settings_int{n - 129}", EPROM_NAMES[n], 1, "", UNKNOWN, "Grid-code parameter block, written by the grid-code step in VEConfigure: 0xffff when setting 81 is 0 or 1 (none, Other); "
               "filled when a named standard is selected (38 of the 61 words for grid code 17, 15 for 5), with the same values on "
               "every block carrying that code.", f"{RT}; contributed fixtures (mk2vsc-70).", "65535; others per grid code", "rtti + contributed") for n in range(129, 190)]
FIELDS.sort(key=lambda f: f.id)

BY_ID: Dict[int, Field] = {f.id: f for f in FIELDS}
BY_NAME: Dict[str, Field] = {f.name: f for f in FIELDS}

# Fields the guarded writer will edit without an override.
# The grid-code block and the words the firmware keeps with it.  ``set_settings`` refuses them with no
# override.  Observed (System A, 2026-09-04): a live ESS system took a device-form file that changed only
# setting 191 (0x0101 -> 0xff00); it was not refused before the reset began, the dialog ran "Resetting
# VE.Bus products", and the GX went silent within ten seconds and stayed off VRM (docs/HISTORY.md).  Whether the word caused the outage is
# Unknown until the re-download; the lock does not wait for that answer.  A grid code reaches a device
# through VEConfigure, or by file only as a complete device-authored block (a fresh download, or
# ``mk2vsc assistant remove/reinstall``, which write the four words as a set).
GRID_CODE_LOCKED = frozenset({81, 128, 190, 191} | set(range(129, 190)))

# The settings VEConfigure locks on its Grid tab while a named grid code is selected (setting 81 above 1): inverter
# output voltage, system frequency, and the AC input low and high disconnect and connect levels.  The transfer-switch
# options it also locks are flag bits, which the writer does not edit.  Reported by O1LER from VEConfigure
# (mk2vsc-70); not seen by us.  With grid code 0 (none) or 1 (Other), every block of Systems A to D, they stay
# editable.  The writer refuses them on a block whose grid code is above 1, with no override: the grid code governs them.
GRID_TAB_LOCKED = frozenset({5, 44, 45, 46, 47, 62})

EDITABLE = {f.name for f in FIELDS if f.confidence in (CONFIRMED, HIGH) and f.bits is None and f.id not in GRID_CODE_LOCKED}

# Short aliases accepted everywhere a field name is (CLI, API).  Full names remain valid.
ALIASES = {
    "absorption": "absorption_V",
    "float": "float_V",
    "charge_current": "charge_current_A",
    "output_voltage": "inverter_output_V",
    "ac_limit": "ac1_input_limit_A",
    "ac2_limit": "ac2_input_limit_A",
    "low_shutdown": "dc_low_shutdown_V",
    "restart_offset": "dc_low_restart_offset_V",
    "vs_entry": "vs_ignore_ac_below_V",
    "vs_return": "vs_accept_battery_above_V",
    "vs_load_high": "vs_dont_ignore_load_above_A",
    "vs_load_low": "vs_ignore_load_below_A",
    "vs_soc": "vs_dont_ignore_soc_below_pct",
    "frequency": "output_frequency_Hz",
    "capacity": "battery_capacity_Ah",
    "soc_bulk_end": "soc_at_bulk_end_pct",
    "grid_code": "grid_code",
    "repeated_absorption_time": "repeated_absorption_time_min",
    "repeated_absorption_interval": "repeated_absorption_interval_min",
    "max_absorption_time": "max_absorption_time_min",
}


def lookup(name_or_id) -> Field:
    """Resolve a field by full name, alias, or VE.Bus setting ID (int or digit string)."""
    if isinstance(name_or_id, Field):
        return name_or_id
    if isinstance(name_or_id, int):
        return BY_ID[name_or_id]
    key = str(name_or_id).strip()
    if key.isdigit():
        return BY_ID[int(key)]
    key = ALIASES.get(key, key)
    if key in BY_NAME:
        return BY_NAME[key]
    raise KeyError(f"unknown field {name_or_id!r}; run `mk2vsc fields` for the list (aliases: {', '.join(sorted(ALIASES))})")


def follows_schema(fld: Field) -> bool:
    """Fields whose scale and offset tests/test_schema.py checks against every schema we hold: MEDIUM
    confidence or above, not a flag register.  LOW and UNKNOWN fields keep conventions of their own (setting
    71 is centred on 32768 though its record's offset is 0), so ``fit`` leaves them alone."""
    return fld.confidence in (CONFIRMED, HIGH, MEDIUM) and not fld.bits


def schema_scale(fld: Field) -> Optional[int]:
    """The schema record scale this field's fixed scale corresponds to, or None when it is not compared.

    A divisor field (``scale`` 100: volts in 10 mV) is scale -100 in the schema, a multiplier field
    (``multiplier`` 15: minutes in 15-minute steps) is +15, and the period field (62, Hz = 2500000 / raw) is -2500.
    A field with neither (scale 1) is not compared with its record: the Virtual Switch times, for one, show seconds
    where their record's scale (-60) gives minutes."""
    if fld.period:
        return -int(fld.scale) // 1000
    if fld.multiplier != 1:
        return fld.multiplier
    if fld.scale != 1.0:
        return -int(fld.scale)
    return None


def fit(fld: Field, rec) -> Field:
    """``fld`` as one file's schema record ``rec`` (a ``schema.SettingInfo``) says to decode it.

    A field that ``follows_schema`` takes the record's offset: on Systems A to D the fixed offsets are the
    record's offsets, and other firmware differs (setting 46 is +100 on their 120 V units, +200 on 230 V units;
    mk2vsc-71).  When the record's scale contradicts the fixed one, the field comes back with
    ``schema_mismatch`` set: readers mark the value and the writer refuses to encode it.  Other fields, and
    unused records, come back unchanged."""
    if rec is None or not follows_schema(fld) or rec.unused:
        return fld
    want = schema_scale(fld)
    if want is not None and rec.scale != want:
        return replace(fld, schema_mismatch=f"this file's schema gives setting {fld.id} scale {rec.scale}; mk2vsc decodes "
                                            f"it with scale {want}, so the value shown is unverified")
    if rec.offset != fld.raw_offset:
        return replace(fld, raw_offset=rec.offset)
    return fld


def fitted(schema) -> Dict[int, Field]:
    """``BY_ID`` with every field passed through ``fit`` against one file's schema (``schema.schema_of``).
    ``None``, for a file whose schema could not be read, gives the fixed table."""
    if schema is None:
        return dict(BY_ID)
    return {i: fit(f, schema[i] if i < len(schema) else None) for i, f in BY_ID.items()}


def fields_of(f) -> Dict[int, Field]:
    """``fitted`` for one parsed file (``sections.RvmsFile``): the field table with offsets from the file's own
    schema.  A file with no ``BareSettingInfo`` gets the fixed table; a schema that is too short
    (``SectionTooShort``) or conflicting (``ConflictingSchemas``) raises."""
    from .schema import schema_of
    try:
        sch = schema_of(f)
    except KeyError:
        sch = None
    return fitted(sch)
