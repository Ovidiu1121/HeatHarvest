"""Language-model providers. Only the backend talks to them; requests carry no user identifiers."""

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.assistant.settings import AssistantSettings

logger = logging.getLogger(__name__)

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
# Gemini's OpenAI-compatible endpoint (https://ai.google.dev/gemini-api/docs/openai); same request and reply shape.
GEMINI_CHAT_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
        "facts_used": {"type": "array", "items": {"type": "string"}},
        "scope": {"type": "string", "enum": ["heatharvest", "off_topic"]},
    },
    "required": ["answer", "citations", "facts_used", "scope"],
    "additionalProperties": False,
}


class ProviderError(Exception):
    """The provider failed or returned something unusable. The message is safe to log."""


class ProviderTimeout(ProviderError):
    pass


class MalformedReply(ProviderError):
    """The provider answered, but not with the JSON we asked for."""


class QuotaExceeded(ProviderError):
    """The provider refused the model for quota or rate limits (HTTP 429)."""


@dataclass
class ModelReply:
    answer: str
    citations: list[str]
    facts_used: list[str]
    off_topic: bool = False


class Provider(Protocol):
    def complete(self, messages: list[dict[str, str]]) -> ModelReply: ...


def parse_reply(text: str) -> ModelReply:
    try:
        data = json.loads(text)
    except (TypeError, json.JSONDecodeError) as exc:
        raise MalformedReply("reply was not JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("answer"), str) or not data["answer"].strip():
        raise MalformedReply("reply had no answer")
    citations = [item for item in data.get("citations", []) if isinstance(item, str)]
    facts = [item for item in data.get("facts_used", []) if isinstance(item, str)]
    return ModelReply(answer=data["answer"].strip(), citations=citations, facts_used=facts,
                      off_topic=data.get("scope") == "off_topic")


class OpenAIProvider:
    """OpenAI chat completions, and Gemini through its OpenAI-compatible endpoint (provider "gemini")."""

    def __init__(self, settings: AssistantSettings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.Client(timeout=settings.timeout_s)
        self._url = GEMINI_CHAT_URL if settings.provider == "gemini" else OPENAI_CHAT_URL

    def _body(self, messages: list[dict[str, str]]) -> dict:
        body = {
            "model": self._settings.model,
            "messages": messages,
            "temperature": 0.2,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "heatharvest_answer", "strict": True, "schema": ANSWER_SCHEMA},
            },
        }
        if self._settings.provider == "gemini":
            # Current Gemini models always "think" first, and thinking counts against an output cap, so a
            # cap sized for the answer could cut the JSON off. Keep thinking low and leave the cap out.
            body["reasoning_effort"] = "low"
        else:
            body["max_completion_tokens"] = self._settings.max_output_tokens
            # Ask the provider not to keep the exchange for its own product features.
            body["store"] = False
        return body

    def complete(self, messages: list[dict[str, str]]) -> ModelReply:
        body = self._body(messages)
        fallback = self._settings.fallback_model
        try:
            return self._send(body)
        except QuotaExceeded:
            # Free tiers have small daily limits per model; another model usually still has quota.
            if not fallback or fallback == body["model"]:
                raise
            logger.info("assistant provider quota reached for the main model; using the fallback model")
            return self._send({**body, "model": fallback})

    def _send(self, body: dict) -> ModelReply:
        headers = {"Authorization": f"Bearer {self._settings.api_key}"}
        last_error: ProviderError = ProviderError("no attempt")
        for attempt in range(2):  # One retry for server errors and dropped connections only.
            try:
                response = self._client.post(self._url, json=body, headers=headers)
            except httpx.TimeoutException as exc:
                # A slow model is usually still slow a moment later; retrying would only double the wait.
                raise ProviderTimeout("provider timed out") from exc
            except httpx.HTTPError as exc:
                last_error = ProviderError(f"provider unreachable ({type(exc).__name__})")
                continue
            if response.status_code >= 500:
                last_error = ProviderError(f"provider error {response.status_code}")
                continue
            if response.status_code == 429:
                raise QuotaExceeded("provider rejected the request (429)")
            if response.status_code != 200:
                # Never echo provider bodies: they can contain account details.
                raise ProviderError(f"provider rejected the request ({response.status_code})")
            try:
                payload = response.json()
                usage = payload.get("usage") or {}
                logger.info("assistant provider usage prompt=%s completion=%s",
                            usage.get("prompt_tokens"), usage.get("completion_tokens"))
                return parse_reply(payload["choices"][0]["message"]["content"])
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise MalformedReply("provider reply had an unexpected shape") from exc
        raise last_error


class FakeProvider:
    """Offline provider for development, tests and demos without a key (ASSISTANT_PROVIDER=fake).

    It does not understand the question: it answers with the opening of the best matching knowledge
    card in the prompt, so it never invents numbers and never calls the network.
    """

    _HEADER = re.compile(r"^\[(kb:[a-z0-9-]+)\] .+$", re.M)

    @classmethod
    def _cards(cls, prompt: str) -> list[tuple[str, str]]:
        start = prompt.find("KNOWLEDGE:\n")
        if start < 0:
            return []
        block = prompt[start + len("KNOWLEDGE:\n"):]
        # The knowledge block ends where the next prompt section begins.
        end = re.search(r"\n\n(?:CONTEXT PROBLEMS:|<untrusted_|LANGUAGE HINT:)", block)
        block = block[:end.start()] if end else block
        headers = list(cls._HEADER.finditer(block))
        return [(header.group(1), block[header.end():headers[i + 1].start() if i + 1 < len(headers) else len(block)].strip())
                for i, header in enumerate(headers)]

    @staticmethod
    def _opening(body: str) -> str:
        """The first paragraph, plus the next one when the first introduces it (ends with a colon)."""
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", body) if part.strip()]
        if not paragraphs:
            return ""
        if paragraphs[0].endswith(":") and len(paragraphs) > 1:
            return f"{paragraphs[0]}\n\n{paragraphs[1]}"
        return paragraphs[0]

    def complete(self, messages: list[dict[str, str]]) -> ModelReply:
        prompt = messages[1]["content"] if len(messages) > 1 else ""
        topical = [card for card in self._cards(prompt) if card[0] != "kb:house-rules" and card[1]]
        if not topical:
            return ModelReply("I can only explain HeatHarvest data and how to use the platform.", [], [],
                              off_topic=True)
        card_id, body = topical[0]
        return ModelReply(self._opening(body), [card_id], [])


ProviderFactory = Callable[[AssistantSettings], Provider]


def default_provider_factory(settings: AssistantSettings) -> Provider:
    if settings.provider == "fake":
        return FakeProvider()
    return OpenAIProvider(settings)
