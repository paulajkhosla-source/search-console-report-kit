from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import gsc_delta as g


ROOT = Path(__file__).resolve().parents[1]
NOW, PREVIOUS = [ROOT / f"examples/Alpine-{m}.zip" for m in ("November", "October")]
HEADER = "Date,Clicks,Impressions,Position\n"
SAMPLE = HEADER + "2026-03-01,1,10,2\n2026-03-02,1,90,4\n"


class Delta(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def read(self, text):
        f = self.root / "Chart.csv"
        f.write_text(text, encoding="utf-8")
        return g.read_period(f)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "gsc_delta.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_demo(self):
        r = g.compare(g.read_period(NOW), g.read_period(PREVIOUS), 3, True)
        self.assertEqual(g.markdown(r), (ROOT / "examples/report.md").read_text(encoding="utf-8"))
        self.assertEqual((r["current"]["clicks"], r["previous"]["clicks"]), (24862, 20998))
        self.assertEqual(r["pages"]["gains"][0]["change"], 986)
        self.assertEqual(r["queries"]["losses"][0]["change"], -189)
        self.assertEqual(r["warnings"], [])

    def test_cli_json_privacy(self):
        r = self.run_cli(NOW, PREVIOUS, "--json", "--no-pages")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(set(json.loads(r.stdout)), {"warnings", "current", "previous"})
        self.assertNotIn("alpinesupply.example", r.stdout)
        self.assertNotIn("backpack", r.stdout)

    def test_weighted_position_and_click_rate(self):
        m = g.aggregate(self.read(SAMPLE).days)
        self.assertEqual(m.ctr, 2)
        self.assertAlmostEqual(m.position, 3.8)

    def test_missing_position(self):
        m = g.aggregate(self.read(SAMPLE.replace("90,4", "90,")).days)
        self.assertIsNone(m.position)

    def test_zero_baseline(self):
        a = self.read(HEADER + "2026-02-01,0,0,\n")
        b = self.read(HEADER + "2026-03-01,20,100,2\n")
        self.assertIsNone(g.aggregate(a.days).ctr)
        self.assertIn("| Clicks | 20 | 0 | — |", g.markdown(g.compare(b, a)))

    def test_unmatched_are_not_losses(self):
        a, b = g.Metrics(2, 10, 1), g.Metrics(4, 10, 1)
        r = g.matched({"A": a, "C": b}, {"B": b, "C": a}, 5)
        self.assertEqual((r["matched"], r["current_only"], r["previous_only"]), (1, 1, 1))
        self.assertEqual(r["gains"][0]["change"], 2)
        self.assertFalse(r["losses"])

    def test_warn_about_scope_and_dates(self):
        a = self.read(SAMPLE.replace("-02,", "-03,"))
        b = self.read(HEADER + "2026-03-02,1,100,2\n")
        b.filters["country"] = "Canada"
        self.assertEqual(len(g.compare(a, b)["warnings"]), 4)

    def test_reject_ambiguous_inputs(self):
        for text in [
            SAMPLE.replace("03-01", "02-30"), SAMPLE.replace("03-01", "03-02"),
            SAMPLE.replace("1,10", "-1,10"), SAMPLE.replace("1,10", "11,10"),
            SAMPLE.replace("Date", "Top pages"), SAMPLE.replace("Clicks", "Clicks before"),
            SAMPLE.replace("1,10", "1,extra,10"), SAMPLE.replace("Position", "Clicks"),
            SAMPLE.replace("90,4", "90,NaN"), "Date,Clicks,Impressions\n",
        ]:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    self.read(text)

    def test_never_extract(self):
        f = self.root / "archive.zip"
        with ZipFile(f, "w") as z:
            z.writestr("../bad.csv", SAMPLE)
            z.writestr("nested/Chart.csv", SAMPLE)
        self.assertEqual(len(g.read_period(f).days), 2)
        self.assertEqual(list(self.root.iterdir()), [f])

    def test_reject_duplicate_tables(self):
        f = self.root / "archive.zip"
        with ZipFile(f, "w") as z:
            z.writestr("Report A/chart.csv", SAMPLE)
            z.writestr("Report B/chart.csv", SAMPLE)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            g.read_period(f)

    def test_labels_cannot_break_html(self):
        self.assertEqual(g.cell("<img>|"), "<code>&lt;img&gt;&#124;</code>")

    def test_friendly_cli_failure(self):
        for data in (b"\xff", b"not a zip"):
            bad = self.root / "broken.zip"
            bad.write_bytes(data)
            r = self.run_cli(bad, PREVIOUS)
            self.assertEqual(r.returncode, 2)
            self.assertIn("Import failed", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertFalse(r.stdout)


if __name__ == "__main__":
    unittest.main()
