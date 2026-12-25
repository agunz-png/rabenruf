"""Offline regression tests for the Herold cancellation scanner."""
import unittest
import http.client
from datetime import date
from unittest.mock import MagicMock, patch

import herold_absagen


class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 9)


class CancellationScannerTest(unittest.TestCase):
    def setUp(self):
        self.row = {
            "event_id": "test-enter-2027",
            "event": {
                "name": "Mittelaltermarkt Enter",
                "city": "Derendingen",
                "start": "2027-06-19",
                "end": "2027-06-20",
                "website": "https://example.org/enter",
            },
        }
        clock = patch.object(herold_absagen, "date", FixedDate)
        self.addCleanup(clock.stop)
        clock.start()
        network = patch.object(herold_absagen.urllib.request, "urlopen")
        self.addCleanup(network.stop)
        self.urlopen = network.start()
        self.response = MagicMock()
        self.response.status = 200
        self.response.headers = {"Content-Type": "text/html"}
        self.urlopen.return_value.__enter__.return_value = self.response

    def scan(self, notice):
        self.response.read.return_value = f"<p>{notice}</p>".encode("utf-8")
        return herold_absagen.scan_event(self.row)

    def test_same_edition_with_explicit_evidence_returns_candidate(self):
        notice = "Der Mittelaltermarkt Enter in Derendingen 2027 ist abgesagt."
        candidate = self.scan(notice)
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["event_id"], "test-enter-2027")
        self.assertEqual(candidate["source_url"], "https://example.org/enter")
        self.assertIn(notice, candidate["evidence"])

    def test_rejects_wrong_year(self):
        self.assertIsNone(self.scan(
            "Der Mittelaltermarkt Enter in Derendingen 2026 ist abgesagt."
        ))

    def test_rejects_wrong_town(self):
        self.assertIsNone(self.scan(
            "Der Mittelaltermarkt Enter in Solothurn 2027 ist abgesagt."
        ))

    def test_rejects_wrong_event(self):
        self.assertIsNone(self.scan(
            "Der Weihnachtsmarkt in Derendingen 2027 ist abgesagt."
        ))

    def test_requires_explicit_cancellation(self):
        self.assertIsNone(self.scan(
            "Zum Mittelaltermarkt Enter in Derendingen 2027 folgen Details."
        ))

    def test_skips_event_already_cancelled_without_fetching(self):
        self.row["event"]["status"] = "cancelled"
        self.assertIsNone(self.scan(
            "Der Mittelaltermarkt Enter in Derendingen 2027 ist abgesagt."
        ))
        self.urlopen.assert_not_called()


    def test_disconnect_does_not_block_second_event(self):
        broken = {**self.row, "event_id": "broken", "event": {**self.row["event"], "website": "https://example.org/broken"}}
        self.response.read.return_value = b"<p>Der Mittelaltermarkt Enter in Derendingen 2027 ist abgesagt.</p>"
        def fetch(request, **kwargs):
            if request.full_url.endswith("/broken"):
                raise http.client.RemoteDisconnected("fixture")
            return self.urlopen.return_value
        self.urlopen.side_effect = fetch
        detections, failures = herold_absagen.scan_rows([broken, self.row])
        self.assertEqual([item["event_id"] for item in detections], ["test-enter-2027"])
        self.assertEqual(failures, [("broken", "RemoteDisconnected")])

    def test_unreadable_approved_feed_submits_nothing(self):
        with patch.object(herold_absagen, "read_json", side_effect=herold_absagen.TransientReadError("fixture")), patch.object(herold_absagen, "scan_rows") as scan:
            herold_absagen.main()
            scan.assert_not_called()
        self.urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
