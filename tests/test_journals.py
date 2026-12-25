import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from src.fetchers import journals

BODY = json.dumps({"message": {"items": [{"DOI": "10.1/A", "title": ["T"]}]}}).encode()
JOURNALS = [("a", "1111-1111", "Journal A"), ("b", "2222-2222", "Journal B")]


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("u", code, "err", {}, None)


@patch.object(journals.logger, "warning")
@patch.object(journals.time, "sleep")
@patch.object(journals, "_CROSSREF_JOURNALS", JOURNALS)
class TestFetchAllJournals(unittest.TestCase):
    def fetch(self, responder) -> tuple[list[dict], list[str]]:
        urls: list[str] = []

        def urlopen(req, timeout):
            urls.append(req.full_url)
            result = responder(req.full_url, len(urls))
            if isinstance(result, Exception):
                raise result
            return io.BytesIO(result)

        with patch.object(journals.urllib.request, "urlopen", urlopen):
            return journals.fetch_all_journals("me@example.org"), urls

    def test_timeout_then_success_is_retried(self, _sleep, _warn):
        papers, urls = self.fetch(lambda _, n: TimeoutError("slow") if n == 1 else BODY)
        self.assertEqual(len(papers), 2)
        self.assertEqual(len(urls), 3)

    def test_journal_that_keeps_failing_is_skipped(self, _sleep, _warn):
        papers, urls = self.fetch(lambda u, _: http_error(503) if "1111" in u else BODY)
        self.assertEqual([p["source"] for p in papers], ["b"])
        self.assertEqual(len(urls), 4)

    def test_all_journals_failing_raises(self, _sleep, _warn):
        with self.assertRaises(ConnectionError):
            self.fetch(lambda *_: TimeoutError("slow"))

    def test_wrong_issn_fails_loudly_without_retry(self, sleep, _warn):
        with self.assertRaises(urllib.error.HTTPError):
            self.fetch(lambda *_: http_error(404))
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
