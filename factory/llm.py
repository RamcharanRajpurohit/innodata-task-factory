"""One small Gemini client: JSON in, JSON out, with a fallback list of models."""
import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
MODELS = os.environ.get("FACTORY_MODELS", "gemini-3-flash-preview,gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
# the Tribunal's agents: high-quota models; the solver's independence comes from seeing only instruction.md
AGENT_MODELS = os.environ.get("FACTORY_AGENT_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
calls = []  # every call made, for the run report: model, seconds, tokens in and out


def ask(system: str, prompt: str, schema: dict, thinking: str = "low", timeout: int = 420, models: list[str] | None = None, role: str = "author") -> dict:
    if not KEY:
        raise SystemExit("Set GEMINI_API_KEY (or GOOGLE_API_KEY) to run the factory.")
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"response_mime_type": "application/json", "response_json_schema": schema, "max_output_tokens": 32000},
    }
    last = None
    for model in models or MODELS:
        for attempt in range(4):
            started = time.time()
            # Gemini 3 takes a thinking level; Gemini 2.5 takes a token budget
            body["generationConfig"]["thinking_config"] = {"thinking_budget": {"low": 1024, "medium": 4096, "high": 8192}[thinking]} if "2.5" in model else {"thinking_level": thinking}
            request = urllib.request.Request(URL.format(model=model), json.dumps(body).encode(), {"content-type": "application/json", "x-goog-api-key": KEY})
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    data = json.load(response)
                text = "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"] if not part.get("thought"))
                usage = data.get("usageMetadata", {})
                calls.append({"role": role, "model": model, "seconds": round(time.time() - started, 1), "tokens_in": usage.get("promptTokenCount", 0), "tokens_out": usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)})
                return json.loads(text)
            except urllib.error.HTTPError as error:
                detail = error.read()
                last = f"{model}: HTTP {error.code} {detail[:200]!r}"
                if error.code == 429 and b"PerMinute" in detail:
                    time.sleep(35)  # the free tier's per-minute limit: wait it out and retry this model
                    continue
                if error.code == 429:
                    break  # this model's daily quota is spent: try the next one
                time.sleep(4)
            except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as error:
                last = f"{model}: {type(error).__name__} {str(error)[:200]}"
                time.sleep(4)
        print(f"  model fallback after: {last}")
    raise RuntimeError(f"every model failed; last: {last}")
