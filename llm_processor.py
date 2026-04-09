"""
Process messages through a local Gemma model via Ollama.
"""

import json
import requests
from datetime import date


EXTRACTION_PROMPT = """You are an analyst. You will receive a batch of messages collected from a Telegram channel over the past 24 hours.

Extract the following fields and return ONLY valid JSON (no markdown, no explanation):

{{
  "date": "{date}",
  "message_count": <number of messages>,
  "summary": "<2-4 sentence overview of what was discussed or reported today>",
  "key_metrics": [
    {{"metric": "<name>", "value": "<value>", "context": "<brief context>"}}
  ],
  "action_items": [
    {{"item": "<task or follow-up>", "owner": "<person if mentioned, else null>", "due": "<date/time if mentioned, else null>"}}
  ],
  "sentiment": {{
    "overall": "<positive|neutral|negative>",
    "score": <float from -1.0 (very negative) to 1.0 (very positive)>,
    "notes": "<brief explanation>"
  }},
  "top_topics": ["<topic1>", "<topic2>", "<topic3>"]
}}

If a field has no data, use an empty list [] or null as appropriate.

--- MESSAGES START ---
{messages}
--- MESSAGES END ---"""


def format_messages_for_prompt(messages: list[dict]) -> str:
    lines = []
    for msg in messages:
        lines.append(f"[{msg['date']}] {msg['sender']}: {msg['text']}")
    return "\n".join(lines)


def call_ollama(prompt: str, base_url: str, model: str, timeout: int) -> str:
    url = f"{base_url}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.1,
            "num_predict": 2048,
        }
    }
    response = requests.post(url, json=payload, timeout=timeout)
    response.raise_for_status()
    return response.json()["response"]


def process_messages(messages: list[dict], base_url: str, model: str, timeout: int) -> dict:
    """
    Send all messages to the local Gemma model and parse the structured output.
    For large message sets, splits into chunks and merges results.
    """
    if not messages:
        return {
            "date": date.today().isoformat(),
            "message_count": 0,
            "summary": "No messages collected today.",
            "key_metrics": [],
            "action_items": [],
            "sentiment": {"overall": "neutral", "score": 0.0, "notes": "No data."},
            "top_topics": [],
        }

    # Chunk if needed (Gemma context limit protection: ~200 messages per chunk)
    chunk_size = 200
    chunks = [messages[i:i+chunk_size] for i in range(0, len(messages), chunk_size)]

    if len(chunks) == 1:
        return _process_chunk(chunks[0], base_url, model, timeout)

    # Multi-chunk: process each, then merge
    print(f"Processing {len(chunks)} chunks...")
    chunk_results = []
    for i, chunk in enumerate(chunks):
        print(f"  Chunk {i+1}/{len(chunks)} ({len(chunk)} messages)...")
        result = _process_chunk(chunk, base_url, model, timeout)
        chunk_results.append(result)

    return _merge_results(chunk_results, len(messages), base_url, model, timeout)


def _process_chunk(messages: list[dict], base_url: str, model: str, timeout: int) -> dict:
    formatted = format_messages_for_prompt(messages)
    prompt = EXTRACTION_PROMPT.format(
        date=date.today().isoformat(),
        messages=formatted
    )
    raw = call_ollama(prompt, base_url, model, timeout)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Attempt to extract JSON from the response
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(raw[start:end])
        raise ValueError(f"Could not parse LLM response as JSON:\n{raw[:500]}")


MERGE_PROMPT = """You are an analyst. Below are multiple partial summaries from different batches of the same day's Telegram messages.

Merge them into a single unified JSON report. Return ONLY valid JSON (no markdown, no explanation):

{{
  "date": "{date}",
  "message_count": {total_count},
  "summary": "<unified 2-4 sentence overview>",
  "key_metrics": [...all unique metrics combined...],
  "action_items": [...all unique action items combined...],
  "sentiment": {{
    "overall": "<positive|neutral|negative based on weighted average>",
    "score": <float -1.0 to 1.0>,
    "notes": "<brief explanation>"
  }},
  "top_topics": [<up to 5 most prominent topics>]
}}

--- PARTIAL SUMMARIES ---
{summaries}
--- END ---"""


def _merge_results(results: list[dict], total_count: int, base_url: str, model: str, timeout: int) -> dict:
    summaries = json.dumps(results, indent=2)
    prompt = MERGE_PROMPT.format(
        date=date.today().isoformat(),
        total_count=total_count,
        summaries=summaries
    )
    raw = call_ollama(prompt, base_url, model, timeout)
    try:
        merged = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        merged = json.loads(raw[start:end])
    merged["message_count"] = total_count
    return merged
