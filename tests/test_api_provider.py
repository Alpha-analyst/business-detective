"""Online AI providers (Groq, Gemini, OpenAI...) through the OpenAI-compatible format, against a stand-in server."""
import json
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from finengine.llm import Judge

from detective.agent import Analyst
from detective.aisettings import AISettings

state = {"calls": [], "rate_limited": False}


def provider() -> FastAPI:
    app = FastAPI()

    def auth_ok(req):
        return req.headers.get("authorization") == "Bearer test-key-123"

    @app.get("/v1/models")
    def models(req: Request):
        if not auth_ok(req):
            return JSONResponse({"error": {"message": "Invalid API key"}}, 401)
        return {"data": [{"id": "fast-model"}, {"id": "big-model"}]}

    @app.post("/v1/chat/completions")
    async def chat(req: Request):
        if not auth_ok(req):
            return JSONResponse({"error": {"message": "Invalid API key"}}, 401)
        body = await req.json()
        state["calls"].append(body)
        if not state["rate_limited"]:                       # first call: too many requests
            state["rate_limited"] = True
            return JSONResponse({"error": {"message": "rate limit"}}, 429, headers={"retry-after": "0"})
        if "response_format" in body:                        # like providers without JSON mode
            return JSONResponse({"error": {"message": "response_format not supported"}}, 400)
        prompt = body["messages"][-1]["content"]
        if "Write a 1 to 3 sentence answer" in prompt:
            text = '```json\n{"summary": "The South has the highest revenue."}\n```'
        else:
            text = ('Here is the plan:\n{"tool": "sql", "sql": "select region, sum(quantity * unit_price) as revenue from sales '
                    'group by region order by revenue desc", "chart": "bar", "x": "region", "y": "revenue"}')
        return {"choices": [{"message": {"role": "assistant", "content": text}}]}
    return app


@pytest.fixture(scope="module")
def server():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = uvicorn.Server(uvicorn.Config(provider(), port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/v1"
    srv.should_exit = True


def test_round_trip_with_retry_fallback_and_fenced_json(ws, server):
    m = Judge("api", "fast-model", server, "test-key-123")
    a = Analyst(ws, "sales", m).ask("which region sells the most")
    assert a.engine == "online AI (fast-model)" and a.rows[0]["region"] == "South" and a.summary_checked
    assert any("response_format" in c for c in state["calls"]) and any("response_format" not in c for c in state["calls"])
    assert all(c["temperature"] == 0 for c in state["calls"])


def test_models_listed_and_bad_key_reported(server):
    assert Judge("api", "x", server, "test-key-123").list_models() == ["big-model", "fast-model"]
    with pytest.raises(RuntimeError, match="key"):
        Judge("api", "x", server, "wrong").list_models()


def test_settings_keep_the_key_secret(server):
    s = AISettings()
    st = s.set_api("custom", "fast-model", "test-key-123", server, allow_http=True)
    assert st["provider"] == "api" and st["reachable"] and "fast-model" in st["models"]
    assert "test-key-123" not in json.dumps(st) and st["key"] == "set (ends in -123)"
    with pytest.raises(ValueError, match="https"):
        AISettings().set_api("custom", "m", "k", "http://example.com/v1")
    with pytest.raises(ValueError, match="key"):
        AISettings().set_api("groq", "m", "", None)


def test_presets_point_at_the_providers():
    from detective.aisettings import API_PRESETS
    assert API_PRESETS["groq"]["url"] == "https://api.groq.com/openai/v1"
    assert API_PRESETS["gemini"]["url"] == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert API_PRESETS["openai"]["url"] == "https://api.openai.com/v1"
