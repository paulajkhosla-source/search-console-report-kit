import json
from pathlib import Path
import subprocess
import sys
import unittest
from fractions import Fraction

import gsc_delta as g


ROOT = Path(__file__).resolve().parents[1]
NOW, PREVIOUS = [ROOT / f"examples/Alpine-{m}.zip" for m in ("November", "October")]


class Breakdown(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "gsc_delta.py"), NOW, PREVIOUS, *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_public_example_and_json(self):
        run = self.invoke("--breakdown", "--paths-only", "--top", "3")
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout, (ROOT / "examples/click-changes.md").read_text(encoding="utf-8"))
        self.assertNotIn("https://", run.stdout)
        self.assertIn("-341 | +487 | -828 |", run.stdout)
        data = json.loads(self.invoke("--json", "--breakdown", "--paths-only", "--queries").stdout)
        self.assertEqual(data["click_breakdown"], {"from_impressions": 2648, "from_ctr": 1216})
        self.assertEqual(data["pages"]["losses"][0]["label"], "/collections/rain-jackets")
        self.assertNotIn("paths_only", data["queries"])
        self.assertNotIn("alpinesupply.example", json.dumps(data))
        for dim in ["queries", "pages"]:
            for item in data[dim]["gains"] + data[dim]["losses"]:
                self.assertEqual(sum(item["click_breakdown"].values()), item["change"])

    def test_unavailable_rate(self):
        self.assertIsNone(g.click_breakdown(g.Metrics(0, 0, None), g.Metrics(1, 8, None)))
        z, a = g.Metrics(0, 0, None), g.Metrics(6, 10, None)
        r = g.matched({"a": a}, {"a": z}, 5, breakdown=True)
        self.assertIsNone(r["gains"][0]["click_breakdown"])
        self.assertEqual(g.click_breakdown(g.Metrics(0, 20, None), a),
                         {"from_impressions": 3, "from_ctr": -9})

    def test_independent_fraction_accounting(self):
        for i in [1, 2, 3, 10, 31, 301, 10**11]:
            for j in [1, 2, 3, 13, 50, 231, 10**11]:
                for n in [0, 1, i//2, i]:
                    for m in [0, 1, j//2, j]:
                        a, b = g.Metrics(n, i, None), g.Metrics(m, j, None)
                        result, reverse = g.click_breakdown(b, a), g.click_breakdown(a, b)
                        first = Fraction(j*n, i) - n
                        last = m - Fraction(i*m, j)
                        self.assertLessEqual(abs(result["from_impressions"] - (first+last)/2), Fraction(1, 2))
                        self.assertEqual(sum(result.values()), m-n)
                        self.assertEqual(reverse, {k: -v for k, v in result.items()})

    def test_matched_on_original_urls(self):
        a, b = g.Metrics(6, 99, None), g.Metrics(12, 123, None)
        x = "https://account.example/report?customer=PRIVATE1"
        y = "https://account.example/report?customer=PRIVATE2#PRIVATE3"
        out = g.matched({x: a, y: b}, {x: b, y: a}, 5, paths_only=True, breakdown=True)
        self.assertEqual(out["matched"], 2)
        self.assertEqual(out["gains"][0]["change"], 6)
        self.assertEqual(out["losses"][0]["change"], -6)
        self.assertNotIn("PRIVATE", json.dumps(out))
        self.assertNotIn("account.example", json.dumps(out))
        for text in ["https://[bad", "https://", "short", "mailto:private@example.com"]:
            self.assertIn("omitted", g.display_path(text))

    def test_no_pages_and_backward_compatibility(self):
        self.assertNotIn("click_breakdown", self.invoke("--json").stdout)
        data = json.loads(self.invoke("--breakdown", "--json", "--no-pages").stdout)
        self.assertEqual(set(data), {"current", "previous", "warnings", "click_breakdown"})
        self.assertEqual(self.invoke("--paths-only", "--no-pages").returncode, 2)


if __name__ == "__main__":
    unittest.main()
