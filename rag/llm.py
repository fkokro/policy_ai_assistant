"""One function, two providers. Swap private (Ollama) and cloud (Gemini) with LLM_PROVIDER in .env."""
import json
import os
import re
import urllib.error
import urllib.request

from config import GEMINI_MODEL, LLM_PROVIDER, OLLAMA_MODEL, OLLAMA_URL


def provider_label() -> str:
    return f"{LLM_PROVIDER}:{OLLAMA_MODEL if LLM_PROVIDER == 'ollama' else GEMINI_MODEL}"


def generate(prompt: str, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
    if LLM_PROVIDER == "ollama":
        return _ollama(prompt, system, temperature, json_mode)
    if LLM_PROVIDER == "gemini":
        return _gemini(prompt, system, temperature, json_mode)
    raise RuntimeError(f"Unknown LLM_PROVIDER '{LLM_PROVIDER}'. Use 'ollama' or 'gemini'.")


def _ollama(prompt, system, temperature, json_mode) -> str:
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": OLLAMA_MODEL, "messages": messages, "stream": False, "options": {"temperature": temperature}}
    if json_mode:
        body["format"] = "json"
    request = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            data = json.loads(response.read())
    except urllib.error.URLError as e:
        raise RuntimeError(f"Can't reach Ollama at {OLLAMA_URL}. Is the Ollama app running, and did you run "
                           f"`ollama pull {OLLAMA_MODEL}`?") from e
    return data["message"]["content"].strip()


_gemini_client = None


def _get_gemini_client():
    global _gemini_client
    if _gemini_client is None:
        from google import genai
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Set GEMINI_API_KEY in .env, or use LLM_PROVIDER=ollama")
        _gemini_client = genai.Client(api_key=key)
    return _gemini_client


def _gemini(prompt, system, temperature, json_mode) -> str:
    from google.genai import types

    response = _get_gemini_client().models.generate_content(
        model=GEMINI_MODEL, contents=prompt,
        config=types.GenerateContentConfig(system_instruction=system or None, temperature=temperature,
                                           response_mime_type="application/json" if json_mode else None))
    return (response.text or "").strip()


def parse_json(text: str):
    """LLMs sometimes wrap JSON in ``` fences or add a sentence. Recover the JSON object if possible."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return None
    return None
