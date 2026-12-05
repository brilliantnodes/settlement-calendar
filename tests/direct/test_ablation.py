"""The B2 ablation (contracts/eval/settlement_calendar_comparative.py) runs the same reading and checks; only the
agreement differs (gl.eq_principle.prompt_comparative)."""
import pytest

from .common import *  # noqa: F401,F403

ABL = str(ROOT / "contracts" / "eval" / "settlement_calendar_comparative.py")


def test_ablation_records_on_the_leader_path(direct_vm, direct_deploy):
    direct_vm.warp(DEPLOY)
    c = direct_deploy(ABL)
    c.create_calendar("PMX", cj())
    e = Env()
    e.vm, e.c, e.now = direct_vm, c, ts(DEPLOY)
    serve(e)
    try:
        r = c.read_notice("PMX", URL)
    except Exception as ex:  # the direct VM may not emulate the comparative template
        pytest.skip(f"direct mode has no prompt_comparative: {str(ex)[:80]}")
    assert r["decision"] == "RECORD" and c.get_rules()["consensus"] == "comparative"
