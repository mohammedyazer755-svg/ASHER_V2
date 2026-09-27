from __future__ import annotations

import unittest

from tests.benchmark_spoken_tasks import word_error_rate


class SpokenBenchmarkTests(unittest.TestCase):
    def test_word_error_rate_counts_substitution_insertion_and_deletion(self):
        self.assertEqual(word_error_rate("open calculator", "open calculator"), 0.0)
        self.assertEqual(word_error_rate("open calculator", "open calendar now"), 1.0)


if __name__ == "__main__":
    unittest.main()
