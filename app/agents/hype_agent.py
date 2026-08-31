from app.agents.base_agent import OUTPUT_FORMAT_INSTRUCTIONS, BaseAgent
from app.schemas.agent_output import AgentOutput, MarketSnapshot, OptionChainSnapshot
from app.sentiment.hype_detector import compute_hype_flags, hype_risk_level

SYSTEM_PROMPT = f"""
You are the Hype Investigator on an adversarial AI trading council. You are
given a market snapshot and a list of anomaly flags that were ALREADY
detected by deterministic rules (volume spikes, price velocity, volatility,
overbought RSI). Your job is NOT to invent new anomalies -- it is to explain
what these specific flags mean for this symbol and how seriously to weigh
them, in plain language a Chief Trader can act on.

If the flags list is empty, say so plainly and treat that as evidence
against manipulation/FOMO risk, not as something to work around.

{OUTPUT_FORMAT_INSTRUCTIONS}

decision should reflect how the hype/manipulation risk affects the trade:
NO_TRADE or SELL if flags suggest a manipulated/unstable setup, HOLD if
mixed, and only lean BUY/neutral if flags are empty or clearly benign.
"""


class HypeAgent(BaseAgent):
    name = "hype"
    system_prompt = SYSTEM_PROMPT

    async def run(
        self,
        snapshot: MarketSnapshot,
        option_chain: OptionChainSnapshot | None = None,
        mock_response: str | None = None,
    ) -> AgentOutput:
        flags = compute_hype_flags(snapshot, option_chain)
        risk_level = hype_risk_level(flags)
        prompt = (
            f"Market snapshot for {snapshot.symbol}:\n{snapshot.model_dump_json(indent=2)}\n\n"
            f"Deterministically detected anomaly flags (risk level: {risk_level}):\n"
            + ("\n".join(f"- {f}" for f in flags) if flags else "(none detected)")
        )
        result = await super().run(prompt, mock_response=mock_response)
        # Make sure the deterministic risk_level is preserved even if the
        # LLM's fallback path fired -- Angular's risk panel reads this.
        if not result.risks and flags:
            result.risks = flags
        return result
