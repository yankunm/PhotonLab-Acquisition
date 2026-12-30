"""Order-first QC; never sort until forward-order evidence passes."""
import numpy as np


def prepare_wavelength(x, y, fluctuation_bound_nm=0., bound_evidence='', set_wavelength=None):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if x.ndim != 1 or x.shape != y.shape or len(x) < 3 or not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
        raise ValueError('Incomplete or nonfinite native spectrum')
    bound = float(fluctuation_bound_nm)
    if not np.isfinite(bound) or bound < 0 or (bound > 0 and not bound_evidence.strip()):
        raise ValueError('A positive fluctuation bound requires independent uncertainty evidence')
    direction = np.sign(x[-1] - x[0])
    if not direction:
        raise ValueError('No net forward wavelength span; possible return contamination')
    ordered = direction * x
    delta = np.diff(ordered)
    drawdown = np.maximum.accumulate(ordered) - ordered
    diagnostics = dict(raw_samples=len(x), unique_wavelengths=len(np.unique(x)),
                       duplicate_samples=len(x)-len(np.unique(x)), local_reversals=int(np.sum(delta < 0)),
                       maximum_reversal_nm=float(max(0., -np.min(delta))),
                       maximum_drawdown_nm=float(np.max(drawdown)), direction='ascending' if direction > 0 else 'descending',
                       fluctuation_bound_nm=bound, bound_evidence=bound_evidence,
                       policy='ordered-forward-v1; exact-duplicate signal means; raw ordering unchanged')
    if np.any(delta < 0):
        if bound == 0 or np.max(drawdown) > bound:
            raise ValueError('Ordered wavelength reversal exceeds verified fluctuation bound; return contamination or unqualified fluctuations')
        if set_wavelength is None:
            raise ValueError('Fluctuation handling requires an independently monotonic set-wavelength channel')
        command = np.asarray(set_wavelength, float)
        if command.shape != x.shape or not np.all(np.isfinite(command)) or np.any(direction*np.diff(command) < 0) or direction*(command[-1]-command[0]) <= 0:
            raise ValueError('Set-wavelength order does not establish a forward scan')
    # Sorting only here: order checks above already rejected significant return segments.
    unique, inverse, counts = np.unique(x, return_inverse=True, return_counts=True)
    if len(unique) < 3:
        raise ValueError('Fewer than three unique actual wavelengths')
    if np.all(counts == 1):
        return unique, y[np.argsort(x)].copy(), diagnostics
    # Normalize before accumulation to avoid overflow when finite signals are large.
    scale = np.max(np.abs(y))
    means = np.bincount(inverse, weights=y/scale if scale else y)/counts
    means *= scale if scale else 1.
    return unique, means, diagnostics
