# Instrument API capability matrix — v0.5-dev

Evidence levels: **documented** means the installed manufacturer's generated SDK definition or header declares the operation; **software-tested** means mocks/simulations exercise validation and command/readback behavior; **physical pending** applies to every real-device read/write in this development effort. A readable value or exported DLL symbol alone is not claimed to establish successful physical writes.

TOPTICA evidence: installed TOPTICA Laser SDK 3.3.0, generated `dlcpro/v3_3_3.py` classes `CtlT`, `WideScan`, `RecorderData`, `RecorderInputChannel`, `RecorderInputChannelx`, `ScopeT`, `ScopeChannelT`, `ScopeXAxisT`, and documented `Client.get/set/exec`. Generated firmware definitions are distinct from the Python package version. Runtime getter failures disable the affected editor fields. Unknown enum IDs are never guessed.

| Requested TOPTICA quantity | Verified API / behavior | Application disposition |
|---|---|---|
| Actual wavelength | `ctl:wavelength-act`, `DecopReal` | Read-only live readout; physical pending |
| Set wavelength | `ctl:wavelength-set`, `MutableDecopReal` | Deliberate edit; device-reported `ctl:wavelength-min/max`; individual and final readback verification |
| Scan beginning / ending | `wide-scan:scan-begin/scan-end`, mutable real | Edit within reported wavelength bounds; distinct endpoints; no automatic motion at connect |
| Scan speed | `wide-scan:speed`, mutable; `speed-min/max` read-only | Edit with reported bounds; speed/duration cannot be requested together |
| Scan duration | `wide-scan:duration`, mutable real | Edit, coupled to speed; bounds derived from span and reported speed limits; physical pending |
| Recorder step | `wide-scan:recorder-stepsize-set` mutable; `recorder-stepsize` read-only | Edit requested step, separately display actual step; positive finite and span check; firmware may add limits |
| Recorder channels | `recorder:inputs:channel1/channel2/channelx:signal`, mutable integer | Actual IDs read and stored. **Editing deferred:** authoritative allowed signal-ID mapping is unavailable; unsupported choices are not invented |
| Recorder sample count | `recorder:data:recorded-sample-count`, `wide-scan:recorder-sample-count`, read-only integers | Actual settings panel / acquisition validation; never edited |
| Scope timescale | `scope:timescale`, mutable real | Positive finite proposed edit; unit explicitly “native units” because the installed generated property does not establish its physical unit/range |
| Scope channels | `scope:channel1/channel2:signal`, `scope:channelx:xy-signal`, mutable integer | Actual channels and native names/units displayed; editing deferred for missing verified enum choices |
| Scan / recorder states | `wide-scan:state/state-txt`, `recorder:state-txt` | Read-only; active scan blocks writes; host-bracketed state observations stored |
| Native data | `recorder:data:get-data` and SDK float-array decoder | Batch completeness, stable sample count and channel checks; physical recorder freshness validation pending |

Thorlabs evidence: installed manufacturer `TLPM.h`, declarations for the exact listed C functions and `ViSession`/`ViReal64`/`ViBoolean`/`ViInt16` types. General buffers are 256 bytes; error buffers 512. Attribute 0 is actual, 1 minimum and 2 maximum. Vendor driver binaries are not distributed.

| Requested PM100D quantity | Manufacturer API | Application disposition |
|---|---|---|
| Measured power / current | `TLPM_measPower`, `TLPM_measCurrent` | Read-only; unsupported current does not discard valid power; separate host timestamps |
| Power range / autorange | `TLPM_getPowerRange/setPowerRange`, `getPowerAutorange/setPowerAutoRange` | Edit; runtime min/max; explicit autorange disable before manual range; readback |
| Current range / autorange | `TLPM_getCurrentRange/setCurrentRange`, `getCurrentAutorange/setCurrentAutoRange` | Same read-first/edit/verify policy; disabled on unsupported getter/limits |
| Averaging count | `TLPM_getAvgCnt/setAvgCnt` | Integer 1–32767; cannot apply count and time together |
| Averaging time | `TLPM_getAvgTime/setAvgTime` | Read and edit when actual/min/max queries succeed; coupled behavior verified by final readback |
| Wavelength correction | `TLPM_getWavelength/setWavelength` | Sensor-reported bounds and verified readback |
| Input filter | `TLPM_getInputFilterState/setInputFilterState` | Boolean only, if getter succeeds and setter is exported |
| Meter identity | `TLPM_identificationQuery` | Actual manufacturer/model/serial/firmware; read-only; private measurement metadata only |
| Sensor identity | `TLPM_getSensorInfo` | Actual name/serial/message/type/subtype/flags; read-only; historical compatibility evidence |
| Responsivity | `TLPM_getPhotodiodeResponsivity` | Read-only; not inferred as total power uncertainty or calibration proof |
| Calibration information | `TLPM_getCalibrationMsg`, sensor message | Read-only manufacturer text; no automatic detector zero or calibration changes |
| Quality conditions | `TLPM_readRegister`, register 9 `TLPM_REG_QUES_COND` | Non-destructive condition read; decode questionable power/current/calibration bits. Never read clear-on-read event registers for monitoring |
| Overflow / saturation | `VI_INSTR_WARN_OVERFLOW` status, questionable conditions | Driver overflow warning can be reported; these are **not asserted to be a definitive optical saturation flag**. Physical saturation diagnosis remains unsupported/unverified |
| Resource discovery | `TLPM_findRsrc`, `TLPM_getRsrcName` | Read-only discovery; exactly one device may auto-select, multiple devices require a manual resource |

All writes occur through the existing instrument worker. They are disabled during acquisition, monitoring, pending operations and confirmation. The settings dialog separates actual values, proposed values and explicit per-field selection; Cancel is default. Complete validation precedes the first write. Every write and the final requested state are read back. Failures identify verified/attempted writes and actual values when available. No automatic rollback is attempted because it could cause additional unexpected physical changes. A timeout quarantines the worker; an unresolved session must close before a new transport can be created.

Tests: `tests/test_v04_safety_settings.py`, `tests/test_v04_gui.py`, `tests/test_driver_contracts.py` and additional adapter/failure checks. These establish software contracts, not hardware response or emergency-stop behavior.
