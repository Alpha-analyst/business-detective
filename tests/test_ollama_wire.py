"""End to end over HTTP against a fake Ollama server, so the real request and response format is exercised."""
import json
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request
from finengine.llm import Judge

from detective.agent import Analyst

calls = []


def fake_ollama() -> FastAPI:
    app = FastAPI()

    @app.get("/api/tags")
    def tags():
        return {"models": [{"name": "qwen2.5:7b"}, {"name": "llama3.1:8b"}]}

    @app.post("/api/chat")
    async def chat(req: Request):
        body = await req.json()
        calls.append(body)
        prompt = body["messages"][-1]["content"]
        if "Write a 1 to 3 sentence answer" in prompt:
            reply = {"summary": "The South has the highest revenue."}
        else:
            reply = {"tool": "sql", "sql": "select region, sum(quantity * unit_price) as revenue from sales group by region "
                     "order by revenue desc", "chart": "bar", "x": "region", "y": "revenue"}
        return {"message": {"role": "assistant", "content": json.dumps(reply)}}
    return app


@pytest.fixture(scope="module")
def server():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = uvicorn.Server(uvicorn.Config(fake_ollama(), port=port, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True


def test_real_http_round_trip(ws, server):
    m = Judge("ollama", "qwen2.5:7b", server)
    a = Analyst(ws, "sales", m).ask("which region sells the most")
    assert a.engine == "local AI (qwen2.5:7b)" and a.rows[0]["region"] == "South" and a.summary_checked
    assert calls[0]["format"] == "json" and calls[0]["options"]["temperature"] == 0 and calls[0]["stream"] is False


def test_status_lists_models(server):
    from detective.aisettings import status
    st = status("ollama", "qwen2.5:7b", server)
    assert st["reachable"] and "llama3.1:8b" in st["models"]
    assert not status("ollama", "x", "http://127.0.0.1:9")["reachable"]
