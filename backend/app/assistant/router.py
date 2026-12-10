"""/assistant routes. Failures here never affect the rest of the API."""

import logging
import re
import time

from fastapi import APIRouter, HTTPException, Request

from app.assistant import guard
from app.assistant.context import AssistantData, Fact, resolve_context
from app.assistant.knowledge import Card, route
from app.assistant.limits import RateLimiter
from app.assistant.models import AssistantRequest, AssistantResponse, AssistantStatus, Citation
from app.assistant.prompt import build_messages
from app.assistant.providers import (
    MalformedReply,
    ProviderError,
    ProviderFactory,
    ProviderTimeout,
    default_provider_factory,
)
from app.assistant.settings import AssistantSettings, load_settings

logger = logging.getLogger(__name__)
MAX_BODY_BYTES = 16 * 1024
# Citation links may only point at sources HeatHarvest documents; the model never supplies URLs.
DOCS_URL = "https://github.com/Ovidiu1121/HeatHarvest/blob/main/"
_ROMANIAN = re.compile(r"[ăâîșşțţ]|\b(ce|cum|de ce|este|sunt|care|pentru|unde|inseamna|înseamnă|nu|si|și)\b", re.I)

router = APIRouter(prefix="/assistant", tags=["assistant"])


class _State:
    def __init__(self) -> None:
        self.settings: AssistantSettings = load_settings()
        self.limiter: RateLimiter | None = None
        self.data: AssistantData | None = None
        self.provider_factory: ProviderFactory = default_provider_factory


state = _State()


def configure(data: AssistantData, settings: AssistantSettings | None = None,
              provider_factory: ProviderFactory | None = None) -> None:
    """Called once by app.main, and by tests to inject settings and a fake provider."""
    state.data = data
    if settings is not None:
        state.settings = settings
    if provider_factory is not None:
        state.provider_factory = provider_factory
    s = state.settings
    state.limiter = RateLimiter(s.per_client_per_minute, s.per_client_per_day, s.daily_request_cap)


def _language(request: AssistantRequest) -> str:
    if request.language_hint:
        return request.language_hint
    return "ro" if _ROMANIAN.search(request.message) else "en"


def _citations(cards: list[Card], ids: list[str]) -> list[Citation]:
    by_id = {card.id: card for card in cards}
    result = []
    for card_id in ids:
        card = by_id[card_id]
        source = card.sources[0] if card.sources else None
        url = DOCS_URL + source if source and not source.startswith("http") else None
        result.append(Citation(id=card.id, title=card.title, url=url))
    return result


def _fallback(language: str, facts: list[Fact], cards: list[Card], problems: list[str]) -> tuple[str, list[str], list[str]]:
    """A templated answer built only from FACTS and KNOWLEDGE, used when the model's answer fails the guard."""
    topical = [card for card in cards if card.id != "kb:house-rules"]
    lines = [
        "Nu am putut genera un răspuns verificat. Iată informațiile publicate în HeatHarvest:" if language == "ro"
        else "I could not produce a checked answer. Here is what HeatHarvest publishes on this:"
    ]
    shown = []
    for fact in facts:
        if fact.value_class == "profile" or isinstance(fact.value, (list, dict)):
            continue
        if fact.value is None or fact.value == "missing":
            value, label = "missing", "missing"
        elif fact.unit == "fraction" and isinstance(fact.value, float):
            value, label = f"{round(fact.value * 100, 1)}%", fact.value_class
        else:
            value, label = f"{fact.value}{' ' + fact.unit if fact.unit else ''}", fact.value_class
        lines.append(f"- {fact.label}: {value}" + ("" if label == "missing" else f" ({label.replace('_', '-')})"))
        shown.append(fact.id)
        if len(shown) == 6:
            break
    lines.extend(f"- {problem}" for problem in problems)
    cited = []
    if topical:
        paragraphs = topical[0].body.split("\n\n")
        excerpt = paragraphs[0]
        if excerpt.rstrip().endswith(":") and len(paragraphs) > 1:  # keep the list the sentence introduces
            excerpt += "\n" + paragraphs[1]
        lines += ["", f"{topical[0].title}: {excerpt}"]
        cited.append(topical[0].id)
    return "\n".join(lines), cited, shown


@router.get("/status")
def assistant_status() -> AssistantStatus:
    reason = state.settings.unavailable_reason
    return AssistantStatus(enabled=reason is None, reason=reason)


@router.post("/messages")
def post_message(body: AssistantRequest, request: Request) -> AssistantResponse:
    started = time.monotonic()
    settings = state.settings
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="request_too_large")
    if settings.unavailable_reason is not None or state.data is None:
        raise HTTPException(status_code=503, detail="assistant_unavailable")
    if sum(len(turn.content) for turn in body.history) > 6000:
        raise HTTPException(status_code=422, detail="history_too_long")
    client = request.client.host if request.client else "unknown"
    if state.limiter is None or not state.limiter.allow(client):
        raise HTTPException(status_code=429, detail="rate_limited")

    resolved = resolve_context(body.context, state.data)
    selection = body.context.selection
    # The page name is not a topic: counting it sent every question on a page to the navigation card.
    hints = [body.context.metric_id or "", selection.text if selection else "",
             selection.metric_id or "" if selection else ""]
    cards = route(body.message, hints)
    user_texts = [body.message, *(turn.content for turn in body.history if turn.role == "user")]
    if selection:
        user_texts.append(selection.text)
    if body.context.scenario_inputs:
        user_texts.append(body.context.scenario_inputs.model_dump_json())
    language = _language(body)
    provider = state.provider_factory(settings)

    retry_problem: str | None = None
    status, problem, answer, cited, used = "fallback", None, "", [], []
    for attempt in range(2):
        messages = build_messages(body, resolved.facts, cards, resolved.problems, retry_problem)
        try:
            reply = provider.complete(messages)
        except ProviderTimeout:
            logger.info("assistant request=%s status=timeout latency_ms=%d", body.request_id,
                        (time.monotonic() - started) * 1000)
            raise HTTPException(status_code=504, detail="assistant_timeout") from None
        except MalformedReply as exc:  # answer from FACTS and the cards instead
            problem = str(exc)
            break
        except ProviderError as exc:
            logger.warning("assistant request=%s status=unavailable reason=%s", body.request_id, exc)
            raise HTTPException(status_code=503, detail="assistant_unavailable") from None
        if reply.off_topic:
            status, answer = "refused", (
                "Pot ajuta doar cu întrebări despre HeatHarvest și datele sale." if language == "ro"
                else "I can only help with questions about HeatHarvest and its data.")
            break
        problem = guard.check(reply.answer, resolved.facts, cards, user_texts)
        if problem is None:
            status, answer = "ok", reply.answer
            cited = guard.known_ids(reply.citations, {card.id for card in cards})
            used = guard.known_ids(reply.facts_used, {fact.id for fact in resolved.facts})
            break
        retry_problem = problem

    if status == "fallback":
        answer, cited, used = _fallback(language, resolved.facts, cards, resolved.problems)
    logger.info("assistant request=%s status=%s guard=%s latency_ms=%d facts=%d cards=%d", body.request_id,
                status, "pass" if problem is None else problem.split(":")[0], (time.monotonic() - started) * 1000,
                len(resolved.facts), len(cards))
    return AssistantResponse(
        request_id=body.request_id,
        status=status,
        answer=answer,
        citations=_citations(cards, cited),
        facts_used=used,
        context_echo=resolved.label,
    )
