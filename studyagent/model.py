"""HTTP client for a real tool-calling model. No simulated fallback."""
from urllib.parse import urlparse

import httpx


class ModelError(Exception):
    pass


class ModelClient:
    def __init__(self, key="", base_url="https://open.bigmodel.cn/api/paas/v4",
                 model="glm-4.7-flash", transport=None):
        self.key = key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.transport = transport
        parsed = urlparse(self.base_url)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
        ):
            raise ValueError("模型接口必须使用 HTTPS，本机测试接口除外。")
        if parsed.username or parsed.password or parsed.query:
            raise ValueError("接口地址不能包含凭据或查询参数。")
        if model not in {"glm-4.7-flash", "glm-4.5-flash", "glm-4-flash"}:
            raise ValueError("当前部署只允许显式配置的 Flash 模型，防止误用收费型号。")

    @property
    def configured(self):
        return bool(self.key)

    def complete(self, messages, tools, remaining=70):
        if not self.configured:
            raise ModelError("尚未配置模型密钥。管理员需在部署平台设置 STUDYAGENT_API_KEY。")
        payload = {"model": self.model, "messages": messages, "tools": tools,
                   "tool_choice": "auto", "temperature": 0.2, "max_tokens": 1800,
                   "stream": False}
        if self.model == "glm-4.7-flash":
            payload["thinking"] = {"type": "disabled"}
        try:
            with httpx.Client(timeout=min(25, max(1, remaining)), transport=self.transport,
                              follow_redirects=False) as client:
                response = client.post(
                    self.base_url + "/chat/completions", json=payload,
                    headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"},
                )
            if response.status_code in (401, 403):
                raise ModelError("模型认证失败，请管理员检查密钥及模型权限。")
            if response.status_code == 429:
                raise ModelError("模型额度或频率达到限制，请稍后再试。")
            if response.status_code != 200:
                raise ModelError(f"模型服务暂不可用（HTTP {response.status_code}），未切换到模拟答案。")
            body = response.json()
            raw = body["choices"][0]["message"]
            content = raw.get("content")
            if content is None:
                content = ""
            if not isinstance(content, str):
                raise ValueError("invalid content")
            message = {"role": "assistant", "content": content[:12000]}
            calls = raw.get("tool_calls") or []
            if not isinstance(calls, list) or len(calls) > 8:
                raise ValueError("invalid tool calls")
            if calls:
                clean = []
                for call in calls:
                    function = call["function"]
                    if not isinstance(call["id"], str) or not call["id"]:
                        raise ValueError("invalid call id")
                    arguments = function["arguments"]
                    if not isinstance(arguments, str) or len(arguments) > 8000:
                        raise ValueError("invalid arguments")
                    if not isinstance(function["name"], str):
                        raise ValueError("invalid tool name")
                    clean.append({"id": call["id"], "type": "function",
                                  "function": {"name": function["name"], "arguments": arguments}})
                if len({c["id"] for c in clean}) != len(clean):
                    raise ValueError("duplicate call id")
                message["tool_calls"] = clean
            return message
        except ModelError:
            raise
        except httpx.TimeoutException:
            raise ModelError("模型请求超时，没有获得完整结果，请稍后重试。") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise ModelError("模型连接失败或响应格式不正确，未生成模拟结果。") from None
