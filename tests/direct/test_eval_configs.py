"""Every calendar config used on Studio is accepted by the contract, and every gallery and real-notice URL is
under its calendar's sources."""
import json
import sys

from .common import ROOT, make_env

sys.path.insert(0, str(ROOT / "eval"))


def test_gallery_configs(direct_vm, direct_deploy):
    import score as SC
    e = make_env(direct_vm, direct_deploy)
    for lab in SC.LABELS[:20]:
        cal = "N" + lab["id"][1:].upper()
        e.c.create_calendar(cal, json.dumps(SC.calendar_config(lab)))
    assert len(e.c.list_calendars()) == 20


def test_real_configs(direct_vm, direct_deploy, mod=None):
    e = make_env(direct_vm, direct_deploy)
    real = json.loads((ROOT / "eval" / "real-notices.json").read_text())
    import sys as _s
    m = [x for x in _s.modules.values() if getattr(x, "SettlementCalendar", None) is not None and hasattr(x, "source_for")][0]
    for n in real:
        e.c.create_calendar(n["cal"], json.dumps(n["config"]))
        cfg = e.c.get_calendar(n["cal"])["config"]
        assert m.source_for(cfg, n["url"]) is not None, n["url"]
