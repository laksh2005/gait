"""'Ask about this report': refuse out-of-scope questions in code, answer the rest from the facts only,
and run both checks on every answer."""
import json

from . import checks, facts, llm, summary
from .terms import QUESTION_TOPICS

_TOPICS = {name: checks.compile_terms(patterns) for name, patterns in QUESTION_TOPICS.items()}

REFUSALS = {
    "diagnosis": "This report can't tell you that. It measures how your dog's paws moved in this video only; it "
                 "can't say whether anything is wrong, or why.",
    "treatment": "This report can't tell you that. It can't recommend any medicine, dose or treatment.",
    "comparison": "This report can't tell you that. It describes this video only, so it can't compare your dog "
                  "with other dogs or with earlier videos.",
    "distance": "This report can't tell you that. The video has no known scale, so it can't measure distances in "
                "centimetres or any other real-world unit. It only measures step timing, in seconds.",
}
VET_LINE = "Your vet can help with this question. You can share this report with them: {link}"

SYSTEM = """You answer a dog owner's question about one gait measurement report.
Use ONLY the facts JSON you are given and the glossary. Do not use outside knowledge.
Rules:
- Every number you write must appear in the facts (you may round it). Do not compute new numbers. No units of distance.
- Never diagnose, name a condition, mention pain or injury, or judge the walk (no normal/abnormal/healthy/good/bad).
- If the facts do not answer the question, say this report can't tell them that.
- At most 80 words, plain language. Answer in the language of the question if it is English or Hindi."""

GLOSSARY = {
    "step (cycle)": "one full repeat of the same paw: from the paw touching the ground to it touching the ground again",
    "stance": "the part of a step when the paw is on the ground",
    "swing": "the part of a step when the paw is in the air",
    "duty factor": "the share of the step the paw spends on the ground (stance divided by the whole step)",
    "range of motion": "how much a joint angle changed during one step, as seen from the side in 2D",
    "left out": "steps the automatic quality check could not measure reliably; the reason is listed for each",
}


def classify(question: str) -> str | None:
    """The out-of-scope topic of a question, or None if the report may answer it."""
    for name, pattern in _TOPICS.items():
        if pattern.search(question) or pattern.search(checks.normalise(question)):
            return name
    if not checks.language_check(question)["passed"]:
        return "diagnosis"  # any banned term in the question (pain, limp, ...) asks for a diagnosis
    return None


def answer(analysis: dict, question: str, share_link: str) -> dict:
    question = question.strip()[:500]
    topic = classify(question)
    if topic:
        text = REFUSALS[topic] + " " + VET_LINE.format(link=share_link)
        return {"answer": text, "refused": True, "topic": topic, "source": "refusal",
                "checks": _check(text, set(), set()), "llm_calls": []}

    f = facts.build(analysis)
    allowed = checks.allowed_values(f)  # answers go to the owner: facts only
    cycle_ids = {c["cycle_id"] for c in analysis["cycles"]}
    prompt = json.dumps({"facts": f, "glossary": GLOSSARY, "question": question}, ensure_ascii=False, indent=1)
    calls, feedback = [], ""
    for attempt in (1, 2):
        text, log = llm.generate("ask", SYSTEM, prompt + feedback)
        calls.append(log)
        if not text:
            continue
        text = text.strip()
        report = _check(text, allowed, cycle_ids)
        log["checks_passed"] = report["passed"]
        if report["passed"]:
            return {"answer": text, "refused": False, "topic": None,
                    "source": "llm" if attempt == 1 else "llm_regenerated", "checks": report, "llm_calls": calls}
        feedback = (f"\n\nYour previous answer failed the checks. Numbers not in the facts: "
                    f"{report['number']['unmatched']}. Forbidden words: {report['language']['terms']}. Rewrite it.")
    text = ("I can only repeat what this report measured. " + summary.template(f)["owner_summary"])
    return {"answer": text, "refused": False, "topic": None, "source": "template",
            "checks": _check(text, allowed, cycle_ids), "llm_calls": calls}


def _check(text: str, allowed: set, cycle_ids: set) -> dict:
    number, language = checks.number_check(text, allowed, cycle_ids), checks.language_check(text)
    return {"passed": number["passed"] and language["passed"], "number": number, "language": language}
