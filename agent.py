#!/usr/bin/env python3
"""
Telegram Report Agent
Collects messages from a Telegram channel/group, processes them with a local
Gemma model via Ollama, and saves structured JSON output daily.
"""

import json
import sys
import logging
from datetime import date
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(Path(__file__).parent / "agent.log"),
    ]
)
log = logging.getLogger(__name__)


def load_config() -> dict:
    config_path = Path(__file__).parent / "config.yaml"
    with open(config_path) as f:
        return yaml.safe_load(f)


def check_ollama(base_url: str, model: str) -> bool:
    import requests
    try:
        r = requests.get(f"{base_url}/api/tags", timeout=5)
        r.raise_for_status()
        tags = r.json()
        available = [m["name"] for m in tags.get("models", [])]
        if not any(model.split(":")[0] in m for m in available):
            log.warning(f"Model '{model}' not found in Ollama. Available: {available}")
            log.warning(f"Run: ollama pull {model}")
            return False
        return True
    except Exception as e:
        log.error(f"Cannot reach Ollama at {base_url}: {e}")
        log.error("Make sure Ollama is running: `ollama serve`")
        return False


def save_output(result: dict, output_dir: str) -> Path:
    out_dir = Path(__file__).parent / output_dir
    out_dir.mkdir(exist_ok=True)
    today = date.today().isoformat()
    out_file = out_dir / f"report_{today}.json"
    with open(out_file, "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return out_file


def run():
    log.info("=== Telegram Report Agent starting ===")
    config = load_config()

    tg_cfg = config["telegram"]
    ol_cfg = config["ollama"]
    out_cfg = config["output"]

    # 1. Check Ollama is available
    log.info(f"Checking Ollama ({ol_cfg['model']})...")
    if not check_ollama(ol_cfg["base_url"], ol_cfg["model"]):
        sys.exit(1)

    # 2. Collect messages from Telegram
    log.info(f"Collecting messages from: {tg_cfg['channel']}")
    from telegram_collector import run_collector
    messages = run_collector(
        channel=tg_cfg["channel"],
        lookback_hours=tg_cfg["lookback_hours"],
        session_name=tg_cfg["session_name"],
        max_messages=out_cfg.get("max_messages", 0),
    )
    log.info(f"Collected {len(messages)} messages.")

    # 3. Process with local LLM
    log.info(f"Processing with {ol_cfg['model']}...")
    from llm_processor import process_messages
    result = process_messages(
        messages=messages,
        base_url=ol_cfg["base_url"],
        model=ol_cfg["model"],
        timeout=ol_cfg.get("timeout", 120),
    )

    # 4. Save output
    out_file = save_output(result, out_cfg["directory"])
    log.info(f"Report saved: {out_file}")
    if "email" in config:
        from email_sender import send_report_email
        send_report_email(result, config["email"])

    # 5. Print summary to console
    print("\n" + "="*60)
    print(f"DAILY REPORT — {result.get('date', date.today().isoformat())}")
    print("="*60)
    print(f"Messages processed : {result.get('message_count', 0)}")
    print(f"Summary            : {result.get('summary', 'N/A')}")
    print(f"Sentiment          : {result.get('sentiment', {}).get('overall', 'N/A')} "
          f"(score: {result.get('sentiment', {}).get('score', 0):.2f})")
    print(f"Action items       : {len(result.get('action_items', []))}")
    print(f"Key metrics        : {len(result.get('key_metrics', []))}")
    print(f"Top topics         : {', '.join(result.get('top_topics', []))}")
    print(f"\nFull report: {out_file}")
    print("="*60)


if __name__ == "__main__":
    run()
