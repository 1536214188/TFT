import time
import unittest
from datetime import datetime, timezone
from tft_model import parse_activity


def line(at, text):
    return datetime.fromtimestamp(at / 1000, timezone.utc).strftime('[%Y.%m.%d-%H.%M.%S:000] ') + text

class ActivityTest(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time()) * 1000
        self.found = line(self.now-1000, 'Log: Match found, showing AFK Check Modal')

    def test_detects_fresh_ready_check(self):
        self.assertEqual(parse_activity([self.found], self.now), {'state':'ready','at':self.now-1000})

    def test_expires_pending_snapshot(self):
        self.assertNotEqual(parse_activity([self.found], self.now+120000)['state'], 'ready')

    def test_accepted_or_left_lobby_clears_pending(self):
        for entry in ('Accepted match', 'Match accepted successfully', 'Entering LobbyState[ETFTLobbyState::SocialMode]'):
            self.assertNotEqual(parse_activity([self.found, line(self.now,entry)], self.now)['state'], 'ready')

    def test_requires_timestamp_and_rejects_future_snapshot(self):
        self.assertNotEqual(parse_activity(['Log: Match found, showing AFK Check Modal'], self.now)['state'], 'ready')
        self.assertNotEqual(parse_activity([line(self.now+60000,'Match found, showing AFK Check Modal')], self.now)['state'], 'ready')
