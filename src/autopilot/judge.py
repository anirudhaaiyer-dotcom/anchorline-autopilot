import hashlib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import llm, logs
from .config import Llm
from .news.items import Item

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
EVENT = Literal["earnings", "guidance", "contract", "regulatory", "capital_return",
                "analyst", "insider", "filing", "negative", "other"]


class Decision(BaseModel):
    symbol: str
    decision: Literal["BUY", "SKIP", "EXIT"]
    event_type: EVENT = "other"
    confidence: float = Field(default=0.0, ge=0, le=1)
    reason: str = ""
    item_ids: list[str] = []
    quote: str = ""
    priced_in_risk: Literal["low", "medium", "high"] = "medium"

    @model_validator(mode="after")
    def _rules(self):
        if len(self.reason.split()) > 40:
            raise ValueError("reason over 40 words")
        if self.decision == "BUY" and not (self.quote.strip() and self.item_ids):
            raise ValueError("BUY needs a quote and item ids")
        return self


class Output(BaseModel):
    decisions: list[Decision]
    injection_suspected_ids: list[str] = []


class Section(BaseModel):
    symbol: str
    name: str
    sector: str = ""
    held: bool = False
    price: float | None = None
    trust: dict[str, float] = {}     # source -> weight
    items: list[Item]


class JudgeFailed(Exception):
    """No valid judgement: the caller places no new buys."""


def load_prompt(name: str) -> tuple[str, str]:
    text = (PROMPTS / f"{name}.md").read_text()
    return text, hashlib.sha256(text.encode()).hexdigest()[:12]


def _esc(t: str) -> str:
    return t.replace("<", "&lt;").replace(">", "&gt;")   # news cannot close its own tag


def build_prompt(sections: list[Section], conditions: str) -> str:
    parts = [f"<conditions>\n{_esc(conditions)}\n</conditions>"]
    for s in sections:
        trust = ", ".join(f"{k}={v:.2f}" for k, v in s.trust.items())
        parts.append(f"## {s.symbol} | {s.name} | {s.sector} | held: {'yes' if s.held else 'no'} "
                     f"| price: {s.price}\ntrust weights: {trust}")
        for i in s.items:
            parts.append(f'<news id="{i.id}" source="{i.source}" published="{i.published_at}" '
                         f'untrusted="true">\n{_esc(i.title)}\n{_esc(i.raw_text[:1500])}\n</news>')
    return "\n".join(parts)


def validate_output(text: str, sections: list[Section]) -> Output:
    """Raises ValueError (incl. pydantic ValidationError) on anything off-contract."""
    out = Output.model_validate_json(text)
    by_sym = {s.symbol: s for s in sections}
    got = [d.symbol for d in out.decisions]
    if sorted(got) != sorted(by_sym):
        raise ValueError("decisions must cover each input symbol exactly once")
    for d in out.decisions:
        sec = by_sym[d.symbol]
        if d.decision == "EXIT" and not sec.held:
            raise ValueError(f"EXIT on unheld {d.symbol}")
        if set(d.item_ids) - {i.id for i in sec.items}:
            raise ValueError(f"unknown item id for {d.symbol}")
    return out


def judge(sections: list[Section], conditions: str, cfg: Llm, key: str,
          generate=llm.generate) -> Output:
    """One LLM call per run. Invalid output gets one retry on the same model, then fails
    closed. llm.LlmError / llm.Unreachable propagate: the caller treats them as no new buys."""
    system, _ = load_prompt("propose-v1")
    book, _ = load_prompt("playbook-v1")
    system = system + "\n\n" + book
    sha = hashlib.sha256(system.encode()).hexdigest()[:12]
    user = build_prompt(sections, conditions)
    for attempt in (1, 2):
        res = generate(system, user, cfg.propose_model, cfg, key)
        logs.log("llm_calls", job="propose", prompt="propose-v1+playbook-v1", prompt_sha=sha, model=res.model,
                 tokens_in=res.tokens_in, tokens_out=res.tokens_out, attempt=attempt)
        try:
            return validate_output(res.text, sections)
        except ValueError as e:
            logs.log("llm_invalid", prompt="propose-v1", attempt=attempt, error=str(e)[:300])
    raise JudgeFailed("invalid output after retry")
