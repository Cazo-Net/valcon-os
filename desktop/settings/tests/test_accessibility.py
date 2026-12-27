#!/usr/bin/env python3
"""Tests of the help with seeing, hearing and typing: python3 test_accessibility.py. Needs Valcon's files where the image has them, and a display."""
import os
import sys
import tempfile
import unittest
from unittest import mock

home = tempfile.TemporaryDirectory()
os.environ["HOME"] = home.name
os.environ.pop("XDG_CONFIG_HOME", None)
sys.path[:0] = ["/usr/lib/valcon-settings", "/usr/lib/valcon"]
sys.dont_write_bytecode = True

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QSlider, QVBoxLayout, QWidget

app = QApplication([])
import surface
from pages import GROUPS, accessibility


class Names(unittest.TestCase):
    """What a screen reader says about each control."""

    def test_every_control_has_a_name(self):
        window = mock.Mock(modules={}, areas={})
        for _group, kinds in GROUPS:
            for kind in kinds:
                page = kind(window)
                page.set_advanced(True)
                known = {label.buddy() for label in page.findChildren(QLabel)}
                for control in page.findChildren(QAbstractButton) + page.findChildren(QSlider) + page.findChildren(surface.Segments):
                    if control.isVisibleTo(page) and not isinstance(control.parent(), QComboBox):
                        self.assertTrue(control.accessibleName() or getattr(control, "text", str)(), f"{page.title}: {control}")
                for control in page.findChildren(QComboBox):    # their name on Linux is their value
                    self.assertTrue(control in known or control.accessibleDescription(), f"{page.title}: {control.accessibleName()}")

    def test_the_explanation_is_said_too(self):
        row = surface.Row("Tap to click", "One finger.", surface.Switch())
        self.assertEqual((row.control.accessibleName(), row.control.accessibleDescription()), ("Tap to click", "One finger."))
        row.set_note("Two fingers.")
        self.assertEqual(row.control.accessibleDescription(), "Two fingers.")

    def test_words_side_by_side(self):
        row = surface.Row("Place", "", surface.Segments((("left", "Left"), ("right", "Right"))))
        row.control.show_value("left")
        self.assertEqual([part.accessibleName() for part in row.control.parts], ["Left", "Right"])
        heard = []
        row.control.chosen.connect(heard.append)
        row.control.parts[1].click()    # as a screen reader does
        self.assertEqual((heard, row.control.value(), row.control.accessibleDescription()), (["right"], "right", "Right"))
        self.assertEqual({part.focusPolicy() for part in row.control.parts}, {Qt.FocusPolicy.NoFocus})   # one stop for Tab, not two
        row.control.set_options((("up", "Up"),))
        self.assertEqual([part.accessibleName() for part in row.control.parts], ["Up"])


class Seen(unittest.TestCase):
    """What the keyboard reaches looks different, on the main button and a switch that is on too."""

    def test_the_keyboard_shows_where_it_is(self):
        switch = surface.Switch()
        switch.setChecked(True)
        for control in (surface.Button("Go"), surface.Button("Go", main=True), switch):
            window = QWidget()
            QVBoxLayout(window).addWidget(control)
            window.show()
            window.activateWindow()
            QTest.qWait(300)    # a switch slides
            control.clearFocus()
            before = control.grab().toImage()
            control.setFocus(Qt.FocusReason.TabFocusReason)
            QTest.qWait(50)
            self.assertNotEqual(before, control.grab().toImage(), control)

    def test_a_large_card_grows_with_its_words(self):
        card, words = surface.Hero("strike", 100), surface.words("Words that need many lines. " * 12)
        words.setMaximumWidth(200)
        QVBoxLayout(card).addWidget(words)
        card.resize(800, 100)
        card.show()
        QTest.qWait(50)
        self.assertGreaterEqual(words.height(), words.heightForWidth(200))


class Switches(unittest.TestCase):
    def test_kaccess_reads_its_file_again(self):
        with mock.patch.object(accessibility, "write") as write, mock.patch.object(accessibility, "open_app") as start:
            accessibility.set_access("Keyboard", "StickyKeys", True)
            start.assert_not_called()
            accessibility.set_access("ScreenReader", "Enabled", True)
            start.assert_called_once_with("kaccess")
        self.assertEqual(write.call_args.args, ("kaccessrc", "ScreenReader", "Enabled", True))


if __name__ == "__main__":
    unittest.main()
