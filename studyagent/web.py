"""Flask boundary: signed visitor ownership, CSRF, scoped data, no public secrets."""
from datetime import date
import hmac
import os
from pathlib import Path
import secrets
import sqlite3

from flask import Flask, jsonify, render_template, request, session

from .agent import Agent
from .db import BusyError, ROOT, Store
from .model import ModelClient


def create_app(config=None, model=None):
    app = Flask(__name__, template_folder=str(ROOT / "agent_templates"),
                static_folder=str(ROOT / "agent_static"), static_url_path="/assets")
    volume = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
    default_db = str(Path(volume or ROOT / "instance") / "studyagent.db")
    app.config.update(
        DB_PATH=os.environ.get("STUDYAGENT_DB", default_db),
        SECRET_KEY=os.environ.get("STUDYAGENT_SECRET", ""),
        REFERENCE_DATE=os.environ.get("STUDYAGENT_REFERENCE_DATE", "2026-11-06"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("STUDYAGENT_COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=16 * 1024,
        REQUIRE_VOLUME=os.environ.get("STUDYAGENT_REQUIRE_VOLUME") == "1",
    )
    if config:
        app.config.update(config)
    date.fromisoformat(app.config["REFERENCE_DATE"])
    if app.config["REQUIRE_VOLUME"] and not volume:
        raise RuntimeError("持久卷未挂载，拒绝把正式数据写入临时盘。")
    if not app.config["SECRET_KEY"]:
        secret_file = Path(app.config["DB_PATH"]).parent / "session.key"
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(secret_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="ascii") as output:
                output.write(secrets.token_hex(32))
        app.config["SECRET_KEY"] = secret_file.read_text(encoding="ascii").strip()
    store = Store(app.config["DB_PATH"])
    model = model or ModelClient(
        os.environ.get("STUDYAGENT_API_KEY", ""),
        os.environ.get("STUDYAGENT_BASE_URL", "https://open.bigmodel.cn/api/paas/v4"),
        os.environ.get("STUDYAGENT_MODEL", "glm-4.7-flash"),
    )
    agent = Agent(store, model, app.config["REFERENCE_DATE"])
    app.extensions.update(store=store, agent=agent, model=model)

    @app.before_request
    def identity_and_csrf():
        if request.path.startswith("/assets/") or request.path == "/healthz":
            return
        if "owner" not in session:
            session["owner"], session["csrf"] = secrets.token_hex(24), secrets.token_hex(24)
            store.visitor(session["owner"])
        if request.method == "POST":
            token = request.headers.get("X-CSRF-Token", "")
            if not hmac.compare_digest(token, session["csrf"]):
                return jsonify(error="请求校验失败，请刷新页面重试。"), 403
            if not request.is_json:
                return jsonify(error="请求必须为 JSON。"), 415

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return render_template("index.html", csrf=session["csrf"])

    @app.get("/healthz")
    def health():
        with store.connect() as db:
            db.execute("SELECT 1").fetchone()
        return jsonify(status="ok", app="StudyAgent", release="studyagent-v1")

    @app.get("/api/state")
    def state():
        cid = request.args.get("conversation", session.get("conversation", ""))
        if cid and not store.conversation(session["owner"], cid):
            return jsonify(error="对话不存在。"), 404
        if not cid:
            cid = store.new_conversation(session["owner"])
        session["conversation"] = cid
        data = store.state(session["owner"], cid)
        data.update(conversation=cid, reference_date=app.config["REFERENCE_DATE"],
                    model={"configured": model.configured, "name": model.model},
                    storage={"persistent_volume": bool(volume),
                             "status": "volume" if volume else "local_or_ephemeral"})
        return jsonify(data)

    @app.post("/api/conversations")
    def new_conversation():
        cid = store.new_conversation(session["owner"])
        session["conversation"] = cid
        return jsonify(conversation=cid), 201

    @app.post("/api/chat")
    def chat():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="请求格式不正确。"), 400
        cid = body.get("conversation")
        text = body.get("message", "")
        confirm_id = body.get("confirm_id")
        reject = body.get("reject", False)
        if not isinstance(cid, str) or not store.conversation(session["owner"], cid):
            return jsonify(error="对话不存在。"), 404
        if not isinstance(text, str) or len(text) > 2000 or (not text.strip() and not confirm_id and not reject):
            return jsonify(error="请输入 1～2000 字内容。"), 400
        if confirm_id is not None and (not isinstance(confirm_id, str) or len(confirm_id) != 32):
            return jsonify(error="确认标识无效。"), 400
        if type(reject) is not bool or (reject and confirm_id):
            return jsonify(error="请求动作无效。"), 400
        result = agent.run(session["owner"], cid, text.strip(), confirm_id, reject)
        return jsonify(result)

    @app.get("/api/export")
    def export():
        cid = request.args.get("conversation", "")
        if not store.conversation(session["owner"], cid):
            return jsonify(error="对话不存在。"), 404
        response = jsonify(store.state(session["owner"], cid))
        response.headers["Content-Disposition"] = 'attachment; filename="studyagent-trace.json"'
        return response

    @app.errorhandler(BusyError)
    def busy(error):
        return jsonify(error=str(error)), 409

    @app.errorhandler(ValueError)
    def bad_request(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        app.logger.error("StudyAgent storage failed: %s", type(error).__name__)
        return jsonify(error="存储暂不可用，请稍后重试，不要重复确认写入。"), 503

    @app.errorhandler(413)
    def too_large(error):
        return jsonify(error="请求内容过长。"), 413

    return app
