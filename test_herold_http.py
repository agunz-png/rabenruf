"""Offline network resilience tests; no live requests."""
import http.client
import io
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from herold_http import read_json_retry, TransientReadError


class ReadRetryTests(unittest.TestCase):
    def setUp(self):
        self.request = urllib.request.Request("https://example.org/approved")
        self.urlopen = self.enterContext(patch("herold_http.urllib.request.urlopen"))
        self.sleep = self.enterContext(patch("herold_http.time.sleep"))

    def http_error(self, status):
        return urllib.error.HTTPError(self.request.full_url, status, "fixture", {}, None)

    def test_502_then_success(self):
        self.urlopen.side_effect = [self.http_error(502), io.BytesIO(b'[{"status":"approved"}]')]
        self.assertEqual(read_json_retry(self.request), [{"status": "approved"}])
        self.assertEqual(self.urlopen.call_count, 2)
        self.sleep.assert_called_once_with(2)

    def test_disconnect_then_success(self):
        self.urlopen.side_effect = [http.client.RemoteDisconnected("fixture"), io.BytesIO(b'[]')]
        self.assertEqual(read_json_retry(self.request), [])
        self.assertEqual(self.urlopen.call_count, 2)

    def test_persistent_502_is_not_an_empty_list(self):
        self.urlopen.side_effect = self.http_error(502)
        with self.assertRaises(TransientReadError):
            read_json_retry(self.request)
        self.assertEqual(self.urlopen.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)

    def test_nontransient_error_not_swallowed(self):
        self.urlopen.side_effect = self.http_error(401)
        with self.assertRaises(urllib.error.HTTPError):
            read_json_retry(self.request)
        self.assertEqual(self.urlopen.call_count, 1)

    def test_invalid_json_not_retried(self):
        self.urlopen.return_value = io.BytesIO(b'not JSON')
        with self.assertRaises(ValueError):
            read_json_retry(self.request)
        self.assertEqual(self.urlopen.call_count, 1)


if __name__ == "__main__":
    unittest.main()
