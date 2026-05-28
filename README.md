# Day 27. Roll. Payroll Variance Analyser.

![AI provider: DeepSeek V4](https://img.shields.io/badge/AI-DeepSeek_V4-2A6CC0?style=flat-square)
![Stack: Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Local-only](https://img.shields.io/badge/Hosted-Local_only_(127.0.0.1:1027)-555555?style=flat-square)
![Status](https://img.shields.io/badge/Status-MVP_complete-16A34A?style=flat-square)

Local Flask web app + CLI that compares two payroll runs (current vs prior period) and classifies every variance into a taxonomy: new starter, leaver, pay-rate change, hours change, bonus, overtime, tax-code change, NI-band change, pension-contribution change, expense reimbursement, or other. Per-employee gross-to-net delta with the contributing factors broken out. Headline aggregates (total gross delta, headcount delta, average pay change, biggest movers). DeepSeek V4 reads the pre-computed variance digest and writes the controller's commentary: what drove the period-on-period move, which categories need investigation, and the recommended close checklist. Without an API key, the deterministic fallback writes the same shape keyed off the actual category contributions. The AI never touches the maths. Excel + 3 CSVs + chart PNGs.

This is **Day 27 of a 30-day finance and AI portfolio sprint** where each
project is shipped end-to-end in a single day, runs locally on its own
loopback port, and integrates the AI in a way that is not cosmetic. The
series alternates between Claude (Days 1 to 3) and DeepSeek V4 (Days 4
onwards) with a deliberate provider switch documented in the README.

---

## AI provider

**This project uses the DeepSeek V4 API (OpenAI-compatible).**

- **Model**: DeepSeek V4 (deepseek-chat) via the OpenAI-compatible SDK.
- **Cost target**: around $0.0005 per comparison (one batched call).
- **Why DeepSeek here**: Days 4 onwards of the 30-day series switched off Claude to DeepSeek V4 for cost. DeepSeek's chat endpoint is OpenAI-compatible (we use the openai SDK pointed at DeepSeek's base URL), JSON mode is reliable, and prefix caching on identical system prompts brings repeat calls down further. Roughly 5x to 15x cheaper than Claude Haiku 4.5 on JSON-shaped finance workloads.

The shared client is `shared/deepseek_client.py` and exposes `ask_deepseek_json_with_stats(prompt, system, max_tokens, model)`. It returns the parsed JSON plus a `CallResult` with token counts, cache-hit tokens, latency and cost in USD.

---

## What it does

Local Flask web app + CLI that compares two payroll runs (current vs prior period) and classifies every variance into a taxonomy: new starter, leaver, pay-rate change, hours change, bonus, overtime, tax-code change, NI-band change, pension-contribution change, expense reimbursement, or other. Per-employee gross-to-net delta with the contributing factors broken out. Headline aggregates (total gross delta, headcount delta, average pay change, biggest movers). DeepSeek V4 reads the pre-computed variance digest and writes the controller's commentary: what drove the period-on-period move, which categories need investigation, and the recommended close checklist. Without an API key, the deterministic fallback writes the same shape keyed off the actual category contributions. The AI never touches the maths. Excel + 3 CSVs + chart PNGs.

The MVP is intentionally compact:

1. The user uploads a file (or picks a bundled sample).
2. The pipeline parses, validates and normalises the input.
3. The deterministic finance maths runs locally (no AI involved).
4. A single AI call writes the narrative around those numbers.
5. The web UI renders the result; Excel + PDF + CSV exports drop into `outputs/`.

Every analytical figure is computed by Python, not the LLM. The AI is
asked only to interpret and explain.

## Quickstart (Windows)

One-time setup, from the repo root:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
notepad .env       :: paste your API key
```

Then run:

```bat
start.bat
```

A browser window opens at `http://127.0.0.1:1027/`.

## Quickstart (macOS / Linux)

```bash
python -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
$EDITOR .env       # paste your API key
chmod +x start.sh
./start.sh
```

## Environment variables

- `DEEPSEEK_API_KEY` -- Optional. Get one at https://platform.deepseek.com/. Without it, the deterministic fallback writes the same commentary shape; the variance maths is identical either way.
- `DEEPSEEK_MODEL_FAST` -- Optional override; deepseek-chat resolves to V4 latest.

The `.env` file is git-ignored. **Never commit it.** A `.env.example` lives
next to it with placeholder values that you can copy.

## Stack

- Python 3.11+
- openai (DeepSeek client), openpyxl, matplotlib, flask
- System fonts only, no CDN dependencies, loopback only.

## File layout

```
day-27-payroll-variance/
  server.py            Flask web server (port 1027)
  main.py              CLI entry point
  pipeline.py          orchestrator
  shared/              vendored shared modules (config, AI client, etc.)
  static/              frontend CSS + JS + favicon
  templates/           Jinja2 HTML
  sample_data/         deterministic samples that round-trip the parser
  tests/               pytest suite
  outputs/             generated artefacts (gitignored)
  uploads/             user uploads (gitignored)
  logs/                rotating server log (gitignored)
  start.bat / start.sh launchers
  requirements.txt
  README.md (this file)
  .env.example         placeholders for the env vars above
  .gitignore
  LICENSE              MIT
```

## Running tests

```bat
.venv\Scripts\python.exe -m pytest
```

The tests do not call the AI provider; the LLM is stubbed where the
pipeline crosses the network.

## Security and privacy notes

- All processing is local. The server binds to `127.0.0.1` only; no
  inbound traffic is accepted from the network.
- The only outbound call is to the AI provider's API endpoint
  (`api.anthropic.com` for Claude or `api.deepseek.com` for DeepSeek).
- Uploaded files stay in `uploads/` and are git-ignored.
- The exception scrubber strips API keys and absolute paths from any
  error surfaced to the UI before the user sees it.
- CSRF double-submit cookie + single-flight semaphore on the analyse
  route prevent CSRF and accidental double-submission.

## Project context

Day 27 of a 30-day finance + AI sprint, 2026.

## License

MIT. See `LICENSE`.
