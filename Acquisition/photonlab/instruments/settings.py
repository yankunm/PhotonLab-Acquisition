"""Read-first capabilities and deliberate writes; no automatic rollback or zeroing."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class SettingSpec:
    key: str
    label: str
    kind: str = 'float'
    unit: str = ''
    minimum: float = None
    maximum: float = None
    source: str = ''

    def validate(self, value):
        if self.kind == 'bool':
            if type(value) is not bool:
                raise ValueError(self.label + ': expected true/false')
            return value
        if self.kind == 'int' and type(value) is not int:
            raise ValueError(self.label + ': expected an integer')
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(self.label + ': expected a finite number')
        if self.minimum is not None and value < self.minimum or self.maximum is not None and value > self.maximum:
            raise ValueError(f'{self.label}: outside supported range [{self.minimum}, {self.maximum}]')
        return int(value) if self.kind == 'int' else float(value)


class SettingsApplicationError(RuntimeError):
    def __init__(self, cause, applied, actual, attempted=None):
        self.applied, self.actual, self.attempted = list(applied), actual, attempted
        self.communication_uncertain = attempted is not None
        super().__init__(f'Settings apply failed: {cause}. Verified writes: {self.applied or "none"}; '
                         f'last attempted: {attempted}. That write may have applied. '
                         'Read actual values before retrying; no automatic rollback was attempted.')


def validate_request(proposed, specs):
    if not isinstance(proposed, dict) or not proposed:
        raise ValueError('No proposed changes')
    allowed = {spec.key: spec for spec in specs}
    unknown = set(proposed) - set(allowed)
    if unknown:
        raise ValueError('Read-only, unsupported or unavailable settings: ' + ', '.join(sorted(unknown)))
    return {key: allowed[key].validate(value) for key, value in proposed.items()}


def verify_value(key, wanted, actual):
    if isinstance(wanted, bool):
        if actual not in (False, True, 0, 1) or bool(actual) != wanted:
            raise RuntimeError(f'{key}: boolean readback differs')
    elif isinstance(wanted, int):
        if isinstance(actual, bool) or actual != wanted:
            raise RuntimeError(f'{key}: integer readback differs')
    elif isinstance(actual, bool) or not isinstance(actual, (float, int)) or not math.isfinite(actual) or not math.isclose(wanted, actual, rel_tol=1e-6, abs_tol=1e-9):
        raise RuntimeError(f'{key}: requested {wanted}, read back {actual}')


def apply_verified(proposed, specs, read, write, validate_coupled=None):
    values = validate_request(proposed, specs)  # validate everything before the first write
    before = read()
    if validate_coupled:
        validate_coupled(dict(before, **values), values)
    applied, actual, attempted, warnings = [], before, None, []
    try:
        for key, value in values.items():
            verify_value_type = before.get(key)
            if not isinstance(verify_value_type, (float, int, bool)) or not math.isfinite(verify_value_type):
                raise ValueError(key + ': actual readback unavailable')
        for key, value in values.items():
            if before[key] == value:
                continue
            attempted = key
            status = write(key, value)
            if isinstance(status, int) and status > 0:
                warnings.append(f'{key}: manufacturer warning status {status}')
            actual = read()
            verify_value(key, value, actual.get(key))
            applied.append(key)
        for key, value in values.items():
            verify_value(key, value, actual.get(key))
        return dict(actual=actual, applied=applied, requested=values, warnings=warnings)
    except Exception as exc:
        from photonlab.acquisition.worker import uncertain_communication
        if uncertain_communication(exc):
            actual = {'readback_unavailable': True}
        else:
            try:
                actual = read()
            except Exception:
                actual = {'readback_unavailable': True}
        raise SettingsApplicationError(str(exc), applied, actual, attempted) from exc
