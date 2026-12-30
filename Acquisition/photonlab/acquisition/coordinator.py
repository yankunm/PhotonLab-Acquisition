import time
from threading import Event
import math
import hashlib
import json
from photonlab.storage.history import validate_trace, stable_settings, normalized_settings
from photonlab.analysis.uncertainty import observed_motion_intervals

from .recorder import ContinuousRecorder
from .settling import wait_until_stable


class AcquisitionCoordinator:

    def __init__(self, workers, store, on_event=None, compatibility=None):
        self.workers = workers
        self.store = store
        self.on_event = on_event
        self.compatibility = compatibility

        self.stop_requested = Event()
        self.abort_requested = Event()

    def emit(self, event, **details):
        if self.on_event:
            self.on_event(event, details)

    def request_stop(self):
        self.stop_requested.set()

    def request_abort(self):
        self.abort_requested.set()
        self.stop_requested.set()

    def snapshot(self):
        return {
            name: worker.call("read_settings")
            for name, worker in self.workers.items()
        }

    def settle(self, target, tolerance, duration, timeout):
        laser = self.workers["toptica"]

        self.emit("phase", name="Wavelength settling")
        self.emit("settling", target=target)

        return wait_until_stable(
            read_value=lambda: laser.call(
                "read", timeout=5
            )["wavelength_actual_nm"],
            target=target,
            tolerance=tolerance,
            stable_seconds=duration,
            timeout=timeout,
            cancelled=lambda: self.stop_requested.is_set(),
            on_update=lambda state: self.emit(
                "settling_update", **state
            )
        )

    def run_wide_scan(
        self,
        repetitions=1,
        interval=0.1,
        tolerance=0.005,
        settling_seconds=3,
        settling_timeout=60,
        supervised=False
    ):
        if not supervised:
            raise RuntimeError(
                "Physical operator supervision required"
            )

        if repetitions < 1:
            raise ValueError("Invalid repetitions")

        laser = self.workers["toptica"]

        for index in range(repetitions):

            if self.stop_requested.is_set():
                break

            initial = laser.call("scan_status")
            if initial['state-txt'].strip().lower() != 'disabled' or initial.get('continuous-mode') or initial.get('value-unit') != 'nm':
                raise RuntimeError('Expected idle, single wavelength-scan mode before initialization')
            if any(not math.isfinite(float(initial[key])) for key in ('scan-begin', 'scan-end', 'duration')) or float(initial['duration']) <= 0:
                raise ValueError('Invalid actual scan timing or wavelength range')

            target = float(initial["scan-begin"])

            try:
                self.settle(
                    target,
                    tolerance,
                    settling_seconds,
                    settling_timeout
                )
            except InterruptedError:
                break

            if self.stop_requested.is_set():
                break

            before = self.snapshot()
            if any(values.get('simulation', False) is True for values in before.values()):
                self.store.context['simulation'] = True
            if self.compatibility and normalized_settings(before) != self.compatibility['settings']:
                raise RuntimeError('Instrument settings changed after confirmation')
            old_digest = None
            if initial.get('recorded_samples', 0) > 0:
                old_trace = laser.call('read_wide_scan', timeout=60)
                old_digest = hashlib.sha256(json.dumps(old_trace, sort_keys=True).encode()).hexdigest()

            if self.stop_requested.is_set():
                break

            number = self.store.reserve({
                "mode": "wide_scan",
                "repetition": index + 1,
                "requested_repetitions": repetitions,
                "settings_before": before,
                "compatibility": self.compatibility
            })

            recorders = {}
            result = {}
            status = "failed"
            scan_attempted = False
            scan_finished = False

            try:
                self.emit(
                    "sweep_started",
                    acquisition_id=number,
                    repetition=index + 1,
                    total=repetitions
                )
                if self.abort_requested.is_set():
                    raise InterruptedError('Aborted before scan initialization')
                if self.stop_requested.is_set():
                    status = 'incomplete'
                    result['reason'] = 'Gracefully stopped before scan start'
                    break

                for name, worker in self.workers.items():

                    if name == "toptica":
                        continue

                    recorder = ContinuousRecorder(
                        worker,
                        self.store,
                        number,
                        name + "_Digital",
                        interval=interval,
                        on_sample=lambda row, n=name:
                            self.emit(
                                "sample",
                                instrument=n,
                                data=row
                            )
                    )

                    recorders[name] = recorder
                    recorder.start()

                if self.abort_requested.is_set():
                    raise InterruptedError("Aborted")
                if self.stop_requested.is_set():
                    status = 'incomplete'
                    result['reason'] = 'Gracefully stopped before scan start'
                    break

                scan_attempted = True
                result["scan_command_time"] = time.time()
                result['scan_command_monotonic_s'] = time.monotonic()
                result['observed_scan_states'] = []

                laser.call(
                    "start_scan",
                    supervised=True,
                    timeout=10
                )

                seen_active = False
                started = time.monotonic()

                timeout = max(
                    30,
                    float(initial["duration"]) * 2 + 15
                )

                while True:

                    if self.abort_requested.is_set():
                        raise InterruptedError("Aborted")

                    for recorder in recorders.values():
                        if recorder.error:
                            raise RuntimeError(
                                recorder.error
                            )

                    if time.monotonic() - started > timeout:
                        raise TimeoutError("Scan timed out")

                    read_started = time.time()
                    state = laser.call(
                        "scan_status", timeout=5
                    )
                    result['observed_scan_states'].append(dict(read_started_unix_s=read_started,
                        read_finished_unix_s=time.time(), host_monotonic_s=time.monotonic(), status=state))

                    self.emit("scan_progress", **state)

                    idle = (
                        state["state-txt"].strip().lower()
                        == "disabled"
                    )

                    if not idle:
                        seen_active = True

                    if idle and seen_active:
                        scan_finished = True
                        result["scan_finished_time"] = (
                            time.time()
                        )
                        break

                    if idle and not seen_active:
                        if time.monotonic() - started > 5:
                            raise RuntimeError(
                                "Scan activation not observed"
                            )

                    time.sleep(0.2)

                self.emit('processing', message='Return complete — retrieving, validating and saving native data')
                for name, recorder in recorders.items():
                    result[name] = recorder.stop()

                    if result[name]["error"]:
                        raise RuntimeError(
                            result[name]["error"]
                        )

                self.emit('phase', name='Native recorder retrieval')
                result['native_retrieval_started_unix_s'] = time.time()
                trace = laser.call(
                    "read_wide_scan", timeout=60
                )
                result['native_retrieval_finished_unix_s'] = time.time()

                self.emit('phase', name='Raw file writing / scientific QC')
                path = self.store.save_trace(
                    number,
                    "TOPTICA_WideScan",
                    trace
                )

                result["native_file"] = path.name
                result["native_samples"] = len(
                    trace["data"]["x"]
                )
                result['native_channels'] = trace['channels']
                result['native_keys'] = list(trace['data'])
                result['raw_acquisition'] = 'captured'
                quality_error = ''
                try:
                    coverage_report = {}
                    validate_trace(trace, before['toptica'], coverage_report)
                    from photonlab.analysis.wavelength import prepare_wavelength
                    channel = lambda label, unit: next(k for k, ch in trace['channels'].items() if ch == {'name': label, 'unit': unit})
                    _, _, result['wavelength_qc_diagnostics'] = prepare_wavelength(
                        trace['data'][channel('CTL Wavelength', 'nm')], trace['data'][channel('Fine In 1', 'V')])
                    result['wavelength_qc_diagnostics'].update(coverage_report)
                except ValueError as exc:
                    quality_error = str(exc)
                result['scientific_qc'] = {'accepted': not bool(quality_error), 'reason': quality_error,
                                           'policy': 'ordered-forward-v1'}
                result['analysis_eligible'] = not bool(quality_error)
                new_digest = hashlib.sha256(json.dumps(trace, sort_keys=True).encode()).hexdigest()
                if old_digest is not None and new_digest == old_digest:
                    raise RuntimeError('Recorder content unchanged; freshness not established')

                result["settings_after"] = self.snapshot()
                result['motion_hints'] = observed_motion_intervals(result['observed_scan_states'], initial['scan-begin'], initial['scan-end'])
                if normalized_settings(result['settings_after']) != normalized_settings(before):
                    raise RuntimeError('Instrument settings changed during acquisition')
                result['validation'] = {
                    'accepted': not bool(quality_error), 'scan_activation_observed': seen_active,
                    'recorder_content_changed': old_digest is None or new_digest != old_digest,
                    'native_coverage_checked': not bool(quality_error),
                    'freshness_evidence': 'scan activation and changed/previously empty recorder; hardware validation pending',
                    'digital_window': 'includes return; not wavelength-aligned',
                    'calibration': 'raw voltage; no voltage-to-power conversion applied',
                    'synchronization': 'host timestamps; no hardware synchronization',
                }

                status = (
                    "aborted"
                    if self.abort_requested.is_set()
                    else "complete"
                )


            except InterruptedError as exc:
                status = "aborted"
                result["error"] = str(exc)

            except Exception as exc:
                status = "failed"
                result["error"] = str(exc)

            finally:

                if scan_attempted and not scan_finished:
                    try:
                        laser.call("stop_scan", timeout=5)
                    except Exception as exc:
                        result["stop_error"] = str(exc)

                for name, recorder in recorders.items():
                    try:
                        result[name] = recorder.stop()

                        if result[name]["error"]:
                            status = "failed"

                    except Exception as exc:
                        status = "failed"
                        result[name + "_error"] = str(exc)

                self.emit('phase', name='Metadata finalization')
                self.store.finalize(
                    number,
                    status,
                    result
                )
                if status == 'complete' and result.get('analysis_eligible', False):
                    self.emit('sweep_saved', acquisition_id=number, trace=trace)

                self.emit(
                    "sweep_finished",
                    acquisition_id=number,
                    status=status,
                    result=result
                )

            if status != "complete" or result.get("analysis_eligible") is False:
                break

        self.emit("series_finished")
