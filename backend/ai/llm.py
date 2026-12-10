"""Gemini client. Returns the text plus a log record (model, tokens, latency, cost) for every call."""
import os
import time

DEFAULT_MODEL = "gemini-2.5-flash"


def generate(kind: str, system: str, prompt: str, json_mode: bool = False) -> tuple[str | None, dict]:
    """(text, log). text is None when the call fails; the caller then uses its deterministic template."""
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    log = {"kind": kind, "model": model, "tokens_in": 0, "tokens_out": 0, "latency_ms": 0, "cost_usd": 0.0,
           "error": None}
    start = time.perf_counter()
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        resp = client.models.generate_content(
            model=model, contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system, temperature=0.2, max_output_tokens=800,
                response_mime_type="application/json" if json_mode else "text/plain",
                thinking_config=types.ThinkingConfig(thinking_budget=0)))
        usage = resp.usage_metadata
        log["tokens_in"] = usage.prompt_token_count or 0
        log["tokens_out"] = usage.candidates_token_count or 0
        text = resp.text
    except Exception as e:  # missing key, quota, network, overloaded model: all fall back to the template
        log["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        text = None
    log["latency_ms"] = round((time.perf_counter() - start) * 1000)
    # Free tier: no charge. Recorded anyway so a paid model only needs a price here.
    return text, log
