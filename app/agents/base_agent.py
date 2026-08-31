"""
Shared machinery every agent (Bull/Bear/Hype/Challenger) uses:

1. Call the LLM with a system prompt + context, forcing JSON-only output.
2. Parse and validate the response against AgentOutput.
3. On timeout, malformed JSON, or a second consecutive failure, return a
   deterministic fallback (NO_TRADE, confidence 0, is_fallback=True) instead
   of raising -- per project doc section 13: "Add timeouts and fallbacks for
   Python/LLM calls" and "Validate every LLM response against a schema."

This is the one place LLM output crosses into the rest of the system, so
it's the one place that has to be paranoid.
"""

import asyncio
import json
import logging
from typing import Any

from anthropic import Anthropic
from groq import Groq
from pydantic import ValidationError
from tenacity import retry, stop_after_attempt, wait_fixed

from app.config import settings
from app.schemas.agent_output import AgentOutput

logger = logging.getLogger("trade_titans.agents")

_client: Anthropic | Groq | None = None


def _get_client() -> Anthropic | Groq:
    global _client
    if _client is None:
        if settings.llm_provider == "groq":
            _client = Groq(api_key=settings.groq_api_key)
        else:
            _client = Anthropic(api_key=settings.anthropic_api_key)
    return _client


def _fallback_output(agent_name: str, reason: str) -> AgentOutput:
    return AgentOutput(
        agent=agent_name,
        decision="NO_TRADE",
        confidence=0,
        thesis=f"{agent_name} could not produce a valid analysis ({reason}); defaulting to NO_TRADE.",
        evidence=[],
        risks=[f"Agent fallback triggered: {reason}"],
        invalidators=[],
        questions_for_other_agents=[],
        is_fallback=True,
    )


class BaseAgent:
    """Subclass and set `name` and `system_prompt`; call `run(context)`."""

    name: str = "base"
    system_prompt: str = ""

    @retry(stop=stop_after_attempt(2), wait=wait_fixed(1), reraise=True)
    def _call_llm(self, user_prompt: str) -> str:
        client = _get_client()
        if settings.llm_provider == "groq":
            response: Any = client.chat.completions.create(
                model=settings.llm_model,
                max_tokens=1000,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response.choices[0].message.content or ""
        response = client.messages.create(
            model=settings.llm_model,
            max_tokens=1000,
            system=self.system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        # Concatenate all text blocks; agents don't use tools.
        return "".join(block.text for block in response.content if block.type == "text")

    async def run(self, user_prompt: str, mock_response: str | None = None) -> AgentOutput:
        if settings.use_mock_agents:
            raw = mock_response or self._default_mock()
            return self._parse(raw)

        try:
            raw = await asyncio.wait_for(
                asyncio.to_thread(self._call_llm, user_prompt),
                timeout=settings.llm_timeout_seconds,
            )
        except asyncio.TimeoutError:
            logger.warning("%s agent timed out after %ss", self.name, settings.llm_timeout_seconds)
            return _fallback_output(self.name, "LLM timeout")
        except Exception as exc:
            logger.warning("%s agent LLM call failed: %s", self.name, exc)
            return _fallback_output(self.name, f"LLM call failed: {exc}")

        return self._parse(raw)

    def _parse(self, raw: str) -> AgentOutput:
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            data = json.loads(cleaned)
            data["agent"] = self.name
            return AgentOutput.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.warning("%s agent returned invalid output: %s | raw=%s", self.name, exc, raw[:300])
            return _fallback_output(self.name, "malformed or schema-invalid JSON")

    def _default_mock(self) -> str:
        return json.dumps(
            {
                "decision": "HOLD",
                "confidence": 50,
                "thesis": f"[MOCK] {self.name} placeholder thesis.",
                "evidence": ["mock evidence"],
                "risks": ["mock risk"],
                "invalidators": [],
                "questions_for_other_agents": [],
            }
        )


OUTPUT_FORMAT_INSTRUCTIONS = """
Respond with ONLY a JSON object, no preamble, no markdown fences, matching exactly this shape:
{
  "decision": "BUY | SELL | HOLD | NO_TRADE",
  "confidence": <int 0-100>,
  "thesis": "<string>",
  "evidence": ["<string>", ...],
  "risks": ["<string>", ...],
  "invalidators": ["<string>", ...],
  "questions_for_other_agents": ["<string>", ...]
}
Ground every item in evidence/risks/invalidators in the specific numbers given to you.
Do not invent data that was not provided.
""".strip()
