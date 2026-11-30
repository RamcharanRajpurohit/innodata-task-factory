"""One small Gemini client: JSON in, JSON out, with a fallback list of models."""
import json
import os
import time
import urllib.error
import urllib.request

KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
MODELS = os.environ.get("FACTORY_MODELS", "gemini-3-flash-preview,gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
calls = []  # every call made, for the run report: model, seconds, tokens in and out


def ask(system: str, prompt: str, schema: dict, thinking: str = "low", timeout: int = 420) -> dict:
    if not KEY:
        raise SystemExit("Set GEMINI_API_KEY (or GOOGLE_API_KEY) to run the factory.")
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"response_mime_type": "application/json", "response_json_schema": schema, "max_output_tokens": 32000, "thinking_config": {"thinking_level": thinking}},
    }
    last = None
    for model in MODELS:
        for attempt in range(2):
            started = time.time()
            request = urllib.request.Request(URL.format(model=model), json.dumps(body).encode(), {"content-type": "application/json", "x-goog-api-key": KEY})
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    data = json.load(response)
                text = "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"] if not part.get("thought"))
                usage = data.get("usageMetadata", {})
                calls.append({"model": model, "seconds": round(time.time() - started, 1), "tokens_in": usage.get("promptTokenCount", 0), "tokens_out": usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)})
                return json.loads(text)
            except urllib.error.HTTPError as error:
                last = f"{model}: HTTP {error.code} {error.read()[:200]!r}"
                if error.code == 429:
                    break  # this model's quota is spent: try the next one
                time.sleep(4)
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as error:
                last = f"{model}: {type(error).__name__} {str(error)[:200]}"
                time.sleep(4)
        print(f"  model fallback after: {last}")
    raise RuntimeError(f"every model failed; last: {last}")
