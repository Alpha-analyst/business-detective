"""detective serve [--port 8001]  |  detective investigate data.csv [--fixed fixed.csv]"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="detective")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8001)
    s.add_argument("--host", default="127.0.0.1")
    bm = sub.add_parser("benchmark", help="accuracy of Ask your data on the sample (uses FINENGINE_AI / --model)")
    bm.add_argument("--model", help="Ollama model, e.g. qwen2.5:7b")
    bm.add_argument("--url", default="http://localhost:11434")
    bm.add_argument("--api", help="online provider: groq, gemini, deepseek, openrouter, openai (key from the AI_API_KEY "
                                  "environment variable)")
    i = sub.add_parser("investigate")
    i.add_argument("csv")
    i.add_argument("--fixed")
    a = p.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn
        uvicorn.run("detective.api:app", host=a.host, port=a.port)
        return 0
    if a.cmd == "benchmark":
        from finengine.llm import Judge

        from .benchmark import run_benchmark
        from .data import Workspace
        ws = Workspace(Path(tempfile.mkdtemp()) / "b.duckdb")
        ws.load_sample(Path(__file__).resolve().parent.parent / "samples")
        if a.api:
            import os

            from .aisettings import API_PRESETS
            key = os.getenv("AI_API_KEY", "")
            if not key or a.api not in API_PRESETS or not API_PRESETS[a.api]:
                print("Set AI_API_KEY first (export AI_API_KEY=...), and use one of: groq, gemini, deepseek, openrouter, openai.")
                return 2
            p = API_PRESETS[a.api]
            model = Judge("api", a.model or p.get("model") or "", p["url"], key)
            if not model.model:
                print("Choose a model with --model. Available: " + ", ".join(model.list_models()[:30]))
                return 2
        else:
            model = Judge("ollama", a.model, a.url) if a.model else Judge.from_env()
        r = run_benchmark(ws, "sales", model)
        for x in r["results"]:
            print(f"{'pass' if x['ok'] else 'FAIL'}  {x['seconds']:>6}s  {x['engine']:<24} {x['question']}")
        print(f"\n{r['model']}: {r['correct']} of {r['total']} correct ({r['accuracy']:.0%})")
        return 0
    from .data import Workspace
    from .investigate import investigate
    from .overview import presets
    ws = Workspace(Path(tempfile.mkdtemp()) / "x.duckdb")
    rep = ws.load_csv("data", a.csv)
    for iss in rep.issues:
        print(f"{iss.level}: {iss.message}")
    if not rep.ok:
        return 2
    if a.fixed:
        ws.load_fixed("data", a.fixed)
    ps = presets(ws, "data")
    if not ps:
        print("The data covers too short a time to compare two periods.")
        return 2
    inv = investigate(ws, "data", tuple(ps[0]["p0"]), tuple(ps[0]["p1"]))
    print(f"\n{ps[0]['label']}: operating profit {inv.profit0:,.2f} -> {inv.profit1:,.2f}\n")
    for e in inv.bridge.effects:
        print(f"  {e.name:<22} {e.amount:>18,.2f}")
    print("\nDrivers:")
    for d in inv.drivers:
        print(f"- {d.explain}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
