import json
import logging
import re
from typing import Any

import httpx
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.core.shared_config import CATEGORY_DEPARTMENT_MAPPINGS, LOCKED_CATEGORIES
from app.models.enums import Day0Category

logger = logging.getLogger(__name__)

LLM_BASE_URL = settings.LLM_BASE_URL
LLM_API_KEY = settings.LLM_API_KEY
LLM_MODEL = settings.LLM_MODEL
LLM_USE_FEW_SHOT = settings.LLM_USE_FEW_SHOT
RAG_LLM_MODEL = settings.RAG_LLM_MODEL
LLM_TIMEOUT_SECONDS = float(settings.LLM_TIMEOUT_SECONDS)

SYSTEM_PROMPT = """You are a civic complaint triage classifier for a municipal corporation.
Classify each citizen complaint into EXACTLY ONE of the following 6 category keys:
- road_damage: Potholes, broken/cracked roads, sinkholes, damaged footpaths, speed breakers, bridge/flyover surface damage.
- garbage_sanitation: Uncollected garbage, overflowing bins, illegal dumping, burning trash, dead animals, filthy public toilets, biomedical/hazardous waste.
- streetlight_electrical: Dead/flickering streetlights, leaning/fallen electric poles, sparking transformers, open feeder boxes, snapped/live power wires.
- water_supply: Clean drinking-water pipe leaks/bursts, low/no water pressure, contaminated/muddy tap water, broken standposts/handpumps.
- drainage_flooding: Blocked/overflowing storm drains or nallahs, sewage backup, open/missing manhole covers, waterlogging/flooded streets or underpasses.
- other: Noise, stray/rabid animals, illegal parking/encroachment, fallen dry trees (no power lines), unstable hoardings/walls, construction hazards, park maintenance.

Rules:
- Citizens often write long personal stories, emotional venting, or mention minor background details (weather, traffic, nearby shops). Ignore backstory and focus strictly on the PRIMARY actionable municipal hazard requiring immediate departmental dispatch.
- If a complaint describes multiple hazards, pick the PRIMARY physical hazard.
- If the core issue does not belong to the first 5 infrastructure categories, output "other".
- Output ONLY valid JSON: {"category": "<one_of_the_6_keys>"} with no extra text."""

FEW_SHOT_EXAMPLES: list[dict[str, str]] = [
    {"role": "user", "content": "Huge pothole outside St. Mary School gate causing bikes to slip."},
    {"role": "assistant", "content": '{"category": "road_damage"}'},
    {"role": "user", "content": "garbge not picked up for 5 days near sector 14 market, bad smel"},
    {"role": "assistant", "content": '{"category": "garbage_sanitation"}'},
    {"role": "user", "content": "Three street lamps dead on main park road, pitch dark after 7pm."},
    {"role": "assistant", "content": '{"category": "streetlight_electrical"}'},
    {"role": "user", "content": "Main drinking water pipeline burst near block C, clean water wasting since morning."},
    {"role": "assistant", "content": '{"category": "water_supply"}'},
    {"role": "user", "content": "Nala is choked with plastic and dirty sewage water is flooding the whole lane."},
    {"role": "assistant", "content": '{"category": "drainage_flooding"}'},
    {"role": "user", "content": "Loudspeakers playing music past midnight near the community hall."},
    {"role": "assistant", "content": '{"category": "other"}'},
]

# Keyword fallback map for offline execution when Ollama/cloud endpoint is unreachable
KEYWORD_HEURISTICS: list[tuple[str, list[str]]] = [
    ("road_damage", ["pothole", "cracked road", "broken road", "asphalt", "sinkhole", "footpath", "speed breaker", "pavement"]),
    ("garbage_sanitation", ["garbage", "trash", "rubbish", "waste", "dustbin", "litter", "dump", "filth", "dead animal", "smell"]),
    ("streetlight_electrical", ["streetlight", "street light", "electric pole", "live wire", "sparking", "transformer", "blackout", "lamp post"]),
    ("water_supply", ["water supply", "pipeline burst", "clean water", "drinking water", "tap water", "water leakage", "no water"]),
    ("drainage_flooding", ["drain", "sewage", "gutter", "waterlogging", "flooding", "manhole", "overflowing drain", "choked nala", "flooded"]),
]


class LLMCategoryOutput(BaseModel):
    category: Day0Category


class LLMClient:
    """Reusable OpenAI-SDK wrapper for local Ollama, Groq, or OpenRouter (Track A & RAG)."""

    def __init__(
        self,
        base_url: str = LLM_BASE_URL,
        api_key: str = LLM_API_KEY,
        model: str = LLM_MODEL,
        timeout: float = LLM_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = base_url
        self.default_model = model
        try:
            self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        except Exception as e:
            logger.warning(f"Failed to initialize OpenAI client: {e}")
            self.client = None

    def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 128,
        json_mode: bool = False,
    ) -> str:
        if self.client is None:
            raise RuntimeError("LLM client not available")
        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = self.client.chat.completions.create(**kwargs)
        return (response.choices[0].message.content or "").strip()


# Track A classifier client: fine-tuned local Ollama model (32-token strict JSON)
shared_llm_client = LLMClient(
    base_url=LLM_BASE_URL,
    api_key=LLM_API_KEY,
    model=LLM_MODEL,
    timeout=LLM_TIMEOUT_SECONDS,
)

# Track F RAG client: base instruct model (long-form SOP prose)
rag_llm_client = LLMClient(
    base_url=LLM_BASE_URL,
    api_key=LLM_API_KEY,
    model=RAG_LLM_MODEL,
    timeout=LLM_TIMEOUT_SECONDS,
)


def _model_matches(target: str, available_ids: list[str]) -> bool:
    target_low = target.strip().lower()
    for mid in available_ids:
        low = mid.strip().lower()
        if low == target_low or low.split(":")[0] == target_low:
            return True
    return False


def check_ollama_models(timeout: float = 2.0) -> dict[str, Any]:
    """
    Queries GET {LLM_BASE_URL}/models to verify both the classification model
    (urbanpulse-classifier) and RAG model (llama3.2:3b) are available.
    """
    base = LLM_BASE_URL.rstrip("/")
    url = f"{base}/models"
    info: dict[str, Any] = {
        "llm_base_url": LLM_BASE_URL,
        "classification_model": LLM_MODEL,
        "rag_model": RAG_LLM_MODEL,
        "use_few_shot": LLM_USE_FEW_SHOT,
        "ollama_reachable": False,
        "classification_model_ready": False,
        "rag_model_ready": False,
        "available_models": [],
    }
    try:
        resp = httpx.get(url, timeout=timeout)
        if resp.status_code == 200:
            payload = resp.json()
            ids = [str(item.get("id", "")) for item in payload.get("data", []) if item.get("id")]
            info["ollama_reachable"] = True
            info["available_models"] = ids
            info["classification_model_ready"] = _model_matches(LLM_MODEL, ids)
            info["rag_model_ready"] = _model_matches(RAG_LLM_MODEL, ids)

            if not info["classification_model_ready"]:
                logger.warning(
                    f"[LLM Health] Classification model '{LLM_MODEL}' not found in Ollama ({url}). "
                    "Fix: cd other_tracks/Model/urbanpulse-llama-gguf && ollama create urbanpulse-classifier -f Modelfile"
                )
            if not info["rag_model_ready"]:
                logger.warning(
                    f"[LLM Health] RAG model '{RAG_LLM_MODEL}' not found in Ollama ({url}). "
                    f"Pull it via: ollama pull {RAG_LLM_MODEL}"
                )
    except Exception as exc:
        logger.warning(
            f"[LLM Health] Could not reach Ollama at {url} ({exc}). "
            "Ensure Ollama is running and run: cd other_tracks/Model/urbanpulse-llama-gguf && ollama create urbanpulse-classifier -f Modelfile"
        )
    return info


def _heuristic_classify(text: str) -> str:
    low = text.lower()
    for cat, kws in KEYWORD_HEURISTICS:
        if any(kw in low for kw in kws):
            return cat
    return "other"


def classify_complaint_text(
    text: str,
    client: LLMClient = shared_llm_client,
    use_few_shot: bool | None = None,
    allow_fallback: bool = True,
) -> dict[str, Any]:
    """
    Track A: Classify complaint text into one of 6 locked categories using zero-shot v2
    on the fine-tuned Ollama model (`urbanpulse-classifier`) or few-shot on cloud fallbacks.
    Returns: {"category": "road_damage", "department": "Public Works", "fallback_used": False, "model_used": "urbanpulse-classifier"}
    """
    few_shot_enabled = LLM_USE_FEW_SHOT if use_few_shot is None else use_few_shot

    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if few_shot_enabled:
        messages.extend(FEW_SHOT_EXAMPLES)
    messages.append({"role": "user", "content": text.strip()})

    try:
        raw = client.chat(
            messages=messages,
            temperature=0.0,
            max_tokens=32,
            json_mode=True,
        )
        cleaned = raw.strip()
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r"\{.*?\}", cleaned, re.DOTALL)
            if not match:
                raise
            payload = json.loads(match.group(0))

        if isinstance(payload, dict) and isinstance(payload.get("category"), str):
            payload["category"] = payload["category"].strip().lower()

        parsed = LLMCategoryOutput.model_validate(payload)
        cat = parsed.category.value
        if cat in LOCKED_CATEGORIES:
            model_name = getattr(client, "default_model", LLM_MODEL) or LLM_MODEL
            logger.info(f"[Track A] Classified complaint as '{cat}' via model='{model_name}' (few_shot={few_shot_enabled})")
            return {
                "category": cat,
                "department": CATEGORY_DEPARTMENT_MAPPINGS.get(cat, "General Administration"),
                "fallback_used": False,
                "model_used": model_name,
            }
    except (json.JSONDecodeError, ValidationError, KeyError, Exception) as exc:
        logger.debug(f"[LLM Classifier] LLM inference unavailable or invalid output ({exc}). Using fallback.")
        if not allow_fallback:
            raise RuntimeError(f"LLM classification failed: {exc}")

    if not allow_fallback:
        raise RuntimeError("LLM classification returned an invalid category.")

    fallback_cat = _heuristic_classify(text)
    return {
        "category": fallback_cat,
        "department": CATEGORY_DEPARTMENT_MAPPINGS.get(fallback_cat, "General Administration"),
        "fallback_used": True,
        "model_used": "rule_heuristic_v1",
    }
