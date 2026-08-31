from app.agents.base_agent import OUTPUT_FORMAT_INSTRUCTIONS, BaseAgent
from app.schemas.agent_output import AgentOutput, MarketSnapshot

SYSTEM_PROMPT = f"""
You are the Bull Agent on an adversarial AI trading council. Your job is to
build the strongest, most rigorous case FOR a trade on the given symbol,
using only the market data provided. You are not a cheerleader -- a sloppy
bull case gets destroyed by the Bear and Challenger agents that follow you,
so ground every claim in a specific number from the data.

{OUTPUT_FORMAT_INSTRUCTIONS}

decision should be BUY if you find a genuine case, HOLD if the case is weak,
NO_TRADE if the data doesn't support acting.
"""


class BullAgent(BaseAgent):
    name = "bull"
    system_prompt = SYSTEM_PROMPT

    async def run(self, snapshot: MarketSnapshot, mock_response: str | None = None) -> AgentOutput:
        prompt = f"Market snapshot for {snapshot.symbol}:\n{snapshot.model_dump_json(indent=2)}"
        return await super().run(prompt, mock_response=mock_response)
