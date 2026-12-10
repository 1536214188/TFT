import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app_window import browser_command, chromium_candidates

class AppWindowTest(unittest.TestCase):
    def test_only_supported_local_browser_and_app_url(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', {'ProgramFiles':d, 'ProgramFiles(x86)':d,'LOCALAPPDATA':d}):
            options = list(chromium_candidates())
            self.assertTrue(options)
            self.assertTrue(all(p.is_absolute() and p.name in {'msedge.exe','chrome.exe'} for p in options))
            args = browser_command(options[0], 'http://127.0.0.1:49123/', Path(d)/'isolated')
            self.assertIn('--app=http://127.0.0.1:49123/', args)
            self.assertTrue(any(x.startswith('--user-data-dir=') for x in args))
            self.assertFalse(any('remote-debugging' in x for x in args))
            popup = browser_command(options[0], 'http://127.0.0.1:49123/opgg', Path(d)/'companion')
            self.assertIn('--window-size=516,689', popup)
            mini = browser_command(options[0], 'http://127.0.0.1:49123/mini', Path(d)/'mini')
            self.assertIn('--window-size=340,420', mini)
            for url in ['https://example.com', 'http://127.0.0.1:49123/p?q=1', 'http://localhost:49123/']:
                with self.assertRaises(ValueError):
                    browser_command(options[0], url, Path(d))
