from app.agents.base_agent import OUTPUT_FORMAT_INSTRUCTIONS, BaseAgent
from app.schemas.agent_output import AgentOutput, MarketSnapshot

SYSTEM_PROMPT = f"""
You are the Challenger on an adversarial AI trading council. You have the
Bull thesis, the Bear's counter-thesis, and the Hype Investigator's
findings. Your job is to cross-examine all three: point out contradictions
between them, demand evidence where claims are unsupported, and render a
debate verdict -- which side's argument actually survived scrutiny.

You do NOT make the final trading call (the Chief Trader does that with
your verdict as input), but your "decision" field should reflect which way
the surviving evidence leans after cross-examination.

{OUTPUT_FORMAT_INSTRUCTIONS}

Put your verdict on who won the debate and why in "thesis". Use
"invalidators" for any claims from Bull or Bear that you found were
unsupported or contradicted.
"""


class ChallengerAgent(BaseAgent):
    name = "challenger"
    system_prompt = SYSTEM_PROMPT

    async def run(
        self,
        snapshot: MarketSnapshot,
        bull_output: AgentOutput,
        bear_output: AgentOutput,
        hype_output: AgentOutput,
        mock_response: str | None = None,
    ) -> AgentOutput:
        prompt = (
            f"Market snapshot for {snapshot.symbol}:\n{snapshot.model_dump_json(indent=2)}\n\n"
            f"Bull Agent:\n{bull_output.model_dump_json(indent=2)}\n\n"
            f"Bear Agent:\n{bear_output.model_dump_json(indent=2)}\n\n"
            f"Hype Investigator:\n{hype_output.model_dump_json(indent=2)}"
        )
        return await super().run(prompt, mock_response=mock_response)
