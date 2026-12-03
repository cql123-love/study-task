import json
import re

import httpx
import pytest

from .conftest import ScriptedModel, reply
from studyagent.model import ModelClient, ModelError
from studyagent.web import create_app


def build(tmp_path, model=None):
    return create_app({"TESTING": True, "DB_PATH": str(tmp_path / "web.db"),
                       "SECRET_KEY": "test-only-secret"}, model or ScriptedModel(reply("你好")))


def open_client(client):
    page = client.get("/")
    token = re.search(r'name="csrf-token" content="([^"]+)"', page.text)[1]
    data = client.get("/api/state").json
    return {"X-CSRF-Token": token}, data


def test_web_health_and_real_ui(tmp_path):
    app = build(tmp_path)
    with app.test_client() as client:
        h, state = open_client(client)
        assert "StudyAgent" in client.get("/").text
        assert state["model"]["configured"]
        assert client.get("/healthz").json["app"] == "StudyAgent"
        assert client.get("/assets/vendor/lucide.min.js").status_code == 200
        result = client.post("/api/chat", json={"conversation": state["conversation"], "message": "你好"}, headers=h)
        assert result.json["reply"] == "你好"
        assert "Content-Security-Policy" in result.headers


def test_csrf_cannot_bypass(tmp_path):
    app = build(tmp_path)
    with app.test_client() as client:
        _, state = open_client(client)
        r = client.post("/api/chat", json={"conversation": state["conversation"], "message": "创建"})
        assert r.status_code == 403


def test_cross_browser_cannot_read_write_or_export(tmp_path):
    app = build(tmp_path)
    a, b = app.test_client(), app.test_client()
    _, sa = open_client(a)
    hb, _ = open_client(b)
    cid = sa["conversation"]
    assert b.get("/api/state?conversation=" + cid).status_code == 404
    assert b.get("/api/export?conversation=" + cid).status_code == 404
    assert b.post("/api/chat", json={"conversation": cid, "message": "确认"}, headers=hb).status_code == 404


@pytest.mark.parametrize("body", [[], None, {"message": "x"}, {"conversation": []}])
def test_invalid_web_payload(tmp_path, body):
    app = build(tmp_path)
    with app.test_client() as client:
        h, _ = open_client(client)
        assert client.post("/api/chat", data=json.dumps(body), content_type="application/json", headers=h).status_code in (400,404)


def test_empty_overlong_input(tmp_path):
    with build(tmp_path).test_client() as client:
        h, state = open_client(client)
        for text in ("", "x" * 2001):
            assert client.post("/api/chat", json={"conversation": state["conversation"], "message": text}, headers=h).status_code == 400


def test_restart_keeps_cookie_and_data(tmp_path):
    app = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "persist.db")}, ScriptedModel(reply()))
    a = app.test_client()
    _, sa = open_client(a)
    cookie = a.get_cookie("session").value
    again = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "persist.db")}, ScriptedModel(reply()))
    b = again.test_client()
    b.set_cookie("session", cookie)
    sb = b.get("/api/state").json
    assert sa["conversation"] == sb["conversation"]
    assert sa["tasks"] == sb["tasks"]


def test_volume_guard(tmp_path, monkeypatch):
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    with pytest.raises(RuntimeError, match="持久卷"):
        create_app({"DB_PATH": str(tmp_path / "never.db"), "REQUIRE_VOLUME": True})


def test_client_sends_real_tool_protocol_not_secret_logs():
    seen = []
    def handle(request):
        seen.append(request)
        return httpx.Response(200, json={"choices":[{"message":{
            "role":"assistant", "content":None, "tool_calls":[
                {"id":"r1", "type":"function","function":{"name":"get_tasks","arguments":"{}"}}]}}]})
    client = ModelClient("test-key-not-real", transport=httpx.MockTransport(handle))
    result = client.complete([{"role":"user","content":"待办"}],[])
    assert result["tool_calls"][0]["function"]["name"] == "get_tasks"
    assert seen[0].headers["Authorization"] == "Bearer test-key-not-real"
    assert json.loads(seen[0].content)["model"] == "glm-4.7-flash"


@pytest.mark.parametrize("code", [401,403,429,500,302])
def test_api_failures_redact_secret(code):
    model = ModelClient("SENSITIVE-KEY", transport=httpx.MockTransport(
        lambda r: httpx.Response(code, text="SENSITIVE-KEY")))
    with pytest.raises(ModelError) as exc:
        model.complete([],[])
    assert "SENSITIVE-KEY" not in str(exc.value)


def test_http_timeout():
    def handle(request):
        raise httpx.ReadTimeout("SENSITIVE-KEY", request=request)
    model = ModelClient("SENSITIVE-KEY", transport=httpx.MockTransport(handle))
    with pytest.raises(ModelError, match="超时"):
        model.complete([],[])


@pytest.mark.parametrize("body", [{}, {"choices":[]}, {"choices":[{"message":{"content":[]}}]},
                                  {"choices":[{"message":{"tool_calls":[{"id":"x"}]}}]}])
def test_malformed_model_response(body):
    model = ModelClient("test", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    with pytest.raises(ModelError):
        model.complete([],[])


def test_paid_model_and_insecure_remote_url_rejected():
    with pytest.raises(ValueError):
        ModelClient("key", model="unapproved-paid-model")
    with pytest.raises(ValueError):
        ModelClient("key", base_url="http://example.com")
