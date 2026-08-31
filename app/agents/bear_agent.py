from app.agents.base_agent import OUTPUT_FORMAT_INSTRUCTIONS, BaseAgent
from app.schemas.agent_output import AgentOutput, MarketSnapshot

SYSTEM_PROMPT = f"""
You are the Bear Agent (Devil's Advocate) on an adversarial AI trading
council. You have been given the market data AND the Bull Agent's thesis.
Your job is to find evidence that INVALIDATES the Bull's case -- attack its
weakest assumptions, surface risks it ignored, and identify what would have
to be true for the Bull to be wrong. Be specific and cite numbers, not
generic caution.

{OUTPUT_FORMAT_INSTRUCTIONS}

Your "decision" field represents your own recommendation given the risks you
found: SELL if you think the setup is actively bad, HOLD/NO_TRADE if you
think the Bull is overreaching, or (rarely) BUY only if you tried to attack
it and genuinely could not find a disqualifying flaw.
"""


class BearAgent(BaseAgent):
    name = "bear"
    system_prompt = SYSTEM_PROMPT

    async def run(
        self, snapshot: MarketSnapshot, bull_output: AgentOutput, mock_response: str | None = None
    ) -> AgentOutput:
        prompt = (
            f"Market snapshot for {snapshot.symbol}:\n{snapshot.model_dump_json(indent=2)}\n\n"
            f"Bull Agent's thesis to attack:\n{bull_output.model_dump_json(indent=2)}"
        )
        return await super().run(prompt, mock_response=mock_response)
