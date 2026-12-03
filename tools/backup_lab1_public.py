"""Read-only backup of PUBLIC StudyTask pages, not a full SQLite backup."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import httpx

ROOT=Path(__file__).resolve().parents[1]
BASE="https://studytask-production-44f96ffe.up.railway.app"


class TaskIds(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()

    def handle_starttag(self,tag,attrs):
        if tag == "a":
            value=dict(attrs).get("href","")
            match=re.fullmatch(r"/task/(\d+)",value)
            if match:
                self.ids.add(int(match[1]))


def main():
    output=ROOT/"instance"/"lab1-public-backup"
    output.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).isoformat()
    with httpx.Client(timeout=30,follow_redirects=False) as client:
        page=client.get(BASE+"/")
        page.raise_for_status()
        (output/"index.html").write_text(page.text,encoding="utf-8")
        parser=TaskIds()
        parser.feed(page.text)
        for task_id in sorted(parser.ids):
            detail=client.get(BASE+f"/task/{task_id}")
            detail.raise_for_status()
            (output/f"task-{task_id}.html").write_text(detail.text,encoding="utf-8")
    (output/"manifest.json").write_text(json.dumps({
        "captured_at":stamp,"base":BASE,"task_ids":sorted(parser.ids),
        "scope":"Read-only public HTML snapshot. NOT a full SQLite backup, no guarantee of hidden/deleted data.",
    },ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Saved {len(parser.ids)} public task details in ignored instance/lab1-public-backup.")


if __name__ == "__main__":
    main()
