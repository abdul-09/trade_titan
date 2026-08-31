# Trade Titans — AI / Analytics Service (Python)

This is the Python service from the Trade Titans architecture: Market
Intelligence, Quant Signals, Sentiment/Hype Analysis, and the four LLM
agents (Bull, Bear, Hype Investigator, Challenger). ASP.NET Core calls this
over HTTP; it never talks to the broker or holds Risk Guardian logic —
those stay deterministic and live in .NET by design.

**Options trading (added for the hackathon's options requirement):**
Bull/Bear/Hype/Challenger are unchanged — they still only argue direction
and confidence on the underlying stock. A new small step, the **Options
Strategist** (`app/agents/options_strategist.py`), runs right after the
Challenger and translates that verdict into HOW to express the trade: buy
the stock directly, or buy a single-leg long call/put. See "Options
trading" section below for the full picture.

## Setup

```bash
cd python-ai-service
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # then fill in your Alpaca + Anthropic keys
```

## Run

```bash
uvicorn app.main:app --reload --port 8000
```

Then check `http://localhost:8000/health` and `http://localhost:8000/docs`
for interactive Swagger docs — send your .NET dev that link, it's the
easiest way for them to see the exact request/response shapes.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness check |
| GET | `/market/snapshot/{symbol}` | Market Intelligence only — fast, no LLM calls |
| GET | `/market/options/{symbol}` | Curated near-the-money options chain, no LLM calls |
| POST | `/council/run/{symbol}` | Full Bull → Bear → Hype → Challenger debate + Options Strategist |

`/council/run` accepts optional query params `portfolio_value` (float,
default 100000, used for options position sizing) and `use_options` (bool,
default true — set false to force equity-only decisions).

It returns a `CouncilRunResult` (see `app/schemas/agent_output.py`)
containing the shared `MarketSnapshot`, the curated `OptionChainSnapshot`,
all four agents' structured `AgentOutput`s, and the new
`InstrumentDecision` (stock vs. option, with strike/expiration/premium/
breakeven when it's an option). This is the exact JSON shape .NET's
orchestrator should expect and Angular's council/trade-detail cards should
render.

## Options trading

The hackathon requires the submission to incorporate options trading. We
kept this as an **addition to the existing council**, not a separate
system, per the team's decision:

- **Bull, Bear, Hype, Challenger are unchanged.** They still only argue
  direction (bullish/bearish) and confidence on the underlying stock —
  same prompts, same schema, same debate.
- **New: Options Strategist** (`app/agents/options_strategist.py`) runs
  once, right after the Challenger's verdict, and is deliberately
  rule-based rather than another LLM call. It decides:
  - If confidence is below `MIN_CONFIDENCE_FOR_OPTIONS` (default 60) →
    trade the stock directly.
  - Otherwise, look up a near-the-money call (if bullish) or put (if
    bearish) from the curated chain, run it through the deterministic
    eligibility checks in `app/market_intel/options_risk.py` (liquidity,
    spread, days-to-expiration, position sizing), and if one passes,
    express the trade as that option. Otherwise, fall back to equity.
- **MVP scope: single-leg long calls/puts only.** Max loss is always
  capped at the premium paid — no naked options, no multi-leg spreads.
  Multi-leg strategies are a stretch goal, not required for submission.
- **New: options chain fetch** (`app/market_intel/options_fetcher.py`)
  pulls a curated slice (near-the-money strikes, nearest valid expiration)
  from Alpaca's options market data, with the same seed-snapshot fallback
  pattern as equities for demo safety.
- **Hype Investigator gets one new signal**: heavy call/put open-interest
  skew in the options chain is now folded into its existing flags (see
  `app/sentiment/hype_detector.py`) — unusual options positioning is a
  classic hype/manipulation tell.
- **Risk Guardian (.NET) still has final say.** The eligibility checks in
  `options_risk.py` are a first pass so the Python service doesn't propose
  obviously-bad contracts — they are not a substitute for .NET's binding
  veto. Share `MAX_SPREAD_PCT`, `MIN_OPEN_INTEREST`, `MIN/MAX_DAYS_TO_EXPIRATION`,
  and `MAX_PREMIUM_PCT_OF_PORTFOLIO` with your .NET dev so Risk Guardian
  enforces the same (or stricter) limits before any order reaches Alpaca.

## Project layout

```
app/
├── main.py                    FastAPI app, wires everything together
├── config.py                  env-driven settings (keys, model, mock mode)
├── market_intel/
│   ├── data_fetcher.py         Alpaca bars + seeded fallback for demo safety
│   ├── indicators.py           RSI, SMA, MACD, volatility, volume ratio
│   ├── normalizer.py           raw bars -> MarketSnapshot
│   ├── options_fetcher.py      NEW: curated options chain + seeded fallback
│   └── options_risk.py         NEW: deterministic options eligibility/sizing rules
├── sentiment/
│   └── hype_detector.py        deterministic anomaly flags (no LLM), now options-aware
├── agents/
│   ├── base_agent.py           LLM call + schema validation + fallback
│   ├── bull_agent.py / bear_agent.py / hype_agent.py / challenger_agent.py
│   └── options_strategist.py   NEW: verdict -> stock-or-option instrument decision
└── schemas/
    └── agent_output.py       MarketSnapshot, AgentOutput, OptionChainSnapshot,
                               InstrumentDecision, CouncilRunResult
```

## Demo-safety features (do these before presenting)

1. **Seed a known-good snapshot.** Live Alpaca calls or hackathon wifi can
   flake mid-demo. Run once, ahead of time:
   ```python
   from app.market_intel.data_fetcher import save_seed_snapshot
   save_seed_snapshot("NVDA")

   from app.market_intel.options_fetcher import save_seed_snapshot as save_options_seed
   save_options_seed("NVDA", current_price=130.0)  # use the real current price
   ```
   `get_recent_bars` / `get_option_chain` automatically fall back to these
   cached files if the live call fails.

2. **Mock mode for rehearsal.** Set `USE_MOCK_AGENTS=true` in `.env` to skip
   real LLM calls entirely and get deterministic placeholder output —
   useful for testing the .NET/Angular integration without burning API
   calls, or as an offline rehearsal mode.

3. **Every agent call is schema-validated and has a fallback.** If the LLM
   times out (`LLM_TIMEOUT_SECONDS`, default 12s) or returns malformed/
   invalid JSON, `base_agent.py` returns a deterministic `NO_TRADE`,
   `confidence=0`, `is_fallback=True` output instead of crashing the
   council run. This is what keeps a single bad LLM response from taking
   down the whole demo.

## Testing

```bash
pytest
```

`tests/test_indicators.py`, `tests/test_hype_detector.py`,
`tests/test_options_risk.py`, and `tests/test_options_strategist.py` cover
all the deterministic logic with no network/LLM dependency. `tests/test_agents.py`
exercises the schema-validation/fallback path using mock mode — set
`USE_MOCK_AGENTS=true` (monkeypatched in the tests) so CI doesn't need real
API keys. 26 tests total, all passing.


