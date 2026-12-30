"""Display-only extrema envelope retaining native extremum wavelengths and tails."""
import numpy as np
from PyQt5 import QtCore


def peak_envelope(x, y, max_points=6000):
    x, y = np.asarray(x), np.asarray(y)
    if len(x) <= max_points:
        return x, y
    stride = int(np.ceil(len(x) / max(1, max_points // 2)))
    full = len(x) // stride
    blocks = y[:full * stride].reshape(full, stride)
    offsets = np.arange(full) * stride
    indexes = np.column_stack((offsets + np.argmin(blocks, axis=1), offsets + np.argmax(blocks, axis=1))).ravel()
    tail = y[full * stride:]
    if len(tail):
        indexes = np.r_[indexes, full * stride + np.argmin(tail), full * stride + np.argmax(tail)]
    indexes = np.unique(np.r_[0, indexes, len(x) - 1])
    return x[indexes], y[indexes]


def plot_native(plot, x, y, **kwargs):
    x, y = np.asarray(x), np.asarray(y)
    if len(x) > 1 and np.all(np.diff(x) < 0):
        x, y = x[::-1], y[::-1]
    monotonic = len(x) > 1 and np.all(np.diff(x) > 0)
    display_x, display_y = peak_envelope(x, y) if monotonic else (x, y)
    curve = plot.plot(display_x, display_y, **kwargs)
    curve.native_data = x, y, monotonic
    if not getattr(plot, '_native_envelope_installed', False):
        plot._native_envelope_installed = True
        def refresh(*args):
            view = plot.getViewBox()
            low, high = view.viewRange()[0]
            auto = view.autoRangeEnabled()[0]
            for item in plot.listDataItems():
                if not hasattr(item, 'native_data'):
                    continue
                native_x, native_y, ordered = item.native_data
                if not ordered:
                    continue
                start, end = (0, len(native_x)) if auto else (
                    max(0, int(np.searchsorted(native_x, low)) - 1),
                    min(len(native_x), int(np.searchsorted(native_x, high, side='right')) + 1))
                dx, dy = peak_envelope(native_x[start:end], native_y[start:end], max(1000, int(plot.width() * 3)))
                item.setData(dx, dy)
        plot.getViewBox().sigXRangeChanged.connect(refresh)
    return curve


def band_envelope(x, low, high):
    low_x, _ = peak_envelope(x, low, 6000)
    high_x, _ = peak_envelope(x, high, 6000)
    indexes = np.unique(np.r_[np.searchsorted(x, low_x), np.searchsorted(x, high_x)])
    return x[indexes], low[indexes], high[indexes]


def render_overlays(window, native, enabled=True):
    generation = getattr(window, '_statistics_generation', 0) + 1
    window._statistics_generation = generation
    window.rendering_statistics = False
    if not enabled:
        return
    native = native[-100:]
    def draw(index):
        x, y = native[index]
        curve = plot_native(window.stats_spectrum, x, y, pen=(100, 160, 230, 65),
                            name='Individual sweeps' if index == 0 else None)
        curve.setZValue(-2)
    if len(native) <= 20:
        for index in range(len(native)):
            draw(index)
        return
    window.rendering_statistics = True
    position = [0]
    def chunk():
        if generation != window._statistics_generation or getattr(window, '_closing', False):
            return
        if not window.stats_page.isVisible():
            window.rendering_statistics = False
            return
        end = min(len(native), position[0] + 4)
        for index in range(position[0], end):
            draw(index)
        position[0] = end
        if end < len(native):
            QtCore.QTimer.singleShot(10, chunk)
        else:
            window.rendering_statistics = False
    QtCore.QTimer.singleShot(0, chunk)
