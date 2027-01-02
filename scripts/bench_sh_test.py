#!/usr/bin/env python3
"""scripts/bench.sh must print the output of a failed step. A silent failure hid the cause in CI."""
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "bench.sh"

FAKE_BLOOD = """#!/usr/bin/env bash
if [ "$1" = "pkg" ] && [ "${FAIL_STEP:-}" = "fetch" ]; then echo "fetch error: no provenance receipt" >&2; exit 3; fi
if [ "$1" = "bench" ] && [ "${FAIL_STEP:-}" = "bench" ]; then echo "bench error: unknown benchmark"; exit 4; fi
if [ "$1" = "bench" ]; then echo '{"ok": true, "benchmarks": []}'; fi
if [ "$1" = "build" ] && [ "${FAIL_STEP:-}" = "build" ]; then echo "build error: clang not found" >&2; exit 5; fi
if [ "$1" = "build" ]; then
  cat > "$5" <<'EOF'
#!/usr/bin/env bash
echo '{"ok": true, "results": [], "yardstick_ns": 1}'
EOF
  chmod +x "$5"
fi
"""


class BenchScriptTest(unittest.TestCase):
    def run_bench(self, fail_step):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "blood"
            fake.write_text(FAKE_BLOOD)
            fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
            env = {**os.environ, "PATH": d + os.pathsep + os.environ["PATH"], "FAIL_STEP": fail_step}
            return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=120)

    def test_a_failed_fetch_prints_its_error(self):
        r = self.run_bench("fetch")
        self.assertEqual(r.returncode, 3)
        self.assertIn("step 'blood pkg fetch' failed with status 3", r.stderr)
        self.assertIn("fetch error: no provenance receipt", r.stderr)

    def test_a_failed_benchmark_run_prints_its_output(self):
        r = self.run_bench("bench")
        self.assertEqual(r.returncode, 4)
        self.assertIn("step 'blood bench' failed with status 4", r.stderr)
        self.assertIn("bench error: unknown benchmark", r.stderr)

    def test_a_failed_build_prints_its_error(self):
        r = self.run_bench("build")
        self.assertEqual(r.returncode, 5)
        self.assertIn("step 'blood build bench.main' failed with status 5", r.stderr)
        self.assertIn("build error: clang not found", r.stderr)

    def test_a_failed_comparison_is_tried_again_and_still_fails(self):
        r = self.run_bench("")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("bench: FAIL"), 3)
        self.assertIn("bench: attempt 2 of 3 failed", r.stderr)


if __name__ == "__main__":
    unittest.main()
