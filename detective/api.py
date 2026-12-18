"""HTTP API and web interface for Business Detective AI."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .agent import Analyst
from .aisettings import AISettings
from .data import Workspace, snake
from .investigate import investigate
from .overview import overview, presets
from .report import to_html
from .scenario import Change, simulate

DATA = Path(os.getenv("DETECTIVE_DATA", Path.home() / ".business-detective"))
SAMPLES = Path(os.getenv("DETECTIVE_SAMPLES", Path(__file__).resolve().parent.parent / "samples"))
WEB = Path(os.getenv("DETECTIVE_WEB", Path(__file__).resolve().parent.parent / "web" / "dist"))


class Turn(BaseModel):
    question: str
    sql: str = ""
    summary: str = ""


class Question(BaseModel):
    question: str
    history: list[Turn] = []


class AIChoice(BaseModel):
    provider: str
    model: str | None = None
    url: str | None = None
    preset: str | None = None
    key: str | None = None


class ChangeIn(BaseModel):
    segment: dict[str, str] = {}
    price_pct: float = 0
    volume_pct: float = 0
    cost_pct: float = 0
    fixed_abs: float = 0


class ScenarioIn(BaseModel):
    period: tuple[str, str]
    changes: list[ChangeIn]


SID = re.compile(r"^[a-f0-9]{32}$")


class Limiter:
    """At most `cap` actions an hour per key."""

    def __init__(self):
        self.hits, self.lock = defaultdict(deque), threading.Lock()

    def check(self, key: str, cap: int, what: str) -> None:
        now = time.time()
        with self.lock:
            q = self.hits[key]
            while q and q[0] < now - 3600:
                q.popleft()
            if len(q) >= cap:
                raise HTTPException(429, f"The public demo allows {cap} {what} an hour. Try again later, or run "
                                         "Business Detective on your own computer for unlimited use.")
            q.append(now)


def _jsonable(o):
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if hasattr(o, "isoformat"):
        return o.isoformat()
    return o


def create_app(data_dir: Path = DATA, load_sample: bool = True) -> FastAPI:
    data_dir.mkdir(parents=True, exist_ok=True)
    ws = Workspace(data_dir / "detective.duckdb")
    lock = threading.Lock()
    if load_sample and not ws.datasets() and (SAMPLES / "kestrel_sales.csv").exists():
        ws.load_sample(SAMPLES)
    demo = os.getenv("DETECTIVE_DEMO") == "1"
    demo_hours = float(os.getenv("DETECTIVE_DEMO_HOURS", "24"))
    uploads_cap = int(os.getenv("DETECTIVE_DEMO_UPLOADS_PER_HOUR", "6"))
    asks_cap = int(os.getenv("DETECTIVE_DEMO_ASKS_PER_HOUR", "120"))
    max_bytes = int(os.getenv("DETECTIVE_MAX_MB", "30" if demo else "100")) * 1024 * 1024
    limiter = Limiter()
    ai_global = AISettings()
    ai_by_visitor: dict[str, tuple[AISettings, float]] = {}
    shared_hour = int(os.getenv("DETECTIVE_DEMO_SHARED_AI_PER_HOUR", "10"))
    shared_day = int(os.getenv("DETECTIVE_DEMO_SHARED_AI_PER_DAY", "80"))
    shared_uses: dict[str, deque] = defaultdict(deque)      # visitor -> times; "*" -> everyone
    app = FastAPI(title="Business Detective AI", version=__version__)
    app.state.ws = ws
    # In the public demo the owner may put their own (free) key on the server as a hosting secret
    # (FINENGINE_AI=api, AI_API_URL, AI_API_KEY, AI_MODEL). Visitors share it within strict limits.
    app.state.shared_ai = ai_global.model if demo else None

    def shared_left(who: str) -> tuple[int, int]:
        now = time.time()
        for key, span in ((who, 3600), ("*", 86400)):
            q = shared_uses[key]
            while q and q[0] < now - span:
                q.popleft()
        return shared_hour - len(shared_uses[who]), shared_day - len(shared_uses["*"])

    def model_for(who: str | None, consume: bool = False):
        """The model this visitor's question should use, or None for the rules."""
        if who is None:
            return ai_global.model, ""
        s = ai_for(who)
        if s.model:
            return s.model, ""
        if getattr(s, "use_shared", True) and app.state.shared_ai:
            h, d = shared_left(who)
            if h <= 0 or d <= 0:
                return None, ("The free AI questions for this demo are used up for now "
                              f"({'your hourly' if h <= 0 else 'today' + chr(39) + 's'} limit), so this answer comes from the rules. "
                              "Add your own API key in AI settings to keep using AI. ")
            if consume:
                now = time.time()
                shared_uses[who].append(now)
                shared_uses["*"].append(now)
            return app.state.shared_ai, ""
        return None, ""

    def visitor(request: Request) -> str | None:
        if not demo:
            return None
        sid = request.headers.get("x-session-id") or request.query_params.get("sid") or ""
        if not SID.match(sid):
            raise HTTPException(400, "Your browser session is missing. Reload the page.")
        with lock:
            ws.purge(demo_hours)
            cutoff = time.time() - demo_hours * 3600
            for k in [k for k, (_, t) in ai_by_visitor.items() if t < cutoff]:
                del ai_by_visitor[k]
        return sid

    def ai_for(who: str | None) -> AISettings:
        if who is None:
            return ai_global
        s = ai_by_visitor.get(who, (None, 0))[0]
        if s is None:
            s = AISettings()
            s.model = None                 # visitors bring their own key; the server's is never shared
        ai_by_visitor[who] = (s, time.time())
        return s

    def ip_of(request: Request) -> str:
        return (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")).split(",")[0]

    def need(name: str, who: str | None = None) -> str:
        o = ws.owner_of(name)
        if o is None or (who is not None and not o[0] and o[1] != who):
            raise HTTPException(404, "No dataset with this name.")
        return name

    @app.middleware("http")
    async def headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    def periods(name, from0, to0, from1, to1):
        if not all((from0, to0, from1, to1)):
            ps = presets(ws, name)
            if not ps:
                raise HTTPException(422, "The data covers too short a time to compare two periods.")
            return tuple(ps[0]["p0"]), tuple(ps[0]["p1"])
        return (from0, to0), (from1, to1)

    @app.get("/api/health")
    def health(request: Request):
        sid = request.headers.get("x-session-id", "")
        m = model_for(sid)[0] if demo and SID.match(sid) else (None if demo else ai_global.model)
        return {"ok": True, "version": __version__, "ai": m.label if m else "off", "demo": demo,
                "demo_hours": int(demo_hours), "max_mb": max_bytes >> 20,
                "shared_ai": bool(demo and app.state.shared_ai)}

    @app.get("/api/ai")
    def ai_status(who: str | None = Depends(visitor)):
        s = ai_for(who)
        if who and not s.model and getattr(s, "use_shared", True) and app.state.shared_ai:
            h, d = shared_left(who)
            return {"provider": "shared", "model": app.state.shared_ai.model, "url": None, "reachable": True, "models": [],
                    "remaining_hour": max(h, 0), "remaining_day": max(d, 0)}
        return s.status()

    @app.post("/api/ai")
    def ai_set(body: AIChoice, who: str | None = Depends(visitor)):
        try:
            if body.provider == "api":
                st = ai_for(who).set_api(body.preset or "custom", body.model, body.key, body.url)
                ai_for(who).use_shared = False
                return st
            if who and body.provider == "shared":
                s = ai_for(who)
                s.model, s.use_shared = None, True
                return ai_status(who)
            if who and body.provider == "off":
                s = ai_for(who)
                s.model, s.use_shared = None, False
                return s.status()
            if demo and body.provider == "ollama":
                raise ValueError("A model on this computer is not available in the public demo. Use an online API key, "
                                 "or run the app on your own computer to use Ollama.")
            return ai_for(who).set(body.provider, body.model, body.url)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.get("/api/ai/presets")
    def ai_presets():
        from .aisettings import API_PRESETS
        return {k: v for k, v in API_PRESETS.items() if v}

    @app.get("/api/datasets")
    def datasets(who: str | None = Depends(visitor)):
        with lock:
            return ws.datasets(who)

    @app.post("/api/datasets")
    async def upload(request: Request, name: str = Form(...), sales: UploadFile = File(...),
                     fixed_costs: UploadFile | None = File(None), currency: str = Form("INR"),
                     who: str | None = Depends(visitor)):
        if who:
            limiter.check(who, uploads_cap, "uploads")
            limiter.check("ip:" + ip_of(request), uploads_cap * 3, "uploads")
        if currency not in ("INR", "GBP", "USD", "EUR"):
            raise HTTPException(422, "Currency must be INR, GBP, USD or EUR.")
        tmp = Path(tempfile.mkdtemp())
        try:
            paths = []
            for up in (sales, fixed_costs):
                if up is None:
                    paths.append(None)
                    continue
                if not (up.filename or "").lower().endswith(".csv"):
                    raise HTTPException(422, f"{up.filename}: upload a .csv file. In Excel use File > Save as > CSV.")
                dest = tmp / Path(up.filename).name
                size = 0
                with dest.open("wb") as fh:
                    while chunk := await up.read(1 << 20):
                        size += len(chunk)
                        if size > max_bytes:
                            raise HTTPException(413, f"{up.filename} is larger than {max_bytes >> 20} MB.")
                        fh.write(chunk)
                paths.append(dest)
            with lock:
                rep = ws.load_csv(snake(name) or "data", paths[0], label=name, currency=currency, owner=who)
                if rep.ok and paths[1]:
                    try:
                        ws.load_fixed(rep.name, paths[1])
                    except Exception as e:  # noqa: BLE001
                        rep.issues.append(type(rep.issues[0])("warning", f"Fixed costs were not loaded: {str(e).splitlines()[0]}. "
                                                              "The file needs columns month, cost_head and amount.")
                                          if rep.issues else None)
            return _jsonable(rep.to_dict())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @app.post("/api/datasets/sample")
    def sample(who: str | None = Depends(visitor)):
        if demo:
            raise HTTPException(403, "The sample is already loaded for everyone in the public demo.")
        with lock:
            ws.load_sample(SAMPLES)
            return ws.info("sales")

    @app.delete("/api/datasets/{name}")
    def delete(name: str, who: str | None = Depends(visitor)):
        with lock:
            need(name, who)
            if demo and ws.owner_of(name)[0]:
                raise HTTPException(403, "The shared sample cannot be deleted in the public demo.")
            ws.delete(name)
        return {"deleted": name}

    @app.get("/api/datasets/{name}/periods")
    def get_periods(name: str, who: str | None = Depends(visitor)):
        with lock:
            return presets(ws, need(name, who))

    @app.get("/api/datasets/{name}/members")
    def members(name: str, dim: str, who: str | None = Depends(visitor)):
        with lock:
            if dim not in ws.dims(need(name, who)):
                raise HTTPException(422, "Unknown column.")
            return [r[0] for r in ws.db.execute(f'select "{dim}", sum(quantity * unit_price) r from {name} group by 1 '
                                                "order by r desc limit 200").fetchall()]

    @app.get("/api/datasets/{name}/overview")
    def get_overview(name: str, from0: str = "", to0: str = "", from1: str = "", to1: str = "", who: str | None = Depends(visitor)):
        with lock:
            p0, p1 = periods(need(name, who), from0, to0, from1, to1)
            return _jsonable(overview(ws, name, p0, p1))

    @app.get("/api/datasets/{name}/investigate")
    def get_investigate(name: str, from0: str = "", to0: str = "", from1: str = "", to1: str = "", who: str | None = Depends(visitor)):
        with lock:
            p0, p1 = periods(need(name, who), from0, to0, from1, to1)
            return _jsonable(investigate(ws, name, p0, p1).to_dict())

    @app.get("/api/datasets/{name}/report.html", response_class=HTMLResponse)
    def report(name: str, from0: str = "", to0: str = "", from1: str = "", to1: str = "", who: str | None = Depends(visitor)):
        with lock:
            p0, p1 = periods(need(name, who), from0, to0, from1, to1)
            inv = _jsonable(investigate(ws, name, p0, p1).to_dict())
            return to_html(ws.info(name)["label"], inv)

    @app.get("/api/datasets/{name}/records")
    def records(name: str, filter: str = "{}", limit: int = 100, offset: int = 0, who: str | None = Depends(visitor)):
        try:
            flt = json.loads(filter)
            assert isinstance(flt, dict)
        except (ValueError, AssertionError):
            raise HTTPException(422, "filter must be a JSON object") from None
        with lock:
            try:
                return _jsonable(ws.records(need(name, who), flt, min(limit, 500), offset))
            except ValueError as e:
                raise HTTPException(422, str(e)) from e

    @app.post("/api/datasets/{name}/ask")
    def post_ask(name: str, body: Question, request: Request, who: str | None = Depends(visitor)):
        if not body.question.strip():
            raise HTTPException(422, "Type a question.")
        if who:
            limiter.check("ask:" + who, asks_cap, "questions")
        hist = [h.model_dump() for h in body.history[-3:]]
        with lock:
            model, note = model_for(who, consume=True)
            out = Analyst(ws, need(name, who), model).ask(body.question[:500], hist).to_dict()
        if note:
            out["message"] = note + out["message"]
        return _jsonable(out)

    @app.post("/api/datasets/{name}/benchmark")
    def benchmark(name: str, who: str | None = Depends(visitor)):
        if who:
            limiter.check("bench:" + who, 3, "accuracy tests")
        if name != "sales" or not ws.info("sales")["sample"]:
            raise HTTPException(422, "The benchmark questions are written for the sample data.")
        from .benchmark import run_benchmark
        with lock:
            return _jsonable(run_benchmark(ws, name, ai_for(who).model))

    @app.post("/api/datasets/{name}/scenario")
    def post_scenario(name: str, body: ScenarioIn, who: str | None = Depends(visitor)):
        ch = [Change(c.segment, Decimal(str(c.price_pct)), Decimal(str(c.volume_pct)), Decimal(str(c.cost_pct)),
                     Decimal(str(c.fixed_abs))) for c in body.changes]
        with lock:
            try:
                return _jsonable(simulate(ws, need(name, who), body.period, ch).to_dict())
            except ValueError as e:
                raise HTTPException(422, str(e)) from e

    if WEB.exists():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            return FileResponse(WEB / "index.html")

    return app


app = create_app() if os.getenv("DETECTIVE_NO_APP") is None else None
