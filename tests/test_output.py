import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from push_dns import parse_result_file
from src.config import load_config
from src.models import Node, SpeedResult
from src.output import write_best, write_results


class OutputTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.full = self.root / "full.txt"
        self.results = [
            SpeedResult(Node("139.162.61.198", 443, "SG"), 71.94, 46.67, True, 58.5),
            SpeedResult(Node("172.66.140.58", 443, "HK"), 41.18, 1.52, False, 30.9),
        ]

    def load_prefix(self, settings):
        config = self.root / "config.toml"
        config.write_text(settings, encoding="utf-8")
        return load_config(config).output_prefix

    def test_empty_or_missing_prefix(self):
        for settings in ("", '[output]\nPREFIX = ""', '[output]\nPREFIX = "   "'):
            with self.subTest(settings=settings):
                write_results(self.full, self.results, prefix=self.load_prefix(settings))
                self.assertEqual(self.full.read_text(encoding="utf-8"), (
                    "139.162.61.198:443#SG [高速 71.94ms | 46.67Mbps | 评分58.5]\n"
                    "172.66.140.58:443#HK [41.18ms | 1.52Mbps | 评分30.9]\n"
                ))

    def test_prefix_in_both_outputs_but_not_manual_entries(self):
        prefix = self.load_prefix('[output]\nPREFIX = "  自用\\n线路  "')
        best = self.root / "best.txt"
        extra = self.root / "extra.txt"
        manual = "192.0.2.1:443#HK [手动]\n"
        extra.write_text(manual, encoding="utf-8")
        write_results(self.full, self.results, prefix=prefix)
        write_best(best, self.results, extra, prefix=prefix)
        expected = (
            "139.162.61.198:443#SG [自用 线路 高速 71.94ms | 46.67Mbps | 评分58.5]\n"
            "172.66.140.58:443#HK [自用 线路 41.18ms | 1.52Mbps | 评分30.9]\n"
        )
        self.assertEqual(self.full.read_text(encoding="utf-8"), expected)
        self.assertEqual(best.read_text(encoding="utf-8"), expected + "\n" + manual)

    def test_dns_ignores_metrics_in_prefix(self):
        write_results(self.full, self.results, prefix="[1ms | 100Mbps | 评分99]")
        entries = parse_result_file(self.full)
        self.assertEqual(
            [(e["latency_ms"], e["speed_mbps"], e["score"]) for e in entries],
            [(71.94, 46.67, 58.5), (41.18, 1.52, 30.9)],
        )

    def test_dns_accepts_legacy_labels_and_missing_metrics(self):
        self.full.write_text(
            "192.0.2.1:443#HK [优选高速 50.0ms | 100.0Mbps | 评分85.2]\n"
            "192.0.2.2:443#HK [30ms | 8Mbps]\n"
            "192.0.2.3:443#HK [3Mbps]\n",
            encoding="utf-8",
        )
        entries = parse_result_file(self.full)
        self.assertEqual(
            [(e["latency_ms"], e["speed_mbps"], e["score"]) for e in entries],
            [(50.0, 100.0, 85.2), (30.0, 8.0, None), (float("inf"), 3.0, None)],
        )
