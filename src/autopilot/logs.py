import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

SECRET_ENVS = (
    "ALPACA_API_KEY", "ALPACA_SECRET_KEY", "ALPACA_ACCOUNT_NUMBER", "GEMINI_API_KEY",
    "BOT_GMAIL_APP_PASSWORD", "BOT_GMAIL_ADDRESS", "ALLOWED_SENDER", "REPORT_TO", "SEC_USER_AGENT",
)
KEY_SHAPES = re.compile(r"\b(?:PK|AK)[A-Z0-9]{16,}\b|AIza[0-9A-Za-z_\-]{30,}|\bsk-[A-Za-z0-9_\-]{20,}")


def data_dir() -> Path:
    return Path(os.environ.get("AUTOPILOT_DATA_DIR", "data"))


def redact(obj):
    """Recursively mask configured secret values and key-shaped strings."""
    secrets = [v for k in SECRET_ENVS if len(v := os.environ.get(k, "")) >= 6]
    if isinstance(obj, str):
        for s in secrets:
            obj = obj.replace(s, "[REDACTED]")
        return KEY_SHAPES.sub("[REDACTED]", obj)
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    return obj


def log(name: str, **record) -> None:
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    row = redact({"ts": datetime.now(timezone.utc).isoformat(), **record})
    with open(d / f"{name}.jsonl", "a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def read(name: str) -> list[dict]:
    p = data_dir() / f"{name}.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x] if p.exists() else []
