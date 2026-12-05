from .common import *  # noqa: F401,F403


def test_read_records_typhoon(env):
    r = read(env)
    assert r["decision"] == "RECORD", r
    assert r["events"][0]["date"] == "2026-12-04"
    assert env.c.is_business_day("PMX", "2026-12-04", "TRADING", 0) is False
    assert env.c.is_business_day("PMX", "2026-12-04", "SETTLEMENT", 0) is True
    assert env.c.classify("PMX", "2026-12-04", "TRADING", 0) == "UNSCHEDULED_HOLIDAY"
    assert env.c.settlement_date("PMX", "2026-12-03", 1, 0) == "2026-12-04"
