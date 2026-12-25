"""Files are read and written as UTF-8 whatever the platform's default encoding is."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from indicbankbench.harness import prompt, tools  # noqa: E402
from indicbankbench.tests.core.test_analysis import write_run  # noqa: E402

# The closing quote has a byte that cp1252 cannot decode; the rupee sign decodes to the wrong text.
TEXT = "₹5,000 — “fixed deposit”"
SETUP = {"current_date": "2026-01-01", "current_time": "10:00", "login_context": {}}

# Runs under a non-UTF-8 default encoding. Prints ASCII-only JSON.
CHILD = """
import argparse, contextlib, io, json, sys
from pathlib import Path
from indicbankbench.harness import analysis, cli, prompt, tools

tmp = Path(sys.argv[1])
analysis.RESULTS_ROOT = tmp
with contextlib.redirect_stdout(io.StringIO()):
    cli.cmd_compare(argparse.Namespace(run_ids=["a"], out=str(tmp / "out.md")))
print(json.dumps({
    "case": cli._load_case(tmp / "case.json"),
    "offenders": list(cli.preflight_tool_names([tmp / "case.json"])),
    "prompt": prompt.render_system_prompt(json.loads(sys.argv[2]), []),
    "schemas": tools.load_model_schemas(),
    "spec": tools.load_tool_definitions()[0],
}))
"""


class NonUtf8DefaultEncoding(unittest.TestCase):
    def test_files_are_utf8_under_another_default_encoding(self):
        # Windows then uses its ANSI code page and POSIX uses ASCII.
        env = dict(os.environ, PYTHONUTF8="0", PYTHONCOERCECLOCALE="0", LC_ALL="C")
        with tempfile.TemporaryDirectory() as tmp:
            case = {"case_id": "c1", "note": TEXT, "tools_exposed": ["no_such_tool"]}
            (Path(tmp) / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
            write_run(tmp, "a", ["c1"], {"c1": ["PASS"] * 3}, candidate_model=TEXT)
            child = subprocess.run([sys.executable, "-c", CHILD, tmp, json.dumps(SETUP)],
                                   env=env, cwd=str(ROOT), capture_output=True, text=True)
            self.assertEqual(0, child.returncode, child.stderr)
            seen = json.loads(child.stdout)
            report = (Path(tmp) / "out.md").read_bytes().decode("utf-8")

        self.assertEqual(case, seen["case"])
        self.assertEqual(["no_such_tool"], seen["offenders"])
        self.assertIn(TEXT, report)
        self.assertIn("₹", seen["prompt"])
        self.assertEqual(prompt.render_system_prompt(SETUP, []), seen["prompt"])
        # The parent may share the default encoding, so check the text itself too.
        self.assertIn("—", json.dumps(seen["schemas"], ensure_ascii=False))
        output_schemas = [t.get("output_schema") for t in seen["spec"]["tools"]]  # only in the spec file
        self.assertIn("—", json.dumps(output_schemas, ensure_ascii=False))
        self.assertEqual(tools.load_model_schemas(), seen["schemas"])
        self.assertEqual(tools.load_tool_definitions()[0], seen["spec"])


if __name__ == "__main__":
    unittest.main()
