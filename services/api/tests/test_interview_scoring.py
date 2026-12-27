from __future__ import annotations
from app.services.interview import question_index
from app.services.interview_scoring import MAX_ANSWER_CHARS, score_answer
STRONG_STAR = (
    "When I was a backend engineer at a payments company, our team faced repeated checkout outages during peak sales. "
    "My role was to find the cause and I was responsible for the fix. I traced the failures to a connection pool limit. "
    "I wrote a load test, I changed the pool settings, I added alerts and I presented the plan to the team. "
    "As a result, errors fell by 90% and checkout was 30% faster. I learned to load test before every release."
)
VAGUE = "We had some problems and it was sorted in the end."
def test_strong_star_answer_scores_higher_than_vague():
    question = question_index()["star-problem_solving"]
    strong = score_answer(question, STRONG_STAR)
    vague = score_answer(question, VAGUE)
    assert strong["score"] > vague["score"] + 40
    assert strong["mode"] == "rules" and strong["ai_feedback"] is None
    assert {"Situation", "Task", "Action", "Result"} <= set(strong["covered"])
    assert "Result" in vague["missed"] and vague["tips"]
    assert sum(strong["breakdown"].values()) == strong["score"]
def test_star_weights_sum_to_100_for_a_perfect_answer():
    question = question_index()["star-initiative"]
    assert score_answer(question, STRONG_STAR)["score"] <= 100
def test_technical_coverage_lists_and_no_model_needed():
    question = question_index()["python-1"]
    good = score_answer(
        question,
        "The GIL means only one thread runs Python bytecode at a time, so threads do not speed up CPU work. "
        "For example, in production I used multiprocessing for CPU-heavy jobs because separate processes avoid the lock. "
        "However, threads are fine for i/o, and asyncio is another option for i/o bound services.",
    )
    thin = score_answer(question, "Python is a language.")
    assert good["score"] > thin["score"]
    assert good["covered"] and "gil" in good["covered"]
    assert thin["missed"] and thin["tips"]
    assert good["breakdown"]["coverage"] > 0 and good["breakdown"]["specificity"] == 15
def test_answer_is_capped():
    question = question_index()["python-1"]
    result = score_answer(question, "gil " * 5000)
    assert result["score"] <= 100
    assert MAX_ANSWER_CHARS == 4000
class _Fake:
    name = "fake"
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []
    def complete_json(self, prompt, schema):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply
def test_ai_score_is_used_when_valid_and_redacted():
    question = question_index()["python-1"]
    fake = _Fake({"score": 77, "feedback": "Clear. Add an example."})
    result = score_answer(question, "The GIL limits threads. Mail me at jo@example.test, Alex Example.", use_ai=True, llm=fake, names=["Alex Example"])
    assert result["score"] == 77 and result["mode"] == "ai" and result["ai_feedback"] == "Clear. Add an example."
    assert result["covered"]
    assert "jo@example.test" not in fake.prompts[0] and "Alex" not in fake.prompts[0]
def test_invalid_ai_output_falls_back_to_rules():
    question = question_index()["python-1"]
    rules = score_answer(question, "The GIL limits threads.")["score"]
    for reply in ({"score": 150, "feedback": ""}, {"score": "90", "feedback": ""}, {"score": 55.5, "feedback": ""}, {"nope": 1}, RuntimeError("boom")):
        result = score_answer(question, "The GIL limits threads.", use_ai=True, llm=_Fake(reply))
        assert result["mode"] == "rules" and result["score"] == rules
