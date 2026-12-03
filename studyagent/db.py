"""SQLite storage; every visitor has separate tasks, conversations and receipts."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def uid():
    return uuid.uuid4().hex


class BusyError(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.sample = json.loads((ROOT / "sample_data.json").read_text(encoding="utf-8"))
        with self.connect(write=True) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS assignments(
                  id INTEGER PRIMARY KEY, title TEXT NOT NULL, course TEXT NOT NULL,
                  due_at TEXT NOT NULL, status TEXT NOT NULL, description TEXT NOT NULL,
                  estimated_minutes INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS visitors(
                  id TEXT PRIMARY KEY, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS tasks(
                  id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL,
                  title TEXT NOT NULL, course TEXT NOT NULL, due_at TEXT NOT NULL,
                  priority TEXT NOT NULL CHECK(priority IN ('高','中','低')),
                  status TEXT NOT NULL CHECK(status IN ('待完成','进行中','已完成')),
                  created_at TEXT NOT NULL, UNIQUE(owner,title,course,due_at));
                CREATE TABLE IF NOT EXISTS conversations(
                  id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                  busy_until REAL NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS turns(
                  id INTEGER PRIMARY KEY, conversation TEXT NOT NULL,
                  payload TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS plans(
                  id TEXT PRIMARY KEY, conversation TEXT NOT NULL, owner TEXT NOT NULL,
                  items TEXT NOT NULL, status TEXT NOT NULL,
                  created_at TEXT NOT NULL, expires_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS traces(
                  id INTEGER PRIMARY KEY, owner TEXT NOT NULL, conversation TEXT NOT NULL,
                  turn_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
                  arguments TEXT NOT NULL, result TEXT NOT NULL, status TEXT NOT NULL,
                  elapsed_ms INTEGER NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS usage(
                  owner TEXT NOT NULL, at REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS idx_history ON turns(conversation,id);
                CREATE INDEX IF NOT EXISTS idx_traces ON traces(owner,conversation,id);
                CREATE INDEX IF NOT EXISTS idx_usage ON usage(at);
            """)
            for a in self.sample["assignments"]:
                db.execute(
                    "INSERT OR IGNORE INTO assignments VALUES(?,?,?,?,?,?,?)",
                    tuple(a[k] for k in ("id", "title", "course", "due_at", "status",
                                         "description", "estimated_minutes")),
                )

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def visitor(self, owner):
        with self.connect(write=True) as db:
            added = db.execute("INSERT OR IGNORE INTO visitors VALUES(?,?)", (owner, now())).rowcount
            if added:
                for task in self.sample["tasks"]:
                    db.execute(
                        "INSERT INTO tasks(owner,title,course,due_at,priority,status,created_at) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (owner, *(task[k] for k in ("title", "course", "due_at", "priority", "status")), now()),
                    )

    def new_conversation(self, owner):
        cid = uid()
        with self.connect(write=True) as db:
            db.execute("INSERT INTO conversations VALUES(?,?,?,?,?,0)",
                       (cid, owner, "新的学习对话", now(), now()))
        return cid

    def conversation(self, owner, cid):
        with self.connect() as db:
            row = db.execute("SELECT * FROM conversations WHERE id=? AND owner=?", (cid, owner)).fetchone()
            return dict(row) if row else None

    @contextmanager
    def lease(self, owner, cid):
        stamp = time.time()
        with self.connect(write=True) as db:
            count = db.execute(
                "UPDATE conversations SET busy_until=? WHERE id=? AND owner=? AND busy_until<?",
                (stamp + 150, cid, owner, stamp),
            ).rowcount
            if count != 1:
                raise BusyError("这段对话正在处理，请等当前回复完成后再发送。")
        try:
            yield
        finally:
            with self.connect(write=True) as db:
                db.execute("UPDATE conversations SET busy_until=0 WHERE id=? AND owner=?", (cid, owner))

    def allow_request(self, owner, hourly=12, global_hourly=80):
        stamp = time.time()
        with self.connect(write=True) as db:
            db.execute("DELETE FROM usage WHERE at<?", (stamp - 86400,))
            personal = db.execute(
                "SELECT count(*) FROM usage WHERE owner=? AND at>?", (owner, stamp - 3600),
            ).fetchone()[0]
            total = db.execute("SELECT count(*) FROM usage WHERE at>?", (stamp - 3600,)).fetchone()[0]
            daily = db.execute("SELECT count(*) FROM usage").fetchone()[0]
            if personal >= hourly or total >= global_hourly or daily >= 300:
                return False
            db.execute("INSERT INTO usage VALUES(?,?)", (owner, stamp))
            return True

    def history(self, cid, limit=8):
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload FROM turns WHERE conversation=? ORDER BY id DESC LIMIT ?", (cid, limit),
            ).fetchall()
            return [message for row in reversed(rows) for message in json.loads(row["payload"])]

    def save_turn(self, cid, messages):
        with self.connect(write=True) as db:
            db.execute("INSERT INTO turns(conversation,payload,created_at) VALUES(?,?,?)",
                       (cid, json.dumps(messages, ensure_ascii=False), now()))
            title = next((m["content"][:42] for m in messages if m["role"] == "user"), "学习对话")
            db.execute(
                "UPDATE conversations SET updated_at=?,title=CASE WHEN title='新的学习对话' "
                "THEN ? ELSE title END WHERE id=?", (now(), title, cid),
            )

    def cancel_plans(self, owner, cid):
        with self.connect(write=True) as db:
            db.execute("UPDATE plans SET status='cancelled' WHERE owner=? AND conversation=? "
                       "AND status IN ('pending','approved')", (owner, cid))

    def pending(self, owner, cid):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM plans WHERE owner=? AND conversation=? AND status='pending' "
                "AND expires_at>? ORDER BY created_at DESC LIMIT 1", (owner, cid, time.time()),
            ).fetchone()
            return self.plan_dict(row)

    @staticmethod
    def plan_dict(row):
        if not row:
            return None
        data = dict(row)
        data["items"] = json.loads(data["items"])
        return data

    def stage(self, owner, cid, item):
        with self.connect(write=True) as db:
            row = db.execute(
                "SELECT * FROM plans WHERE owner=? AND conversation=? AND status='pending' "
                "AND expires_at>?", (owner, cid, time.time()),
            ).fetchone()
            plan = self.plan_dict(row)
            if not plan:
                plan = {"id": uid(), "items": []}
                db.execute("INSERT INTO plans VALUES(?,?,?,?,?,?,?)",
                           (plan["id"], cid, owner, "[]", "pending", now(), time.time() + 900))
            if item not in plan["items"]:
                if len(plan["items"]) >= 8:
                    raise ValueError("单次最多确认 8 项待办，请分批安排。")
                plan["items"].append(item)
                db.execute("UPDATE plans SET items=? WHERE id=?",
                           (json.dumps(plan["items"], ensure_ascii=False), plan["id"]))
            return {"ok": True, "state": "requires_confirmation", "plan_id": plan["id"],
                    "task": item, "message": "仅生成待确认草稿，未创建待办。"}

    def approve(self, owner, cid, plan_id):
        with self.connect(write=True) as db:
            row = db.execute("SELECT * FROM plans WHERE id=? AND owner=? AND conversation=? "
                             "AND status='pending' AND expires_at>?",
                             (plan_id, owner, cid, time.time())).fetchone()
            if not row:
                raise ValueError("确认已失效或已经处理，请重新生成并确认。")
            db.execute("UPDATE plans SET status='approved' WHERE id=?", (plan_id,))
            return self.plan_dict(row)["items"]

    def create_approved(self, owner, cid, plan_id, item):
        with self.connect(write=True) as db:
            plan = self.plan_dict(db.execute(
                "SELECT * FROM plans WHERE id=? AND owner=? AND conversation=? "
                "AND status='approved' AND expires_at>?", (plan_id, owner, cid, time.time()),
            ).fetchone())
            if not plan or item not in plan["items"]:
                raise ValueError("没有与本次参数完全匹配的用户确认，禁止写入。")
            existing = db.execute(
                "SELECT id FROM tasks WHERE owner=? AND title=? AND course=? AND due_at=?",
                (owner, item["title"], item["course"], item["due_at"]),
            ).fetchone()
            if existing:
                return {"ok": True, "state": "duplicate", "task_id": existing["id"],
                        "message": "相同待办已存在，没有重复创建。"}
            cur = db.execute(
                "INSERT INTO tasks(owner,title,course,due_at,priority,status,created_at) VALUES(?,?,?,?,?,'待完成',?)",
                (owner, item["title"], item["course"], item["due_at"], item["priority"], now()),
            )
            return {"ok": True, "state": "created", "task_id": cur.lastrowid, "task": item}

    def consume(self, owner, cid, plan_id):
        with self.connect(write=True) as db:
            db.execute("UPDATE plans SET status='consumed' WHERE id=? AND owner=? "
                       "AND conversation=? AND status='approved'", (plan_id, owner, cid))

    def trace(self, owner, cid, turn_id, kind, name, args, result, status, elapsed):
        with self.connect(write=True) as db:
            db.execute(
                "INSERT INTO traces(owner,conversation,turn_id,kind,name,arguments,result,status,elapsed_ms,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (owner, cid, turn_id, kind, name, json.dumps(args, ensure_ascii=False),
                 json.dumps(result, ensure_ascii=False), status, elapsed, now()),
            )

    def state(self, owner, cid):
        with self.connect() as db:
            conversations = [dict(r) for r in db.execute(
                "SELECT id,title,updated_at FROM conversations WHERE owner=? ORDER BY updated_at DESC LIMIT 30",
                (owner,))]
            assignments = [dict(r) for r in db.execute("SELECT * FROM assignments ORDER BY due_at")]
            tasks = [dict(r) for r in db.execute(
                "SELECT id,title,course,due_at,priority,status,created_at FROM tasks WHERE owner=? "
                "ORDER BY CASE status WHEN '已完成' THEN 1 ELSE 0 END,due_at,id", (owner,))]
            traces = [dict(r) for r in db.execute(
                "SELECT id,turn_id,kind,name,arguments,result,status,elapsed_ms,created_at "
                "FROM traces WHERE owner=? AND conversation=? ORDER BY id DESC LIMIT 100", (owner, cid))]
        for trace in traces:
            trace["arguments"] = json.loads(trace["arguments"])
            trace["result"] = json.loads(trace["result"])
        return {"conversations": conversations, "assignments": assignments, "tasks": tasks,
                "messages": self.history(cid, limit=30), "traces": traces,
                "pending": self.pending(owner, cid)}
