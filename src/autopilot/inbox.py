"""Inbox: only mail from the one allowed sender whose top Authentication-Results from
mx.google.com show dkim or dmarc pass can change conditions, and only through a typed schema
clamped to limits.yaml. Everything else is logged (masked) and ignored. Never opens links or
attachments, never replies to anyone but REPORT_TO."""
import email
import hashlib
import email.policy
import email.utils
import json
import os
import re
from datetime import datetime, timezone

from pydantic import BaseModel, ValidationError, field_validator

from . import config, llm, logs
from .config import Limits, Llm

NUMERIC = ("max_position_pct", "target_position_pct", "max_hold_days", "max_open_positions",
           "max_new_entries_per_day", "cash_reserve_pct", "stop_loss_pct", "min_confidence")
LISTS = ("sector_blocklist", "symbol_blocklist", "symbol_watchlist")
# tightening direction per numeric field: True = a smaller value is the cautious one
SMALLER_IS_SAFER = {"max_position_pct": True, "target_position_pct": True, "max_hold_days": True,
                    "max_open_positions": True, "max_new_entries_per_day": True, "cash_reserve_pct": False,
                    "stop_loss_pct": True, "min_confidence": False}
MAX_BODY = 4000


def mask(addr: str) -> str:
    """a***@domain: the public logs never hold a full address."""
    local, _, dom = addr.partition("@")
    return f"{local[:1]}***@{dom}" if dom else "***"


def _from_addr(msg) -> str:
    return email.utils.parseaddr(str(msg.get("From", "")))[1].strip().lower()


def verify(raw: bytes, allowed: str) -> tuple[bool, str]:
    """(ok, reason). Exact From match AND the topmost Authentication-Results, whose authserv-id
    is mx.google.com, shows dkim=pass or dmarc=pass. ARC headers, display names, Reply-To and
    anything in the body are never consulted."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    if not allowed or _from_addr(msg) != allowed.strip().lower():
        return False, "sender_mismatch"
    ar = msg.get_all("Authentication-Results") or []
    if not ar:
        return False, "no_auth_results"
    top = " ".join(str(ar[0]).split()).lower()
    if top.split(";")[0].strip() != "mx.google.com":
        return False, "top_header_not_mx_google"
    if re.search(r"\b(dkim|dmarc)=pass\b", top):
        return True, "ok"
    return False, "auth_failed"


def body_text(raw: bytes) -> str:
    """First text/plain part only, capped. HTML and attachments are never read."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    part = msg.get_body(preferencelist=("plain",))
    return (part.get_content() if part else "")[:MAX_BODY]


class Change(BaseModel):
    field: str
    value: object


class Parsed(BaseModel):
    is_change: bool = False
    changes: list[Change] = []
    restrictions: list[str] = []
    unsupported: list[dict] = []
    ambiguities: list[str] = []

    @field_validator("changes")
    @classmethod
    def _cap(cls, v):
        return v[:20]


def _fields_note() -> str:
    """The prompt says 'supported fields' but cannot list them; derive the names from limits.yaml so they never drift."""
    lim = config.load_limits()
    return ("Supported fields (use these exact names; plain numbers in the stated unit, never fractions):\n"
            + "".join(f"- {k}\n" for k in lim.numeric)
            + "- sector_blocklist, symbol_blocklist, symbol_watchlist: list of strings (tickers in capitals)\n"
            "- paused: true or false\n- desk_notes: short text (max 400 chars) of market guidance for the analyst, only when the sender gives a view such as 'be cautious on banks'; empty string clears it\n- report_time_ist: \"HH:MM\" 24-hour India time\n"
            "Percent fields are percent numbers (6 means 6%); max_hold_days is days. Any other field is unsupported.")


def parse(text: str, subject: str, cfg: Llm, key: str, generate=llm.generate) -> Parsed:
    system = open("prompts/conditions-v1.md").read() + "\n" + _fields_note()
    user = f"<email_subject>{subject[:200]}</email_subject>\n<email_body>\n{text.replace('</email_body>', '')}\n</email_body>"
    res = generate(system, user, cfg.conditions_model, cfg, key)
    logs.log("llm_calls", job="conditions", prompt="conditions-v1", model=res.model, tokens_in=res.tokens_in,
             tokens_out=res.tokens_out, attempt=1)
    try:
        return Parsed(**json.loads(res.text))
    except (ValueError, ValidationError) as e:
        logs.log("llm_invalid", prompt="conditions-v1", error=str(e)[:200])
        return Parsed(ambiguities=["could not parse the email into a typed change"])


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _as_list(v) -> list:
    """Models sometimes send a list as a JSON string or 'A, B'; accept all three."""
    if isinstance(v, list):
        return v
    if isinstance(v, str) and v.strip().startswith("["):
        try:
            return json.loads(v)
        except ValueError:
            pass
    return re.split(r"[,\s]+", v) if isinstance(v, str) else [v]


def apply(parsed: Parsed, current: dict, limits: Limits) -> tuple[dict, list[str]]:
    """Merge typed changes into the effective conditions row. Numbers are clamped in code.
    Returns (new_row_fields, plain-language notes). Fields outside limits.yaml are unsupported."""
    row, notes = dict(current), []
    allowed = set(limits.numeric) | set(limits.other)
    for ch in parsed.changes:
        f, v = ch.field, ch.value
        if f == "desk_notes":
            # Text guidance for the judge only. It never reaches limits, sizing or the gate.
            text = re.sub(r"\s+", " ", str(v or "")).strip()[:400]
            row[f] = text
            notes.append(f"desk_notes: {'recorded for the analyst.' if text else 'cleared.'}")
        elif f not in allowed:
            notes.append(f"Unsupported field '{f}': not changeable by email.")
        elif f in limits.numeric:
            n = _num(v)
            if n is None:
                notes.append(f"{f}: '{v}' is not a number; ignored.")
                continue
            rng = limits.numeric[f]
            applied = min(max(n, rng.min), rng.max)
            if applied != n:
                notes.append(f"{f}: requested {n:g}, applied {applied:g} per committee rule.")
            else:
                notes.append(f"{f}: set to {applied:g}.")
            row[f] = int(applied) if f in ("max_hold_days", "max_open_positions", "max_new_entries_per_day") else applied
        elif f in LISTS:
            vals = [str(x).strip().upper() if f != "sector_blocklist" else str(x).strip()
                    for x in _as_list(v) if str(x).strip()]
            row[f] = sorted(set(vals))
            notes.append(f"{f}: now {row[f] or 'empty'}.")
        elif f == "paused":
            row[f] = v is True or str(v).lower() in ("true", "yes", "pause", "paused", "1")
            notes.append("Trading paused." if row[f] else "Trading resumed.")
        elif f == "report_time_ist":
            if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v)):
                row[f] = str(v)
                notes.append(f"report_time_ist: recorded as {v}. The report schedule is fixed, so it still goes at 19:00 IST.")
            else:
                notes.append(f"report_time_ist: '{v}' is not HH:MM; ignored.")
    for u in parsed.unsupported:
        notes.append(f"Unsupported: {u.get('request', '')[:80]} ({u.get('reason', '')[:80]}).")
    for r in parsed.restrictions:
        notes.append(f"Restriction noted, not applied automatically: {r[:100]}")
    return row, notes


def latest_conditions() -> dict:
    rows = logs.read("conditions")
    return {k: v for k, v in rows[-1].items() if k not in ("ts", "version", "source", "notes")} if rows else {}


def ack_letter(subject: str, version: int, notes: list[str], now: datetime) -> tuple[str, str]:
    """Formal confirmation of receipt to the squad address. Built in code from the applied notes, never by the model."""
    base = re.sub(r"^\s*((re|fwd?):\s*)+", "", subject, flags=re.I).strip() or "your instruction"
    lines = ["Dear Karthik,", "", "We confirm we have received your email and have updated the pilot's conditions "
             f"(version {version}), in effect from {now:%d %B %Y, %H:%M} UTC:", ""]
    lines += [f"- {n}" for n in notes]
    lines += ["", "If you named a later start date, the change took effect now. The daily report keeps going to this address each evening.",
              "", "Yours sincerely,", "Anchorline Autopilot", "Research and Execution Desk, Anchorline Capital"]
    return f"Re: {base}", "\n".join(lines)


def process_message(raw: bytes, msg_id: str, cfg: Llm, limits: Limits, key: str, allowed: str,
                    generate=llm.generate, ack=None) -> str:
    """One message end to end. Returns a status word. `ack(subject, text)` sends the acknowledgement
    to REPORT_TO (injected; None means log only)."""
    msg_id = hashlib.sha256(msg_id.encode()).hexdigest()[:16]   # a Message-ID looks like an address; the public log keeps only a hash
    if any(r.get("msg_id") == msg_id for r in logs.read("inbox")):
        return "already_processed"
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    who, subject = mask(_from_addr(msg)), str(msg.get("Subject", ""))[:120]
    ok, why = verify(raw, allowed)
    if not ok:
        logs.log("inbox", msg_id=msg_id, status="ignored", reason=why)   # never the sender or subject of mail we do not act on
        return "ignored"
    parsed = parse(body_text(raw), subject, cfg, key, generate)
    if not parsed.is_change or not parsed.changes:
        logs.log("inbox", msg_id=msg_id, sender=who, subject=subject, status="no_change",
                 ambiguities=parsed.ambiguities, unsupported=len(parsed.unsupported))
        return "no_change"
    new, notes = apply(parsed, latest_conditions(), limits)
    version = len(logs.read("conditions")) + 1
    logs.log("conditions", version=version, source="email", notes=notes, **new)
    logs.log("inbox", msg_id=msg_id, sender=who, subject=subject, status="applied", version=version, notes=notes)
    if ack:
        ack(*ack_letter(subject, version, notes, datetime.now(timezone.utc)))
    return "applied"


def fetch_unseen(allowed: str, limit: int = 20):
    """Yield (msg_id, raw bytes) for UNSEEN mail. BODY.PEEK keeps flags untouched; dedupe is by
    Message-ID in the inbox log. Read-only IMAP, no deletes, no flag changes."""
    import imaplib
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=30) as m:
        m.login(os.environ["BOT_GMAIL_ADDRESS"], os.environ["BOT_GMAIL_APP_PASSWORD"])
        m.select("INBOX", readonly=True)
        _, data = m.search(None, "UNSEEN")
        for num in (data[0].split() or [])[-limit:]:
            _, parts = m.fetch(num, "(BODY.PEEK[])")
            raw = parts[0][1]
            mid = str(email.message_from_bytes(raw, policy=email.policy.default).get("Message-ID", num.decode()))
            yield mid, raw


def run_inbox(env_cfg: Llm, limits: Limits, key: str, generate=llm.generate, ack=None, source=None) -> dict:
    allowed = os.environ.get("ALLOWED_SENDER", "")
    if not allowed:
        logs.log("inbox", status="error", reason="ALLOWED_SENDER not set")
        return {"status": "skipped", "note": "ALLOWED_SENDER not set"}
    counts: dict[str, int] = {}
    for mid, raw in (source or fetch_unseen)(allowed):
        st = process_message(raw, mid, env_cfg, limits, key, allowed, generate, ack)
        counts[st] = counts.get(st, 0) + 1
    logs.log("inbox_runs", at=datetime.now(timezone.utc).isoformat(), **counts)
    return {"status": "ok", **counts}

