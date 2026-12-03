"""Reproduce unit/contract tests; keep these distinct from live model evaluation."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "agent" / "verification"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OUTPUT.mkdir(parents=True,exist_ok=True)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    with tempfile.TemporaryDirectory(prefix="studyagent-tests-") as tmp:
        result = subprocess.run(
            [sys.executable,"-m","pytest","tests","agent_tests","-v","-p","no:cacheprovider",
             "--basetemp",str(Path(tmp)/"run"),f"--junitxml={OUTPUT / 'unit-tests.xml'}"],
            cwd=ROOT,env=env,capture_output=True,encoding="utf-8",errors="replace",
        )
    (OUTPUT / "unit-tests.txt").write_text(result.stdout+result.stderr,encoding="utf-8")
    cases=ET.parse(OUTPUT / "unit-tests.xml").findall(".//testcase")
    summary={"verified_at":datetime.now(timezone.utc).isoformat(),"python":platform.python_version(),
             "tests":len(cases),"failures":sum(c.find("failure") is not None for c in cases),
             "errors":sum(c.find("error") is not None for c in cases),
             "skipped":sum(c.find("skipped") is not None for c in cases),
             "exit_code":result.returncode,
             "scope":"Local unit, real SQLite, Flask and mocked HTTP contract tests; NOT real-model Appendix C pass rate."}
    (OUTPUT / "unit-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(result.stdout)
    print(json.dumps(summary,ensure_ascii=False))
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
