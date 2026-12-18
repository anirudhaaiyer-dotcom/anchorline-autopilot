import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from test_e2e import NOW, go, world  # noqa: F401

from autopilot import cli, config, linkcheck, logs, report, scan, trigger

ROOT = Path(__file__).resolve().parent.parent
WF = yaml.safe_load((ROOT / ".github/workflows/autopilot.yml").read_text())
WF_TEXT = (ROOT / ".github/workflows/autopilot.yml").read_text()


@pytest.fixture(autouse=True)
def cwd(monkeypatch):
    monkeypatch.chdir(ROOT)


# --- single schedule list, no drift ---
def test_workflow_crons_match_trigger_py():
    on = WF.get("on") or WF.get(True)
    assert sorted(c["cron"] for c in on["schedule"]) == sorted(set(trigger.github_crons()))


def test_every_github_cron_maps_to_a_job_and_backup_is_10_min_later():
    for name, (m, h) in trigger.SCHEDULE.items():
        job = trigger.job_for_cron(trigger.cron(m + 10, h))
        assert job == ("inbox" if name.startswith("inbox") else name)
    assert trigger.job_for_cron(trigger.INBOX_HOURLY) == "inbox" and trigger.job_for_cron("1 2 3 4 5") is None


def test_worker_files_are_generated_from_trigger_py():
    for path, text in trigger.worker_files().items():
        assert (ROOT / path).read_text() == text


def test_inbox_is_polled_every_15_minutes_and_the_worker_reads_the_same_minutes():
    assert trigger.INBOX_FAST == f"{','.join(map(str, trigger.INBOX_MINUTES))} * * * *"
    assert all(b - a == 15 for a, b in zip(trigger.INBOX_MINUTES, trigger.INBOX_MINUTES[1:]))
    assert "schedule.inbox_minutes.includes(d.getUTCMinutes())" in (ROOT / "worker/index.js").read_text()


def test_cloudflare_free_plan_and_weekday_names():
    crons = trigger.cloudflare_crons()
    assert len(crons) <= 5
    assert all(c.endswith("MON-FRI") or c == trigger.INBOX_FAST for c in crons)
    assert not any(re.search(r"\* \* [0-7](-[0-7])?$", c) for c in crons)      # numeric day-of-week is off by one on Cloudflare


def test_worker_has_no_secret_and_no_public_surface():
    js = (ROOT / "worker/index.js").read_text()
    assert "env.GH_TOKEN" in js and not re.search(r"ghp_|github_pat_", js)
    assert 'new Response("not found", { status: 404 })' in js        # fetch handler exposes nothing


def test_workflow_options_match_cli_jobs_and_use_only_secrets_context():
    opts = (WF.get("on") or WF.get(True))["workflow_dispatch"]["inputs"]["job"]["options"]
    assert set(opts) == set(cli.JOBS)
    assert not re.search(r"(?i)(api_key|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9]{12,}", WF_TEXT)
    assert "scan data site" in WF_TEXT and WF_TEXT.index("scan data site") < WF_TEXT.index("git push")
    assert WF["permissions"] == {"contents": "write"}


def test_inputs_never_interpolated_into_shell():
    for step in WF["jobs"]["run"]["steps"]:
        assert "${{ inputs" not in step.get("run", "") and "${{ github.event" not in step.get("run", "")


# --- scan ---
def test_scan_flags_secret_email_and_key_shapes(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOWED_SENDER", "boss@corp.test")
    d = tmp_path / "pub"
    d.mkdir()
    (d / "ok.jsonl").write_text('{"sender": "e***@evil.test"}\n')
    assert scan.scan([str(d)], tracked=False) == []
    (d / "a.jsonl").write_text('{"x": "boss@corp.test"}')
    (d / "b.html").write_text("contact someone@corp.test")
    (d / "c.json").write_text('{"k": "' + "AIza" + "x" * 35 + '"}')
    hits = "\n".join(scan.scan([str(d)], tracked=False))
    assert "a.jsonl: secret value" in hits and "b.html: email address" in hits and "c.json: key-shaped" in hits


def test_scan_ignores_emails_in_unpublished_news_cache(tmp_path):
    # 16 Dec 17:03 UTC: an article quoting an address in data/items.jsonl blocked the data commit and lost a BAC order's records
    d = tmp_path / "pub"
    d.mkdir()
    (d / "items.jsonl").write_text('{"text": "write to investors@bigbank.test"}')
    assert scan.scan([str(d)], tracked=False) == []
    (d / "judged.jsonl").write_text('{"text": "write to investors@bigbank.test"}')
    assert "judged.jsonl: email address" in "\n".join(scan.scan([str(d)], tracked=False))


def test_repo_itself_scans_clean():
    assert scan.scan([], tracked=True) == []


# --- linkcheck ---
class Http:
    def __init__(self, codes):
        self.codes = codes

    def get(self, url):
        return SimpleNamespace(status_code=self.codes.get(url, 200), text="")


def test_linkcheck_reports_dead_news_dashboard_and_private_repo(world, monkeypatch):
    env, b = world
    go(env, "open")
    monkeypatch.setenv("DASHBOARD_URL", "https://dash.test/")
    monkeypatch.setenv("GITHUB_REPO", "acme/pilot")
    http = Http({"http://example.test/xyz": 404, "https://dash.test/": 500, "https://api.github.com/repos/acme/pilot": 404})
    bad = linkcheck.run(http)
    assert len(bad) == 3 and any("repo not publicly readable" in x for x in bad)
    assert linkcheck.run(Http({})) == []


def test_linkcheck_failures_land_at_top_of_report(world):
    env, b = world
    go(env, "open")
    env.http = Http({"http://example.test/xyz": 404})
    s = go(env, "linkcheck")
    assert s["status"] == "degraded" and "news link not 200" in s["errors"][0]
    out = report.run_report(env.pilot, env.pilot.llm, "", now=NOW[0])
    assert out["text"].startswith("ATTENTION:") and "degraded" in out["subject"]


# --- new jobs through the runner ---
def test_report_job_sends_once_per_day(world):
    env, b = world
    sent = []
    env.mail_send = lambda s, t, h=None: sent.append(s)
    assert go(env, "report")["note"] == "sent" and len(sent) == 1
    assert go(env, "report")["status"] == "already_ran" and len(sent) == 1


def test_inbox_job_runs_every_hour_and_dedupes_by_message(world, monkeypatch):
    from test_inbox import CHANGE, ALLOWED, gen_for, mail
    env, b = world
    monkeypatch.setenv("ALLOWED_SENDER", ALLOWED)
    env.limits = config.load_limits(ROOT / "config/limits.yaml")
    env.generate = gen_for(CHANGE)
    env.mail_source = lambda allowed: iter([("m1", mail())])
    assert "applied" in go(env, "inbox")["note"]
    assert go(env, "inbox")["status"] in ("ok", "degraded") and len(logs.read("conditions")) == 1   # second hour: no re-apply
