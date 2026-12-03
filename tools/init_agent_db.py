"""Initialize a separate StudyAgent database; never touches StudyTask data."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studyagent.db import Store

parser = argparse.ArgumentParser()
parser.add_argument("path",nargs="?",default=str(ROOT/"instance"/"studyagent.db"))
parser.add_argument("--sql",help="Write a reproducible SQLite schema/sample SQL dump")
args = parser.parse_args()
store = Store(args.path)
if args.sql:
    with store.connect() as db:
        sql="\n".join(db.iterdump())+"\n"
    Path(args.sql).write_text(sql,encoding="utf-8")
print("Initialized StudyAgent schema and Appendix C sample assignments.")
