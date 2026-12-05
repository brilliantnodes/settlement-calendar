from .common import *  # noqa: F401,F403


def test_read_records_typhoon(env):
    r = read(env)
    assert r["decision"] == "RECORD", r
    assert r["events"][0]["date"] == "2026-12-04"
    assert env.c.is_business_day("PMX", "2026-12-04", "TRADING", 0) is False
    assert env.c.is_business_day("PMX", "2026-12-04", "SETTLEMENT", 0) is True
    assert env.c.classify("PMX", "2026-12-04", "TRADING", 0) == "UNSCHEDULED_HOLIDAY"


def test_render_mode_source(direct_vm, direct_deploy):
    e = make_env(direct_vm, direct_deploy)
    e.c.create_calendar("PMXR", cj(sources=[{"prefix": SITE, "fetch": "render"}]))
    serve(e)
    r = e.c.read_notice("PMXR", URL)
    assert r["code"] in ("OK", "F_FETCH", "F_EMPTY"), r
    print("render-mode result:", r["code"])
