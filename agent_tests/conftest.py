import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from studyagent.db import Store


def call(name, **arguments):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "test-call", "type": "function",
         "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}
    ]}


def reply(text="工具结果已收到。"):
    return {"role": "assistant", "content": text}


class ScriptedModel:
    """Unit-test fixture only; not exposed by the deployed application."""
    configured = True
    model = "test-fixture-not-a-real-model"

    def __init__(self, *responses):
        self.responses = list(responses)
        self.messages = []

    def complete(self, messages, tools, remaining=70):
        self.messages.append(messages)
        if not self.responses:
            return reply("测试夹具已无后续响应。")
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def store(tmp_path):
    result = Store(tmp_path / "test.db")
    result.visitor("alice")
    return result


@pytest.fixture
def conversation(store):
    return store.new_conversation("alice")


@pytest.fixture
def item():
    return {"title": "用例建模作业", "course": "软件工程",
            "due_at": "2026-11-13T23:59", "priority": "高"}
