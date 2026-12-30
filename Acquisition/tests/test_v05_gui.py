import unittest
from unittest.mock import patch
from PyQt5 import QtWidgets, QtCore
import tests.test_v04_gui as harness


class OverlayPollingTests(unittest.TestCase):
    def setUp(self):harness.RefinedGuiTests.setUp(self)

    def test_advanced_cancel_restores_every_field(self):
        original=self.window.interval.value();self.window.advanced.click()
        self.assertTrue(self.window.advanced_dialog.isVisible())
        self.window.interval.setValue(.7);self.window.advanced_dialog.reject()
        self.assertEqual(self.window.interval.value(),original)

    def test_advanced_apply_keeps_values(self):
        self.window.advanced.click();self.window.interval.setValue(.7);self.window.advanced_dialog.accept()
        self.assertEqual(self.window.interval.value(),.7)

    def test_advanced_cannot_open_during_acquisition(self):
        self.controller.running=True;self.window.advanced_dialog.open_review()
        self.assertFalse(self.window.advanced_dialog.isVisible());self.controller.running=False

    def test_instrument_overview_singleton_no_writes(self):
        self.connect(('toptica',));panel=self.window.panels['toptica'];device=self.controller.workers['toptica'].device
        before=list(device.calls);dialog=panel.settings_window
        panel.details_button.click();panel.details_button.click()
        self.assertIs(dialog,panel.settings_window);self.assertTrue(dialog.isVisible())
        self.assertEqual(before,device.calls);dialog.reject()

    def test_overlay_does_not_resize_main_graphs(self):
        self.window.resize(1366,768);self.window.show();QtWidgets.QApplication.processEvents()
        height=self.window.spectrum.height();self.window.advanced.click();QtWidgets.QApplication.processEvents()
        self.assertEqual(self.window.spectrum.height(),height);self.window.advanced_dialog.reject()

    def test_repeated_idle_polling_never_disables_ready_start(self):
        self.connect(('toptica',));self.destination();self.window.mode.setCurrentText('TOPTICA Wide Scan');self.controller.update_ready()
        self.assertTrue(self.window.start_button.isEnabled())
        with patch.object(self.window.start_button,'setEnabled',wraps=self.window.start_button.setEnabled) as enabled:
            for _ in range(12):
                self.controller.refresh_all();self.wait(lambda:not self.controller.polling)
                self.assertTrue(self.window.start_button.isEnabled())
            self.assertFalse(any(call.args==(False,) for call in enabled.call_args_list))

    def test_pending_explicit_operation_still_blocks_start(self):
        self.connect(('toptica',));self.destination();self.window.mode.setCurrentText('TOPTICA Wide Scan')
        self.controller.pending.add('toptica');self.controller.update_ready()
        self.assertFalse(self.window.start_button.isEnabled());self.controller.pending.clear()

    def test_no_history_has_no_optional_warning(self):
        self.connect(('toptica',));self.destination();self.window.mode.setCurrentText('TOPTICA Wide Scan')
        device=self.controller.workers['toptica'].device;old=device.read_settings
        def unknown():
            value=old();value['recorder:inputs:channel1:signal']={'error':'unavailable'};return value
        with patch.object(device,'read_settings',side_effect=unknown), patch.object(QtWidgets.QDialog,'exec_',return_value=QtWidgets.QDialog.Rejected):
            self.controller.preflight();self.wait(lambda:not self.controller.confirming)
        self.assertFalse(getattr(self.window,'compatibility_warning',''))
