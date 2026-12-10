"""Owner summary and vet note: LLM -> both checks -> one regeneration -> deterministic template.
An unchecked text is never returned."""
import json

from . import checks, facts, llm
from .facts import REASON_TEXT

SYSTEM = """You write a short plain-language summary of a dog gait measurement for the dog's owner, and a short technical note for a vet.
Use ONLY the facts JSON you are given. Do not use outside knowledge.
Rules:
- Every number you write must appear in the facts (you may round it). Do not compute new numbers. No units of distance.
- Never diagnose, name a condition, mention pain or injury, or judge the walk (no normal/abnormal/healthy/good/bad).
- Owner summary: 80 to 130 words, warm and plain, like talking to a friend. Say how many steps were found and used,
  the typical time a paw is on the ground per step and the step time (all legs together), why steps were left out,
  that the numbers describe this video only and are not a diagnosis, and that they can share the report with their vet.
  No joint angles and no per-leg lists in the owner summary.
- Vet note: 2 to 4 sentences, technical (stance, swing, cycle, duty factor, per-leg and joint range of motion if present).
- If verdict is needs_clearer_recording, give no step timings at all; explain why the video could not be measured.
Example owner summary (style only, its numbers are not yours): "We found 4 steps of your dog's front left leg in this
video and used 3. In those, his paw was on the ground for about 0.43 s of each 0.73 s step (about 59%). One step was
left out because his paw was hidden behind the handler. These numbers describe this one video only and are not a
diagnosis. You can share this report with your vet."
Return JSON: {"owner_summary": "...", "vet_note": "..."}"""
MAX_OWNER_WORDS = 170


def generate(analysis: dict) -> dict:
    f = facts.build(analysis)
    # The owner summary may only use the facts. The vet note may also quote params and per-cycle values,
    # but only for a usable clip: otherwise a parameter such as 0.6 could pass as a measurement.
    owner_allowed = checks.allowed_values(f)
    vet_allowed = owner_allowed | (checks.allowed_values(_numeric_context(analysis)) if f["verdict"] == "usable" else set())
    allowed = (owner_allowed, vet_allowed)
    cycle_ids = {c["cycle_id"] for c in analysis["cycles"]}
    calls, feedback = [], ""
    for attempt in (1, 2):
        text, log = llm.generate("summary", SYSTEM, json.dumps(f, indent=1) + feedback, json_mode=True)
        calls.append(log)
        result = _parse(text)
        if result is None:
            continue
        report = _check(result, allowed, cycle_ids)
        log["checks_passed"] = report["passed"]
        if report["passed"]:
            return {**result, "source": "llm" if attempt == 1 else "llm_regenerated", "checks": report, "llm_calls": calls}
        feedback = ("\n\nYour previous answer failed the checks. Numbers not in the facts: "
                    f"{report['number']['unmatched']}. Forbidden words: {report['language']['terms']}. "
                    f"Owner summary words: {report['length']['words']} (max {MAX_OWNER_WORDS}). Rewrite it.")
    result = template(f)
    return {**result, "source": "template", "checks": _check(result, allowed, cycle_ids), "llm_calls": calls}


def _numeric_context(analysis: dict) -> dict:
    """Numbers the vet note may quote besides the facts: params, video, camera summary, per-cycle metrics."""
    keep = ("strike_s", "off_s", "next_strike_s", "stance_s", "swing_s", "cycle_s", "duty_factor")
    return {"params": analysis["params"], "video": analysis["video"], "camera": analysis["camera_motion"],
            "totals": analysis["totals"], "segment": analysis["segment"],
            "cycles": [{k: c[k] for k in keep} | c.get("joints", {}) for c in analysis["cycles"]]}


def _parse(text: str | None) -> dict | None:
    try:
        data = json.loads(text)
        return {"owner_summary": str(data["owner_summary"]).strip(), "vet_note": str(data["vet_note"]).strip()}
    except (TypeError, ValueError, KeyError):
        return None


def _check(result: dict, allowed: tuple[set, set], cycle_ids: set) -> dict:
    owner = checks.number_check(result["owner_summary"], allowed[0], cycle_ids)
    vet = checks.number_check(result["vet_note"], allowed[1], cycle_ids)
    number = {"passed": owner["passed"] and vet["passed"], "unmatched": owner["unmatched"] + vet["unmatched"]}
    language = checks.language_check(result["owner_summary"] + "\n" + result["vet_note"])
    words = len(result["owner_summary"].split())
    length = {"passed": words <= MAX_OWNER_WORDS, "words": words}
    return {"passed": number["passed"] and language["passed"] and length["passed"], "number": number,
            "language": language, "length": length}


def template(f: dict) -> dict:
    """Deterministic fallback. Uses only facts, and passes both checks by construction (tested)."""
    if f["verdict"] != "usable":
        why = "; ".join(f["verdict_reasons"]) or "the video could not be measured reliably"
        owner = (f"We could not measure your dog's walking reliably from this video, so this report gives no step "
                 f"timings. The reason: {why}. A video filmed from the side, with the whole dog and all four paws in "
                 f"view for several steps, works best. You can share this report with your vet.")
        vet = f"Clip verdict: needs clearer recording ({why}). No gait metrics are reported for this clip."
        return {"owner_summary": owner, "vet_note": vet}
    a = f["all_legs"]
    left_out = ""
    if f["steps_left_out"]:
        reasons = "; ".join(f["left_out_reasons"])
        left_out = f" {f['steps_left_out']} steps were left out because {reasons}."
    owner = (f"We found {f['steps_found']} steps across your dog's legs in this video and used {f['steps_used']}. "
             f"In the steps we used, each paw was on the ground for about {a['mean_paw_on_ground_s']} s of each "
             f"{a['mean_step_cycle_s']} s step (about {a['mean_duty_factor_percent']:.0f}%).{left_out} "
             f"These numbers describe this video only and are not a diagnosis. You can share this report with your vet.")
    vet = (f"{f['steps_used']} of {f['steps_found']} step cycles accepted after the automatic quality gate. "
           f"Mean stance {a['mean_paw_on_ground_s']} s, swing {a['mean_paw_in_air_s']} s, cycle "
           f"{a['mean_step_cycle_s']} s, duty factor {a['mean_duty_factor_percent']:.0f}%. Timings are from 2D "
           f"landmarks on handheld phone footage with camera-motion compensation; no spatial scale.")
    return {"owner_summary": owner, "vet_note": vet}
