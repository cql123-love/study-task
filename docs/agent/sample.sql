BEGIN TRANSACTION;
CREATE TABLE assignments(
                  id INTEGER PRIMARY KEY, title TEXT NOT NULL, course TEXT NOT NULL,
                  due_at TEXT NOT NULL, status TEXT NOT NULL, description TEXT NOT NULL,
                  estimated_minutes INTEGER NOT NULL);
INSERT INTO "assignments" VALUES(1,'链表实验报告','数据结构','2026-11-09T23:59','未完成','完成链表实现、运行结果和实验分析。',60);
INSERT INTO "assignments" VALUES(2,'SQL综合练习','数据库原理','2026-11-11T23:59','未完成','完成查询、连接与聚合练习。',90);
INSERT INTO "assignments" VALUES(3,'用例建模作业','软件工程','2026-11-13T23:59','未完成','整理用例说明、主流程与异常流程。',90);
INSERT INTO "assignments" VALUES(4,'进程调度实验','操作系统','2026-11-20T23:59','已提交','已提交，不再安排重复工作。',90);
CREATE TABLE conversations(
                  id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                  busy_until REAL NOT NULL DEFAULT 0);
CREATE TABLE plans(
                  id TEXT PRIMARY KEY, conversation TEXT NOT NULL, owner TEXT NOT NULL,
                  items TEXT NOT NULL, status TEXT NOT NULL,
                  created_at TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE tasks(
                  id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL,
                  title TEXT NOT NULL, course TEXT NOT NULL, due_at TEXT NOT NULL,
                  priority TEXT NOT NULL CHECK(priority IN ('高','中','低')),
                  status TEXT NOT NULL CHECK(status IN ('待完成','进行中','已完成')),
                  created_at TEXT NOT NULL, UNIQUE(owner,title,course,due_at));
CREATE TABLE traces(
                  id INTEGER PRIMARY KEY, owner TEXT NOT NULL, conversation TEXT NOT NULL,
                  turn_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
                  arguments TEXT NOT NULL, result TEXT NOT NULL, status TEXT NOT NULL,
                  elapsed_ms INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE turns(
                  id INTEGER PRIMARY KEY, conversation TEXT NOT NULL,
                  payload TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE usage(
                  owner TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE visitors(
                  id TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE INDEX idx_history ON turns(conversation,id);
CREATE INDEX idx_traces ON traces(owner,conversation,id);
CREATE INDEX idx_usage ON usage(at);
DELETE FROM "sqlite_sequence";
COMMIT;
