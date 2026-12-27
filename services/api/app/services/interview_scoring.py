"""Practice-answer scoring. A rules rubric always runs; a model may replace the number but never the lists.
STAR: situation 15, task 15, action 30, result 25, reflection 5, clarity 10.
Technical: coverage of expected points 70, structure and length 15, specificity 15.
The score is a keyword and structure score, not a judgement of whether the answer is correct.
"""
from __future__ import annotations
import logging
import re
from typing import Any
from pydantic import BaseModel, Field, StrictInt
from app.ai.base import LLMProvider
from app.ai.redact import redact_text
from app.services.rewrite import strip_name_tokens
logger = logging.getLogger("skillradar.ai")
MAX_ANSWER_CHARS = 4000
MAX_ATTEMPTS_PER_PREP = 200
_WORDS = re.compile(r"[A-Za-z0-9'’-]+")
_SENTENCES = re.compile(r"[^.!?\n]+[.!?]?")
_SITUATION = ("when ", "at my", "at the", "during", "the situation", "context", "we were", "our team", "the project", "background", "was faced", "company", "at a ")
_TASK = ("my role", "my task", "i was responsible", "i was asked", "i needed to", "i had to", "my goal", "the goal", "objective", "tasked", "was responsible", "my job was")
_ACTION_VERB = re.compile(
    r"\bI\s+(?:\w+ed|built|led|wrote|ran|made|took|chose|set up|began|drew|held|found|brought|taught|gave|did|decided|spoke|worked|met|sent|designed)\b"
)
_RESULT_WORDS = ("result", "as a result", "reduced", "increased", "improved", "saved", "delivered", "achieved", "outcome", "led to", "cut ", "grew", "shipped", "resolved", "faster")
_NUMBER = re.compile(r"\d")
_REFLECTION = ("learned", "learnt", "lesson", "next time", "differently", "in hindsight", "reflect", "taught me")
_EXAMPLE = ("for example", "for instance", "e.g.", "such as", "in my experience", "i have used", "i used")
_TRADEOFF = ("trade-off", "tradeoff", "downside", "however", "whereas", "versus", "instead of", "compared to", "drawback", "on the other hand")
_BECAUSE = ("because", "in production", "so that", "therefore", "which means", "this means")
class AIScore(BaseModel):
    score: StrictInt = Field(ge=0, le=100)
    feedback: str = Field(default="", max_length=600)
def _count(text: str, cues: tuple[str, ...]) -> int:
    return sum(1 for cue in cues if cue in text)
def _words(text: str) -> int:
    return len(_WORDS.findall(text))
def _sentences(text: str) -> int:
    return len([s for s in _SENTENCES.findall(text) if len(_WORDS.findall(s)) >= 3])
def _tiered(count: int, full: int, half: int, maximum: int) -> int:
    if count >= full:
        return maximum
    return round(maximum / 2) if count >= half else 0
def score_star(answer: str) -> dict[str, Any]:
    lowered = " " + answer.lower() + " "
    words, sentences = _words(answer), _sentences(answer)
    actions = len(set(m.group(0).lower() for m in _ACTION_VERB.finditer(answer)))
    result_hits = _count(lowered, _RESULT_WORDS)
    breakdown = {
        "situation": _tiered(_count(lowered, _SITUATION), 2, 1, 15),
        "task": _tiered(_count(lowered, _TASK), 2, 1, 15),
        "action": 30 if actions >= 4 else 24 if actions == 3 else 16 if actions == 2 else 8 if actions == 1 else 0,
        "result": (13 if result_hits >= 2 else 8 if result_hits == 1 else 0) + (12 if _NUMBER.search(answer) else 0),
        "reflection": 5 if _count(lowered, _REFLECTION) else 0,
        "clarity": 10 if 80 <= words <= 350 and sentences >= 3 else 5 if 40 <= words <= 600 else 0,
    }
    maximum = {"situation": 15, "task": 15, "action": 30, "result": 25, "reflection": 5, "clarity": 10}
    covered = [name.capitalize() for name, value in breakdown.items() if value >= maximum[name] / 2 and name != "clarity"]
    missed = [name.capitalize() for name, value in breakdown.items() if value < maximum[name] / 2 and name != "clarity"]
    tips = {
        "Situation": "Open with the context: where you were, which team or project, and when.",
        "Task": "Say what your own responsibility or goal was.",
        "Action": "Describe what you did in the first person, step by step, with 'I' and past-tense verbs.",
        "Result": "Close with the outcome and a number if you have one, such as time saved or errors reduced.",
        "Reflection": "Add one line on what you learned or would do differently.",
    }
    advice = [tips[name] for name in missed if name in tips]
    if breakdown["clarity"] < 10:
        advice.append("Aim for roughly 80 to 350 words in at least three sentences.")
    return {"score": min(100, sum(breakdown.values())), "breakdown": breakdown, "covered": covered, "missed": missed, "tips": advice}
def score_technical(answer: str, expected_points: list[list[str]]) -> dict[str, Any]:
    lowered = answer.lower()
    covered, missed = [], []
    for stems in expected_points:
        (covered if any(stem.lower() in lowered for stem in stems) else missed).append(stems[0])
    total = max(1, len(expected_points))
    words, sentences = _words(answer), _sentences(answer)
    structure = 15 if words >= 60 and sentences >= 3 else 9 if words >= 30 else 4 if words >= 10 else 0
    specificity = (5 if _count(lowered, _EXAMPLE) else 0) + (5 if _count(lowered, _TRADEOFF) else 0) + (5 if _count(lowered, _BECAUSE) else 0)
    breakdown = {"coverage": round(70 * len(covered) / total), "structure": structure, "specificity": specificity}
    tips = []
    if missed:
        tips.append("Cover these points: " + ", ".join(missed) + ".")
    if structure < 15:
        tips.append("Give a fuller answer: around 60 words or more in at least three sentences.")
    if specificity < 15:
        tips.append("Add a concrete example, a trade-off and a reason ('because', 'in production').")
    return {"score": min(100, sum(breakdown.values())), "breakdown": breakdown, "covered": covered, "missed": missed, "tips": tips}
def _ai_prompt(question: str, answer: str, names: list[str]) -> str:
    body = (
        "Score this interview answer from 0 to 100 for relevance, structure and specificity. "
        'Respond with JSON only: {"score": <integer 0-100>, "feedback": "<two short sentences>"}.\n'
        f"QUESTION: {question}\nANSWER: {answer}"
    )
    return strip_name_tokens(redact_text(body), names)
def _try_ai(providers: list[LLMProvider | None], prompt: str) -> AIScore | None:
    for provider in providers:
        if provider is None:
            continue
        try:
            return AIScore.model_validate(provider.complete_json(prompt, AIScore.model_json_schema()))
        except Exception as exc:  # noqa: BLE001  (timeout, HTTP, invalid JSON or schema: keep the rules score)
            logger.warning("ai answer score degraded", extra={"parser": getattr(provider, "name", "unknown"), "error_class": type(exc).__name__})
    return None
def score_answer(
    question: dict[str, Any],
    answer: str,
    *,
    use_ai: bool = False,
    llm: LLMProvider | None = None,
    fallback: LLMProvider | None = None,
    names: list[str] | None = None,
) -> dict[str, Any]:
    """question is a bank entry from interview.question_index(). Returns score, mode, breakdown, covered, missed, tips, ai_feedback."""
    answer = answer.strip()[:MAX_ANSWER_CHARS]
    result = score_star(answer) if question["kind"] == "behavioural" else score_technical(answer, question["expected_points"])
    result["mode"] = "rules"
    result["ai_feedback"] = None
    if use_ai and answer:
        ai = _try_ai([llm, fallback], _ai_prompt(question.get("question") or question.get("prompt", ""), answer, names or []))
        if ai is not None:
            result["score"], result["mode"], result["ai_feedback"] = ai.score, "ai", ai.feedback.strip() or None
    return result
