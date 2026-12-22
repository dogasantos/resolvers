import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build  # noqa: E402


def result(ip, verdict="clean", latency=50, rate=1.0):
    ok = verdict == "clean"
    return {
        "resolver": ip, "ok": ok, "verdict": verdict,
        "latency_ms": latency, "latency_min_ms": latency, "latency_max_ms": latency,
        "latency_mean_ms": latency, "success_rate": rate,
    }


class ParseCandidates(unittest.TestCase):
    def test_keeps_only_global_ipv4(self):
        text = "\n".join([
            "8.8.8.8", "  1.1.1.1  ", "# comment", "", "10.0.0.1", "192.168.1.1",
            "127.0.0.1", "0.0.0.0", "224.0.0.1", "2001:4860:4860::8888",
            "not-an-ip", "9.9.9.9 # trailing note", "100.64.0.1",
        ])
        self.assertEqual(build.parse_candidates(text), ["8.8.8.8", "1.1.1.1", "9.9.9.9"])


class Summarize(unittest.TestCase):
    def test_orders_clean_by_latency_and_counts_verdicts(self):
        rs = [result("2.2.2.2", latency=80), result("1.1.1.1", latency=20),
              result("3.3.3.3", "refused"), result("4.4.4.4", "unreachable")]
        s = build.summarize(rs)
        self.assertEqual([r["resolver"] for r in s["clean"]], ["1.1.1.1", "2.2.2.2"])
        self.assertEqual(s["counts"]["refused"], 1)
        self.assertEqual(s["counts"]["unreachable"], 1)

    def test_fast_list_falls_back_to_the_quickest_perfect_resolvers(self):
        rs = [result(f"8.8.{i // 256}.{i % 256}", latency=300 + i) for i in range(40)]
        rs.append(result("9.9.9.9", latency=250, rate=0.8))  # not perfect: never fast
        s = build.summarize(rs)
        self.assertEqual(len(s["fast"]), build.FAST_MIN)
        self.assertNotIn("9.9.9.9", [r["resolver"] for r in s["fast"]])


class Floor(unittest.TestCase):
    def test_floor(self):
        self.assertEqual(build.publish_floor(0), 100)
        self.assertEqual(build.publish_floor(2311), 924)


class Run(unittest.TestCase):
    def run_build(self, root, results, previous=0):
        res_file = root / "res.json"
        res_file.write_text("\n".join(__import__("json").dumps(r) for r in results))
        if previous:
            (root / "resolvers.txt").write_text("".join(f"5.5.{i // 256}.{i % 256}\n" for i in range(previous)))
        build.main(["--root", str(root), "--results", str(res_file), "--date", "2026-01-01"])

    def test_publishes_a_healthy_run(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rs = [result(f"8.8.{i // 256}.{i % 256}", latency=10 + i % 90) for i in range(150)]
            self.run_build(root, rs)
            self.assertEqual(len((root / "resolvers.txt").read_text().split()), 150)
            self.assertTrue((root / "resolvers.json").exists())
            self.assertIn(" ms : ", (root / "measurements.txt").read_text())
            self.assertIn(",yes", (root / "history.csv").read_text())

    def test_holds_a_collapsed_run(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.run_build(root, [result("8.8.8.8")], previous=1000)
            self.assertEqual(len((root / "resolvers.txt").read_text().split()), 1000)
            self.assertIn(",held", (root / "history.csv").read_text())


if __name__ == "__main__":
    unittest.main()
