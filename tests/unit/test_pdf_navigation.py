"""Run the navigation integration suite with its own QApplication."""

import subprocess
import sys
import unittest


class TestPdfNavigation(unittest.TestCase):
    def test_qt_preview_navigation_in_isolated_process(self):
        # Older widget tests create QApplication([]); Chromium requires argv[0].
        result = subprocess.run([sys.executable, "-m", "unittest", "tests.integration.test_pdf_navigation_gui"],
                                capture_output=True, text=True, errors="replace", timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
