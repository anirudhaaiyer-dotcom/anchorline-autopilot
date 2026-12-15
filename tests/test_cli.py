from types import SimpleNamespace

from autopilot import cli


def test_bad_args_refused(capsys):
    for argv in (["run"], ["run", "nope"], ["run", "open", "--x"], ["run", "open", "--live", "x"]):
        assert cli.main(argv) == 2


def test_dry_client_never_submits():
    real = SimpleNamespace(get_account=lambda: "acct", submit_order=lambda r: (_ for _ in ()).throw(AssertionError("real order")))
    d = cli.DryClient(real)
    assert d.get_account() == "acct"
    o = d.submit_order("req")
    assert o.id == "dry-1" and d.would_send == ["req"]
    assert d.get_order_by_id(o.id).status.value == "canceled"
    try:
        d.get_order_by_client_id("x")
    except Exception as e:
        assert e.status_code == 404
