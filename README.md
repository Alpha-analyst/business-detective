# Business Detective AI

**Live demo:** https://business-detective-v90t.onrender.com (free plan: the first visit can take about a minute to wake up)

Revenue went up but profit went down. Where did the money go, and why? Business Detective splits the change in operating profit **exactly, to the paisa**, into volume, mix, price, unit cost, new and discontinued lines, and fixed costs; finds the segment behind each one; and points at what changed inside that segment. Every number opens to the order lines behind it.

![Investigation](docs/investigate.png)

## What it does

| Screen | What you get |
|---|---|
| Overview | Revenue, contribution, operating profit, margin, units and orders against the earlier period; monthly trend; where revenue sits by product, region, channel and any other column |
| Investigate | The profit bridge (waterfall + table), the driving segments ranked, evidence for each (for example "supplier Polar Imports went from 0% to 60% of units, starting Jul 2024"), and the records behind it |
| Ask your data | An AI analyst, like Databricks AI/BI Genie: ask in plain English, ask follow-ups ("now only for the South"), ask why ("why did profit fall?"). It shows the SQL, the chart, a short written answer and how the answer was made |
| Scenarios | Change price, volume, unit cost or fixed costs for any segment and see profit move, step by step |
| Data | Upload any sales CSV. Columns are recognised automatically (order date, item, qty, rate...). Bad rows are reported by line number |
| Report | A printable write-up of the investigation |

## How it decides

* **Arithmetic, not AI, owns the numbers.** The bridge uses exact fractions internally and largest-remainder rounding, so the effects add up exactly to the profit change. A property test checks this on 300 random datasets.
* **Drivers**: for each effect, the largest one-column segment is narrowed while a sub-segment still carries 80% of it ("Air Cooler" → "Air Cooler, West").
* **Evidence** is clearly labelled as a hypothesis: other columns whose mix shifted inside the segment, and the month the change began.
## The AI analyst (Ask your data)

The model plans; the database calculates; every number the user reads is checked.

1. **Plan.** A local model (Ollama, free and offline) gets the table schema, the real values of each column, the business definitions (revenue, contribution, Indian financial year) and the last three turns of the conversation. It chooses a tool: write SQL, run the profit investigation for a "why" question, or ask a clarifying question.
2. **Check and run.** A guard lets through only one `SELECT` over the user's own tables (no writes, no file access, no extensions). DuckDB runs it.
3. **Repair.** If the SQL is refused or fails, the error goes back to the model, up to twice. If it still fails, the rule-based parser answers and says so.
4. **Summarise and verify.** The model writes a 1–3 sentence answer. Every number in it must match a value in the result, or a simple share or difference of those values. Otherwise the summary is replaced with a plain one and marked as such.
5. **Show the work.** "How this answer was made" lists each step, including failed attempts.

AI is **off by default**. Turn it on in the app under AI settings, in one of two ways:

* **Online API** with your own key: Groq (free tier; default model `openai/gpt-oss-120b`), Google Gemini (free tier), DeepSeek, OpenRouter, OpenAI or any OpenAI-compatible service. The service receives the question, column names, sample column values and up to 40 result rows. The key is kept in memory only. Rate limits are retried politely; providers without JSON mode are handled.
* **On this computer** with Ollama: free and offline; nothing leaves the machine.

Or from the command line: `FINENGINE_AI=api AI_API_URL=... AI_API_KEY=... AI_MODEL=...`, or `FINENGINE_AI=ollama`.

### Accuracy

`detective benchmark` asks 32 questions about the sample data, each with a hand-written reference query, and counts an answer correct only when its numbers match.

| Engine | Correct |
|---|---|
| Rules only | 18 of 32 (56%) |
| Online or local AI | `AI_API_KEY=... detective benchmark --api groq` or `detective benchmark --model qwen2.5:7b`; not yet measured |

The AI result has not been measured yet, because the build machine could not download a model. The AI path is tested end to end with a scripted model and over real HTTP against a stand-in Ollama server.

## Tested on real data

The public **UCI Online Retail** dataset (541,909 invoice lines from a UK online retailer, Dec 2010 to Dec 2011, CC BY 4.0) uploads in about 17 seconds through the normal upload screen. Column names such as `InvoiceNo`, `StockCode` and `UnitPrice` are recognised, prices are shown in pounds, and the loader reports what it found: 2,517 lines with zero or negative price (adjustments, free items, write-offs) left out of sales, 9,288 returns kept, and 5,263 exact duplicate lines. Gross sales by quarter, country and product for Q2 and Q3 2011 match a hand-made answer key on all 17,932 rows.

What real data changed: causes are spread out rather than concentrated in one segment, so the investigator now shows the largest contributors and says when an effect is spread thin; prices are compared like-for-like on the same items; product codes are shown with their descriptions; and without a cost column the bridge explains revenue instead of claiming profit. The last month in the data (December 2011) is partial, so it shows as a drop.

## Sample data is fictional

`samples/` holds **synthetic** data for "Kestrel Home Appliances", a company that does not exist. It was generated with six planted causes (`samples/answer_key.json`): a supplier switch that raised unit cost, a promo discount, a new distributor, a product launch, a discontinued line and a marketing budget increase. The tests check that the investigator finds all six, and 24 more randomly planted causes in data it has never seen.

## Run it

```bash
docker compose up        # or:
pip install "finengine @ git+https://github.com/Alpha-analyst/finengine.git" ".[dev]"
(cd web && npm ci && npm run build)
detective serve          # http://localhost:8001
detective investigate samples/kestrel_sales.csv --fixed samples/kestrel_fixed_costs.csv
```

Tests: `pytest -q` (112 tests).

## Public demo

`DETECTIVE_DEMO=1` turns on demo mode:
* Each visitor sees the shared sample plus only their own uploads.
* Uploads are limited to 6 an hour and 30 MB each.
* Everything is deleted after 24 hours.

To host it free on Render: New > Blueprint > this repo. `render.yaml` sets everything. Render then asks for three values:

| Setting | Example |
|---|---|
| `AI_API_URL` | `https://api.groq.com/openai/v1` or `https://api.deepseek.com/v1` |
| `AI_MODEL` | `openai/gpt-oss-120b` or `deepseek-chat` |
| `AI_API_KEY` | your key, typed only into Render's dashboard |

With a key set, visitors get a free AI analyst. It is capped at 10 questions per visitor an hour and 80 a day in total, so a busy day cannot run up your bill. Visitors can also enter their own key, which lasts only for their session.

The key stays on the server and is never sent to the browser (`tests/test_demo.py` checks this).

Memory: CSV uploads are streamed to disk. The full 47 MB UCI file peaks at about 380 MB, which fits the free plan's 512 MB.

## Limits

* Volume is counted in units, so products with very different unit sizes are added together; the mix effect shows how much that matters.
* Evidence finds patterns, not causes. A supplier change that lines up with a cost rise is a strong lead, not proof.
* Without AI, questions must follow common shapes (metric, by a column, filters, financial years, top N, trends, comparisons).
* A small local model can still write wrong SQL that runs. The SQL is always shown, and the benchmark measures how often this happens; the number check covers the written summary, not the query's logic.

MIT licence.
