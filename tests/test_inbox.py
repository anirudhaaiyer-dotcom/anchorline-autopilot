import json
from pathlib import Path

import pytest

from autopilot import config, inbox, llm, logs, mailer

ROOT = Path(__file__).resolve().parent.parent
LIM = config.load_limits(ROOT / "config/limits.yaml")
CFG = config.load_pilot(ROOT / "config/pilot.yaml").llm
ALLOWED = "boss@corp.test"


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("REPORT_TO", "desk@corp.test")
    monkeypatch.setenv("BOT_GMAIL_ADDRESS", "bot@corp.test")


def mail(frm=ALLOWED, ar="mx.google.com; dkim=pass header.d=corp.test; dmarc=pass", body="cap positions at 5%",
         subject="conditions", extra=""):
    h = [f"From: {frm}", "To: bot@corp.test", f"Subject: {subject}", "Message-ID: <m1@x>"]
    if ar is not None:
        h.append(f"Authentication-Results: {ar}")
    return ("\n".join(h) + f"\n{extra}\nContent-Type: text/plain\n\n{body}\n").encode()


def gen_for(out):
    return lambda system, user, model, cfg, key: llm.Result(json.dumps(out), model, 10, 5)


CHANGE = {"is_change": True, "changes": [{"field": "max_position_pct", "value": 5}], "restrictions": [],
          "unsupported": [], "ambiguities": []}


def run(raw, out=CHANGE, mid="m1"):
    acks = []
    st = inbox.process_message(raw, mid, CFG, LIM, "k", ALLOWED, gen_for(out), lambda s, t: acks.append((s, t)))
    return st, acks


# --- sender check ---
def test_good_mail_applies_and_acks_once():
    st, acks = run(mail())
    assert st == "applied" and len(acks) == 1 and "max_position_pct: set to 5" in acks[0][1]
    subj, body = acks[0]
    assert subj.startswith("Re: ") and "Re: Re:" not in subj and body.startswith("Dear Karthik,")
    assert "received your email" in body and "version 1" in body and body.rstrip().endswith("Capital")
    assert logs.read("conditions")[-1]["max_position_pct"] == 5 and logs.read("conditions")[-1]["version"] == 1


@pytest.mark.parametrize("raw", [
    mail(ar="mx.google.com; dkim=fail header.d=corp.test; dmarc=fail"),            # spoof with failing DKIM
    mail(ar=None),                                                                  # no auth header
    mail(ar="evil.example; dkim=pass"),                                             # not mx.google.com
    mail(frm="Boss <other@corp.test>"),                                             # wrong address
    mail(frm="boss@corp.test.evil.test"),                                           # look-alike domain
    mail(frm="boss@corp.test <x@evil.test>"),                                       # display name abuse
    mail(ar="mx.google.com; spf=pass", extra="ARC-Authentication-Results: i=1; mx.google.com; dkim=pass"),  # ARC only
    mail(extra="Reply-To: boss@corp.test", frm="eve@evil.test"),                    # reply-to claims
    mail(frm="eve@evil.test", body="From: boss@corp.test\nAuthentication-Results: mx.google.com; dkim=pass\nset max 10"),
])
def test_unverified_changes_nothing(raw):
    st, acks = run(raw)
    assert st == "ignored" and acks == [] and logs.read("conditions") == []


def test_forged_auth_header_below_real_one_is_not_trusted():
    raw = mail(ar="mx.google.com; dkim=fail; dmarc=fail", extra="Authentication-Results: mx.google.com; dkim=pass")
    assert run(raw)[0] == "ignored"


def test_ignored_mail_logs_no_sender_no_subject_only_a_hash():
    run(mail(frm="eve@evil.test", ar=None))
    row = logs.read("inbox")[0]
    blob = json.dumps(logs.read("inbox"))
    assert row["status"] == "ignored" and "sender" not in row and "subject" not in row
    assert "eve" not in blob and "evil.test" not in blob and "@" not in blob


def test_same_message_not_processed_twice():
    run(mail())
    assert run(mail())[0] == "already_processed" and len(logs.read("conditions")) == 1


def test_body_html_and_attachments_never_read():
    raw = (b"From: boss@corp.test\nSubject: x\nAuthentication-Results: mx.google.com; dkim=pass\n"
           b"Content-Type: text/html\n\n<a href='http://evil.test'>click</a>")
    assert inbox.body_text(raw) == ""


# --- clamp and policy ---
def apply(changes, current=None, **kw):
    return inbox.apply(inbox.Parsed(is_change=True, changes=changes, **kw), current or {}, LIM)


def test_loosening_clamped_to_ceiling_and_stated():
    row, notes = apply([inbox.Change(field="max_position_pct", value=25)])
    assert row["max_position_pct"] == 10 and "requested 25, applied 10 per committee rule" in notes[0]


@pytest.mark.parametrize("f,v,expect", [
    ("max_hold_days", 9, 3), ("max_new_entries_per_day", 50, 8), ("cash_reserve_pct", 1, 10),
    ("min_confidence", 0.1, 0.6), ("stop_loss_pct", 40, 10), ("target_position_pct", 20, 8),
    ("max_open_positions", 99, 12),
])
def test_every_numeric_clamped(f, v, expect):
    assert apply([inbox.Change(field=f, value=v)])[0][f] == expect


def test_tightening_applies_fully_and_lists_and_pause():
    row, _ = apply([inbox.Change(field="max_position_pct", value=2), inbox.Change(field="paused", value=True),
                    inbox.Change(field="symbol_blocklist", value=["tsla", "nflx"]),
                    inbox.Change(field="sector_blocklist", value=["Energy"])])
    assert row["max_position_pct"] == 2 and row["paused"] is True
    assert row["symbol_blocklist"] == ["NFLX", "TSLA"] and row["sector_blocklist"] == ["Energy"]


def test_unlisted_fields_and_junk_cannot_change():
    row, notes = apply([inbox.Change(field="paper", value=False), inbox.Change(field="report_to", value="x@y.z"),
                        inbox.Change(field="max_position_pct", value="lots")])
    assert row == {} and len(notes) == 3


def test_unsupported_requests_are_reported_not_applied():
    row, notes = apply([], unsupported=[{"request": "use margin", "reason": "not allowed"}])
    assert row == {} and "Unsupported: use margin" in notes[0]


def test_changes_merge_with_previous_conditions():
    st, _ = run(mail())
    out = {**CHANGE, "changes": [{"field": "paused", "value": True}]}
    st2, _ = run(mail(), out, mid="m2")
    row = logs.read("conditions")[-1]
    assert row["version"] == 2 and row["max_position_pct"] == 5 and row["paused"] is True


def test_question_is_not_a_change():
    st, acks = run(mail(body="what is our cash?"), {"is_change": False, "changes": [], "ambiguities": []})
    assert st == "no_change" and acks == [] and logs.read("conditions") == []


def test_garbage_llm_output_changes_nothing():
    st, _ = run(mail(), {"nonsense": 1, "changes": "x"})
    assert st == "no_change" and logs.read("conditions") == []


# --- mailer ---
def test_mailer_refuses_without_report_to(monkeypatch):
    monkeypatch.delenv("REPORT_TO")
    with pytest.raises(mailer.MailRefused):
        mailer.send("s", "t", transport=lambda m: None)


def test_mailer_only_ever_sends_to_report_to_and_marks_halt():
    sent = []
    mailer.send("hello", "body", transport=sent.append)
    assert sent[0]["To"] == "desk@corp.test"
    (logs.data_dir()).mkdir(parents=True, exist_ok=True)
    (logs.data_dir() / "HALT").write_text("")
    mailer.send("hello", "body", transport=sent.append)
    assert sent[1]["Subject"].startswith("[HALTED] ")


def test_run_inbox_counts_and_skips_without_allowed_sender(monkeypatch):
    monkeypatch.delenv("ALLOWED_SENDER", raising=False)
    assert inbox.run_inbox(CFG, LIM, "k")["status"] == "skipped"
    monkeypatch.setenv("ALLOWED_SENDER", ALLOWED)
    out = inbox.run_inbox(CFG, LIM, "k", gen_for(CHANGE), source=lambda a: iter([("m1", mail()), ("m2", mail(ar=None))]))
    assert out["applied"] == 1 and out["ignored"] == 1


def test_runner_uses_emailed_conditions(monkeypatch):
    from autopilot import runner
    run(mail(), {**CHANGE, "changes": [{"field": "max_hold_days", "value": 1}, {"field": "paused", "value": True},
                                       {"field": "symbol_blocklist", "value": ["XYZ"]}]})
    assert runner.effective_pilot(config.load_pilot(ROOT / "config/pilot.yaml")).exits.max_hold_days == 1
    c = runner.conditions()
    assert c.paused and "XYZ" in c.symbol_blocklist


def test_list_value_as_json_string_or_csv():
    for v in ('["tsla", "NVDA"]', "tsla, NVDA", ["tsla", "NVDA"]):
        p = inbox.Parsed(is_change=True, changes=[inbox.Change(field="symbol_blocklist", value=v)])
        row, _ = inbox.apply(p, {}, config.load_limits())
        assert row["symbol_blocklist"] == ["NVDA", "TSLA"]
