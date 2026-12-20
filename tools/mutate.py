#!/usr/bin/env python3
"""Mutation check (adapted from Brilliant Nodes' FigureLock and MAC Desk tools/mutate.py): break
contracts/settlement_calendar.py (and contracts/examples/settlement_deadline.py) on purpose, one change at a
time, and confirm the direct tests catch every break.

    .venv/bin/python tools/mutate.py [numbers ...] [--jobs 6] [--out examples/mutation-result-20dec.txt]

Each mutant is written to a temporary file and the tests are pointed at it with SC_CONTRACT / SC_CONSUMER
(the engine tests execute the mutant's own engine block); the contract itself is never modified. The result
is written to examples/mutation-result.txt with the SHA-256 of the contract it was run on.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = "contracts/settlement_calendar.py"
CONSUMER = "contracts/examples/settlement_deadline.py"
TESTS = ["tests/direct/test_engine.py", "tests/direct/test_mentions.py", "tests/direct/test_check.py", "tests/direct/test_consensus.py",
         "tests/direct/test_contract.py", "tests/direct/test_consumer.py", "tests/direct/test_smoke.py",
         "tests/direct/test_audit_regressions.py", "tests/direct/test_steward_18dec.py",
         "tests/direct/test_attack_20dec.py"]

MUTANTS = [
    # civil dates
    ("leap rule drops the 400-year exception", 'return 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28', 'return 29 if (y % 4 == 0 and y % 100 != 0) else 28'),
    ("30-day months wrong", 'return 30 if m in (4, 6, 9, 11) else 31', 'return 30 if m in (4, 6, 11) else 31'),
    ("weekday off by one", '    return (day + 3) % 7', '    return (day + 4) % 7'),
    ("years outside 2000-2100 accepted", '    return 2000 <= y <= 2100 and 1 <= m <= 12', '    return 1900 <= y <= 2200 and 1 <= m <= 12'),
    ("civil: century rule dropped", '    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy', '    doe = yoe * 365 + yoe // 4 + doy'),
    ("HH:MM accepts 24:00", '    return h * 60 + mi if h <= 23 and mi <= 59 else -1', '    return h * 60 + mi if h <= 24 and mi <= 59 else -1'),
    ("tx minute drops the hour", '    return days_from_civil(y, mo, d) * DAY_MIN + int(parts[0]) * 60 + int(parts[1])', '    return days_from_civil(y, mo, d) * DAY_MIN + int(parts[1])'),
    # scopes
    ("unknown scope word accepted", '        if not isinstance(w, str) or w.strip().upper() not in SCOPES:\n            return -1\n        m |= SCOPES', '        if not isinstance(w, str):\n            return -1\n        m |= SCOPES.get(w.strip().upper(), 0) | SCOPES'),
    ("empty scope list accepted", '    if not isinstance(words, list) or not words or len(words) > 3:', '    if not isinstance(words, list) or len(words) > 3:'),
    # fold
    ("weekends not closed", '    if weekday(day) in cfg["weekend"]:\n        return ("CLOSED", -1)', '    if False:\n        return ("CLOSED", -1)'),
    ("base holidays ignored", '    state, close = ("CLOSED", -1) if src.base(cal, day) & bit else ("OPEN", -1)', '    state, close = ("OPEN", -1)'),
    ("as_of ignored", '    evs = [e for e in src.events(cal, day) if not as_of or e["recorded_at"] <= as_of]', '    evs = [e for e in src.events(cal, day)]'),
    ("as_of strict instead of inclusive", '    evs = [e for e in src.events(cal, day) if not as_of or e["recorded_at"] <= as_of]', '    evs = [e for e in src.events(cal, day) if not as_of or e["recorded_at"] < as_of]'),
    ("fold in recording order (review C1)", '    return sorted(evs, key=lambda e: (statement_key(e), e["seq"]))', '    return sorted(evs, key=lambda e: e["seq"])'),
    ("fold ignores the scope bit", '        if not e["mask"] & bit:\n            continue\n        if e["kind"] == "CLOSED":', '        if False:\n            continue\n        if e["kind"] == "CLOSED":'),
    ("early close cannot replace a closure (review C3)", '        elif e["kind"] == "EARLY_CLOSE":\n            state, close = "EARLY", e["close"]', '        elif e["kind"] == "EARLY_CLOSE":\n            if state != "CLOSED":\n                state, close = "EARLY", e["close"]'),
    ("cancellation ignored", '        else:\n            state, close = "OPEN", -1\n    return (state, close)', '        else:\n            pass\n    return (state, close)'),
    ("an early close is not a business day", '        if status(src, c, day, bit, as_of)[0] == "CLOSED":', '        if status(src, c, day, bit, as_of)[0] != "OPEN":'),
    ("joint calendar: only the first member", '    for c in cals:\n        if status(src, c, day, bit, as_of)[0] == "CLOSED":', '    for c in cals[:1]:\n        if status(src, c, day, bit, as_of)[0] == "CLOSED":'),
    # conventions
    ("modified following does not roll back", '        if convention == "MODIFIED_FOLLOWING" and civil_from_days(d)[1] != civil_from_days(day)[1]:', '        if False:'),
    ("modified preceding does not roll forward", '        if convention == "MODIFIED_PRECEDING" and civil_from_days(d)[1] != civil_from_days(day)[1]:', '        if False:'),
    ("preceding walks forward", '        d = _walk(src, cals, day, bit, as_of, -1)\n        if convention == "MODIFIED_PRECEDING"', '        d = _walk(src, cals, day, bit, as_of, 1)\n        if convention == "MODIFIED_PRECEDING"'),
    ("unadjusted adjusts", '    if convention == "UNADJUSTED":\n        return day', '    if convention == "UNADJUSTED":\n        return _walk(src, cals, day, bit, as_of, 1)'),
    ("add 0 returns the day itself", '    if n == 0:\n        return adjust(src, cals, day, "FOLLOWING", bit, as_of)', '    if n == 0:\n        return day'),
    ("add counts the start day", '        d = _walk(src, cals, d + step, bit, as_of, step)', '        d = _walk(src, cals, d, bit, as_of, step) + step'),
    ("between includes the end", '    lo, hi, sign = (start, end, 1) if end >= start else (end + 1, start + 1, -1)', '    lo, hi, sign = (start, end + 1, 1) if end >= start else (end + 1, start + 1, -1)'),
    ("reversed span counts [end, start)", '    lo, hi, sign = (start, end, 1) if end >= start else (end + 1, start + 1, -1)', '    lo, hi, sign = (start, end, 1) if end >= start else (end, start, -1)'),
    ("walk never gives up", '    for _ in range(MAX_STEPS):', '    for _ in range(10**9):'),
    # cutoff and classify
    ("cutoff ignores the time zone", '    return prior * DAY_MIN + cfg["cutoff_minute_local"] - cfg["utc_offset_min"]', '    return prior * DAY_MIN + cfg["cutoff_minute_local"]'),
    ("cutoff one business day too close", '    prior = previous_business_days(src, cal, day, cfg["cutoff_bd"], bit, as_of)', '    prior = previous_business_days(src, cal, day, cfg["cutoff_bd"] - 1, bit, as_of)'),
    ("announced at the cutoff counts as unscheduled", '    return announced_at > cutoff_minute(src, cal, day, bit, 0)', '    return announced_at >= cutoff_minute(src, cal, day, bit, 0)'),
    ("classify ignores the unscheduled flag", '        return "UNSCHEDULED_HOLIDAY" if last.get("unscheduled", 0) & bit else "SCHEDULED_HOLIDAY"', '        return "SCHEDULED_HOLIDAY"'),
    ("classify: early close reported as business day", '    if state == "EARLY":\n        return "EARLY_CLOSE"', '    if state == "EARLY":\n        return "BUSINESS_DAY"'),
    # snapshot
    ("snapshot ignores weekends", '        if weekday(day) in self.pre["weekend"]:\n            return "C"', '        if False:\n            return "C"'),
    ("snapshot reads the wrong service column", '        return row[(1, 2, 4).index(bit)][0] if row else "O"', '        return row[0][0] if row else "O"'),
    ("target of an early close loses its time", '    return "C" if kind == "CLOSED" else ("E" + str(close) if kind == "EARLY_CLOSE" else "O")', '    return "C" if kind == "CLOSED" else ("E" if kind == "EARLY_CLOSE" else "O")'),
    # page text
    ("scripts kept", '    SKIP = ("script", "style", "noscript", "template", "svg", "head", "del", "s", "strike", "iframe", "object")', '    SKIP = ("style", "noscript", "template", "svg", "head", "del", "s", "strike", "iframe", "object")'),
    ("struck-through text kept", '    SKIP = ("script", "style", "noscript", "template", "svg", "head", "del", "s", "strike", "iframe", "object")', '    SKIP = ("script", "style", "noscript", "template", "svg", "head", "iframe", "object")'),
    ("hidden elements kept", '        if tag not in self.VOID and (tag in self.SKIP or self._hidden(attrs)):', '        if tag not in self.VOID and tag in self.SKIP:'),
    ("display:none kept", '    HIDING = ("display:none", "visibility:hidden",', '    HIDING = ("visibility:hidden",'),
    ("nested skipped tags end early", '            if tag == self.skip_tag:\n                self.depth += 1', '            if False:\n                self.depth += 1'),
    ("zero-width characters kept", '    for c in ZERO_WIDTH + BIDI:\n        s = s.replace(c, "")', '    for c in BIDI:\n        s = s.replace(c, "")'),
    ("no NFKC in clean_text", '    t = strip_controls(unicodedata.normalize("NFKC", str(text)))\n    lines = []', '    t = strip_controls(str(text))\n    lines = []'),
    ("long pages not refused", '    return (out, len(out) > PAGE_CHARS)', '    return (out, False)'),
    ("quotes matched case-sensitively", '    t = "".join(QUOTE_FOLD.get(c, c) for c in t).casefold().replace("|", " ")', '    t = "".join(QUOTE_FOLD.get(c, c) for c in t).replace("|", " ")'),
    ("typographic quotes not folded", '    t = "".join(QUOTE_FOLD.get(c, c) for c in t).casefold().replace("|", " ")', '    t = t.casefold().replace("|", " ")'),
    ("tiny quotes accepted", '    return 8 <= len(q) <= MAX_QUOTE and q in page_folded', '    return 1 <= len(q) <= MAX_QUOTE and q in page_folded'),
    ("quotes need not be on the page", '    return 8 <= len(q) <= MAX_QUOTE and q in page_folded', '    return 8 <= len(q) <= MAX_QUOTE'),
    # date mentions
    ("ISO dates not read", '        if chunk[:4].isdigit() and chunk[4] in "-/." and chunk[7] == chunk[4]', '        if False and chunk[:4].isdigit() and chunk[4] in "-/." and chunk[7] == chunk[4]'),
    ("ISO dates inside longer numbers", '            if (i == 0 or not low[i - 1].isdigit()) and (i + 10 == n or not low[i + 10].isdigit()):', '            if True:'),
    ("ROC years not converted", '                    y = yv if yv >= 1000 else (yv + 1911 if 80 <= yv <= 189 else -1)', '                    y = yv if yv >= 1000 else -1'),
    ("an invalid written year falls back to year-less (review C4)", '            if wrote_year:\n                if valid_ymd(y, m, d):', '            if y > 0:\n                if valid_ymd(y, m, d):'),
    ("year-less dates without a notice day (review C4)", '    anchor = notice_day if (notice_day >= 0 and not need_year) else -1', '    anchor = notice_day if notice_day >= 0 else 20790'),
    ("need_year ignored", '    anchor = notice_day if (notice_day >= 0 and not need_year) else -1', '    anchor = notice_day if notice_day >= 0 else -1'),
    ("ranges not expanded", '            if len(nums) == 2 and (is_range or _dash_between(low, nums)) and 0 < max(nums) - min(nums) <= 13:', '            if False:'),
    ("ranges of any length expanded", '            if len(nums) == 2 and (is_range or _dash_between(low, nums)) and 0 < max(nums) - min(nums) <= 13:', '            if len(nums) == 2 and (is_range or _dash_between(low, nums)) and 0 < max(nums) - min(nums):'),
    ("day-before-month form not read", '        if back >= 0 and toks[back] == "of":\n            back -= 1\n        nums, is_range = [], False', '        back = -1\n        nums, is_range = [], False'),
    ("tomorrow means today", 'RELATIVE = {"today": 0, "tomorrow": 1,', 'RELATIVE = {"today": 0, "tomorrow": 0,'),
    ("next weekday never skips a week", '                if toks[k - 1] == "next" and ahead == 0:\n                    ahead = 7', '                if False:\n                    ahead = 7'),
    ("year-less date: looks back a year (audit L1)", '            if day >= ref - 60:', '            if day >= ref - 400:'),
    ("time check: am/pm ignored", '    suffix = ("am", "a.m.", "a. m.") if h < 12 else ("pm", "p.m.", "p. m.")', '    suffix = ("am", "a.m.", "a. m.", "pm", "p.m.", "p. m.")'),
    ("time check: digits glued on", '            if not before.isdigit() and not (f[-1].isdigit() and after.isdigit()):\n                return True', '            if True:\n                return True'),
    # steward-standard review, 18 Dec (REVIEWS.md section 7): a 12-hour clock confirms only its own half of the day
    ("12-hour quote: bare 1-12 o'clock still counts", '    if h == 0 or h > 12 or not _writes_half_day(low):', '    if True:'),
    ("12-hour quote: hours above 12 also blocked", '    if h == 0 or h > 12 or not _writes_half_day(low):', '    if h == 0 or not _writes_half_day(low):'),
    ("12-hour quote: midnight 00:xx also blocked", '    if h == 0 or h > 12 or not _writes_half_day(low):', '    if h > 12 or not _writes_half_day(low):'),
    ("a.m./p.m. never detected", '            if (before.isdigit() or before == " ") and not after.isalpha():\n                return True', '            if False:\n                return True'),
    ("'am' inside a word read as a.m.", '            if (before.isdigit() or before == " ") and not after.isalpha():\n                return True', '            if before.isdigit() or before == " ":\n                return True'),
    ("'am' after any letter read as a.m.", '            if (before.isdigit() or before == " ") and not after.isalpha():\n                return True', '            if not after.isalpha():\n                return True'),
    ("CJK half-day words never detected", '    return any(w in low for w in HALF_DAY_CJK)', '    return False'),
    ("CJK 12-hour forms ignore the half of the day", '        for w in (HALF_DAY_CJK_AM if h < 12 else HALF_DAY_CJK_PM):', '        for w in HALF_DAY_CJK_AM + HALF_DAY_CJK_PM:'),
    ("CJK 12-hour forms not read", '            forms += [f"{w}{h12}時", f"{w}{h12}点", f"{w}{h12}點"]', '            pass'),
    ("CJK 12-hour forms read for noon", '    if m == 0 and h not in (0, 12):', '    if m == 0 and h > 0:'),
    # live attack, 20 Dec (REVIEWS.md section 8): a bare one-digit hour with no a.m./p.m. confirms neither half
    ("bare one-digit hour counts again", '        if not 1 <= h <= 9:', '        if True:'),
    ("bare 0:xx no longer counts", '        if not 1 <= h <= 9:', '        if h >= 10:'),
    ("zero-padded 24-hour forms dropped", '        forms += [f"{h:02d}:{m:02d}", f"{h:02d}.{m:02d}", f"{h:02d}h{m:02d}"]', '        forms += [f"{h:02d}h{m:02d}"]'),
    ("bare one-digit CJK hour counts again", '            if m == 0:\n                forms += [f"{h}時", f"{h}点", f"{h}點"]', '        if m == 0:\n            forms += [f"{h}時", f"{h}点", f"{h}點"]'),
    # check_reading
    ("model refusal recorded", '    if verdict != "RECORD":\n        return refusal("M_" + verdict, verdict)', '    if verdict not in ("RECORD", "CONDITIONAL"):\n        return refusal("M_" + verdict, verdict)'),
    ("injection tripwire off (review H7)", '    if addresses_a_model(page_text):\n        return refusal("I_INJECTION", verdict)', '    if False:\n        return refusal("I_INJECTION", verdict)'),
    ("tripwire: phrases never match", '        if (" " in w or "." in w or ":" in w):\n            if w in f:\n                return True', '        if (" " in w or "." in w or ":" in w):\n            pass'),
    ("market quote not checked on page", '    if not page.has(mq):\n        return refusal("Q_NOT_ON_PAGE", verdict, "market quote")', '    if False:\n        return refusal("Q_NOT_ON_PAGE", verdict, "market quote")'),
    ("market name not required", '    if not _names_in(fold(mq), names):\n        return refusal("Q_MARKET", verdict)', '    if False:\n        return refusal("Q_MARKET", verdict)'),
    ("market names by substring (review H3)", '            if not (before.isalnum() and before.isascii()) and not (after.isalnum() and after.isascii()):\n                return True\n            i = text_folded.find(nf, i + 1)', '            if True:\n                return True\n            i = text_folded.find(nf, i + 1)'),
    ("notice date not required (review C1)", '    if notice_day < 0 or not isinstance(ndq, str) or not page.has(ndq) or notice_day not in mentioned_days(ndq, -1, True):\n        return refusal("Q_NOTICE_DATE", verdict)', '    if notice_day < 0:\n        return refusal("Q_NOTICE_DATE", verdict)'),
    ("notice dated after the transaction accepted", '    if notice_day > tx_day:\n        return refusal("Q_NOTICE_DATE", verdict, "dated after the transaction")', '    if False:\n        return refusal("Q_NOTICE_DATE", verdict, "dated after the transaction")'),
    ("issue time taken without its quote", '        if isinstance(aq, str) and page.has(aq) and _time_in(aq, t) and notice_day in mentioned_days(aq, -1, True):', '        if True:'),
    ("issue time quote need not carry the notice date", '        if isinstance(aq, str) and page.has(aq) and _time_in(aq, t) and notice_day in mentioned_days(aq, -1, True):', '        if isinstance(aq, str) and page.has(aq) and _time_in(aq, t):'),
    ("announced time ignores the time zone", '    announced = min(key - cfg["utc_offset_min"], now_minute)', '    announced = min(key, now_minute)'),
    ("more than four events accepted", '    if len(evs) > MAX_EVENTS:\n        return refusal("S_TOO_MANY", verdict)', '    if False:\n        return refusal("S_TOO_MANY", verdict)'),
    ("unknown kind accepted", '        if not isinstance(kind, str) or kind.strip().upper() not in KINDS:\n            return refusal("S_KIND", verdict)\n        kind = kind.strip().upper()\n        mask', '        if not isinstance(kind, str):\n            return refusal("S_KIND", verdict)\n        kind = kind.strip().upper()\n        mask'),
    ("early close without a time", '            close = parse_hhmm(e.get("close_time"))\n            if close < 0:\n                return refusal("S_TIME", verdict, "close_time")', '            close = parse_hhmm(e.get("close_time"))\n            if False:\n                return refusal("S_TIME", verdict, "close_time")'),
    ("event quote not checked on page", '        if not page.has(q):\n            return refusal("Q_NOT_ON_PAGE", verdict, "event quote")', '        if False:\n            return refusal("Q_NOT_ON_PAGE", verdict, "event quote")'),
    ("event date need not be in its quote", '        if day not in mentioned:\n            return refusal("Q_DATE", verdict, iso(day))', '        if False:\n            return refusal("Q_DATE", verdict, iso(day))'),
    ("weekday not checked", '        if len(wds) == 1 and len(mentioned) == 1 and weekday(day) not in wds:', '        if False:'),
    ("event paragraph need not name the market (review H3)", '            if not _names_in(page.head, names) or names_other_institution(page.raw_paragraph_of(q), names):', '            if False:'),
    ("early-close time need not be in its quote", '        if kind == "EARLY_CLOSE" and not _time_in(q, close):', '        if False:'),
    ("window not enforced", '        if day < tx_day - cfg["window_past_days"] or day > tx_day + cfg["window_future_days"]:', '        if False:'),
    ("window: past bound ignored", '        if day < tx_day - cfg["window_past_days"] or day > tx_day + cfg["window_future_days"]:', '        if day > tx_day + cfg["window_future_days"]:'),
    ("two events for one day and service accepted (review C3)", '                if (day, bit) in seen:\n                    return refusal("S_CONFLICT", verdict, iso(day))', '                if False:\n                    return refusal("S_CONFLICT", verdict, iso(day))'),
    ("superseded statements kept (audit C1)", '            if key <= snap.key(day, bit):', '            if key < snap.key(day, bit):'),
    ("unscheduled flag never set", '                    if live & bit and is_unscheduled(snap, "", day, bit, announced):', '                    if False:'),
    ("confirming statements counted as live (audit C2)", '            elif snap.state(day, bit) == target_state(kind, close):', '            elif False:'),
    ("canonical ignores the issue minute (audit C1)", '    return ("RECORD", tuple(tuple(e) for e in r["events"]), r["notice_day"], r["issue_minute"])', '    return ("RECORD", tuple(tuple(e) for e in r["events"]), r["notice_day"])'),
    ("canonical ignores the services", '    return ("RECORD", tuple(tuple(e) for e in r["events"]), r["notice_day"], r["issue_minute"])', '    return ("RECORD", tuple((e[0], e[1]) for e in r["events"]), r["notice_day"], r["issue_minute"])'),
    # contract: config, URLs, fetch, consensus, storage
    ("generic market names accepted", '        if fold(n) in GENERIC_NAMES:', '        if False:'),
    ("weekend of six days accepted", '    if not isinstance(wk, list) or len(wk) > MAX_WEEKEND', '    if not isinstance(wk, list) or len(wk) > 7'),
    ("source prefix need not end with /", '    if not path.endswith("/"):\n        return None, "a source prefix must end with /"', '    if False:\n        return None, "a source prefix must end with /"'),
    ("source host matched by suffix (review H2)", '        if host == s_["host"] and path.startswith(s_["path"]):', '        if host.endswith(s_["host"]) and path.startswith(s_["path"]):'),
    ("source path not checked", '        if host == s_["host"] and path.startswith(s_["path"]):', '        if host == s_["host"]:'),
    ("dot segments allowed", '    if any(seg in (".", "..") for seg in segs):', '    if False:'),
    ("parameter segments allowed (audit L2)", 'or "//" in path or ";" in path or any(x in low for x in ("%2e", "%2f", "%5c", "%00", "%25", "%3b")):', 'or "//" in path or any(x in low for x in ("%2e", "%2f", "%5c", "%00")):'),
    ("queries allowed", '    if "?" in url or "#" in url:', '    if "#" in url:'),
    ("user info allowed", '    if "@" in host or ":" in host:', '    if ":" in host:'),
    ("private hosts allowed", '    if _is_private_host(host):\n        return "", "", "the url must be on a public host name"', '    if False:\n        return "", "", "the url must be on a public host name"'),
    ("get mode ignores the status", '            if int(resp.status) != 200:\n                return "", "F_FETCH"', '            if False:\n                return "", "F_FETCH"'),
    ("too-long page truncated instead of refused (review H4)", '    if too_long:\n        return "", "F_TOO_LONG"', '    if False:\n        return "", "F_TOO_LONG"'),
    ("validator trusts the leader's shape", '        try:\n            leader = well_formed(leader_result.calldata)\n        except Exception:\n            return False', '        leader = leader_result.calldata'),
    ("validator skips the quote check", '        if not leader_holds(text, why, cfg, now, pre, leader):\n            return False', '        if False:\n            return False'),
    ("validator accepts on any RECORD", '    return canonical(mine) == canonical(leader)', '    return mine["decision"] == leader["decision"]'),
    ("leader check passes when the validator cannot fetch", '    if why:\n        return False\n    return canonical(check_reading(text, leader["answer"]', '    if why:\n        return True\n    return canonical(check_reading(text, leader["answer"]'),
    ("well_formed accepts out-of-range masks", '        if not _int_in(e[2], 0, ALL_SCOPES) or not _int_in(e[3], 0, ALL_SCOPES) or not (e[2] | e[3]) or e[2] & e[3]:', '        if False:'),
    ("snapshot misses event days", '        days |= set(int(x) for x in ed.split(",") if x and lo <= int(x) <= hi)', '        days |= set()'),
    ("confirming notices count toward the cap (audit C2)", '            if changed:\n                self.accepted[cal_id] = u32(self._count(self.accepted, cal_id) + 1)', '            if True:\n                self.accepted[cal_id] = u32(self._count(self.accepted, cal_id) + 1)'),
    ("events stored without the issue key", '"close": close, "nday": r["notice_day"], "key": key,', '"close": close, "nday": r["notice_day"], "key": 0,'),
    ("unscheduled flag not stored", '"recorded_at": now, "notice": nseq, "unscheduled": unsched,', '"recorded_at": now, "notice": nseq, "unscheduled": 0,'),
    ("day index loses earlier events", '                self.day_index[dkey] = (idx + "," if idx else "") + str(seq)', '                self.day_index[dkey] = str(seq)'),
    ("leader quotes stored for refusals", '"leader_quotes": quotes if r["decision"] == "RECORD" else {}', '"leader_quotes": quotes'),
    ("settlement date uses trading", '        return iso(self._engine(add_business_days, _Store(self), cals, d, cycle, SETTLEMENT, t))', '        return iso(self._engine(add_business_days, _Store(self), cals, d, cycle, TRADING, t))'),
    ("joint ids may repeat", '    return out if 1 <= len(out) <= MAX_JOINT and len(set(out)) == len(out) else []', '    return out if 1 <= len(out) <= MAX_JOINT else []'),
    ("clock may go backwards", '        now = max(int(self.clock), tx_minute(gl.message_raw["datetime"]))', '        now = tx_minute(gl.message_raw["datetime"])'),
    ("weekend statements kept (audit C2)", '        if weekday(day) in snap.pre["weekend"]:\n            continue\n        live = confirm = 0', '        live = confirm = 0'),
    ("snapshot keys ignored", '        return row[(1, 2, 4).index(bit)][1] if row else -1', '        return -1'),
    ("latest key ignores the service", '        if e["mask"] & bit:\n            k = max(k, statement_key(e))', '        k = max(k, statement_key(e))'),
    ("no per-URL cooldown", '        if uk in self.url_last and now - int(self.url_last[uk]) < URL_COOLDOWN_MIN:', '        if False:'),
    ("no per-creator cap (audit M2)", '        if self._count(self.creators, me) >= MAX_CALS_PER_CREATOR:', '        if False:'),
    ("refusals always stored (audit M5)", '            if n_hour > MAX_REFUSALS_STORED_PER_HOUR:', '            if False:'),
    ("refusal codes not checked (audit M3)", '        if r["code"] not in CODES or r.get("layer") != LAYER[r["code"][0]]:', '        if False:'),
    ("refusal detail unbounded (audit M3)", '    if not isinstance(r.get("detail", ""), str) or len(r.get("detail", "")) > MAX_DETAIL:', '    if not isinstance(r.get("detail", ""), str):'),
    ("issue minute not checked", '    if not _int_in(r.get("notice_day"), MIN_DAY, MAX_DAY) or not _int_in(r.get("issue_minute"), 0, 1439):', '    if not _int_in(r.get("notice_day"), MIN_DAY, MAX_DAY):'),
    ("hidden classes ignored (audit M4)", '            if k == "class" and any(c in self.hidden_classes for c in v.lower().split()):', '            if False:'),
    ("stylesheet rules ignored (audit M4)", '            if body and self._hides(body):', '            if False:'),
    ("institution check off (audit L3)", '            if not any(o in phrase or phrase in o for o in ours):\n                return True', '            if False:\n                return True'),
    ("calendar notices read the wrong slice", '        return [json.loads(self.notices[int(self.notice_ix[f"{cal_id}|{i}"])]) for i in range(max(0, k - 50), k)]', '        return [json.loads(self.notices[int(self.notice_ix[f"{cal_id}|{i}"])]) for i in range(0, min(k, 1))]'),
]

CONSUMER_MUTANTS = [
    ("booking asks the calendar as of the year 1970", '        d = self._deadline(trade_date, cycle, now)', '        d = self._deadline(trade_date, cycle, 1)'),
    ("recheck asks as of booking", '        d = self._deadline(t["trade_date"], t["cycle"], 0)\n        if d != t["deadline"]:', '        d = self._deadline(t["trade_date"], t["cycle"], t["booked_at"])\n        if d != t["deadline"]:'),
    ("moves not logged", '            t["moves"].append({"from": t["deadline"], "to": d, "at": now})', '            pass'),
    ("on time uses the booking deadline", '        t["on_time"] = settled_on <= t["deadline"]', '        t["on_time"] = settled_on <= t["deadline_at_booking"]'),
    ("cycle 6 accepted", '        if isinstance(cycle, bool) or not isinstance(cycle, int) or not 0 <= cycle <= 5:', '        if isinstance(cycle, bool) or not isinstance(cycle, int) or not 0 <= cycle <= 6:'),
    ("double confirm allowed", '        if t["settled_on"]:\n            raise gl.vm.UserError("already confirmed")', '        if False:\n            raise gl.vm.UserError("already confirmed")'),
    ("anyone may confirm (audit M6)", '    def confirm(self, trade_id: int, settled_on: str) -> dict:\n        self._only_owner()', '    def confirm(self, trade_id: int, settled_on: str) -> dict:\n        pass'),
    ("pins not checked", '        self._check_pins()\n        d = gl.get_contract_at', '        d = gl.get_contract_at'),

]


def run(i, label, src, old, new, tmp, env, var="SC_CONTRACT", tests=None):
    path = tmp / f"mutant_{i:03d}.py"
    path.write_text(src.replace(old, new))
    r = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-m", "pytest", *(tests or TESTS), "-q", "-x", "-p", "no:cacheprovider"],
                       cwd=ROOT, env={**env, var: str(path)}, capture_output=True, text=True)
    return i, label, r.returncode != 0


def main() -> int:
    args = sys.argv[1:]
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else 4
    only = [a for a in args if a.isdigit() and (args.index(a) == 0 or args[args.index(a) - 1] != "--jobs")]
    src = (ROOT / SRC).read_text()
    csrc = (ROOT / CONSUMER).read_text()
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    tmp = Path(tempfile.mkdtemp(prefix="sc-mutants-"))
    todo, ctodo = [], []
    for i, (label, old, new) in enumerate(MUTANTS, 1):
        if only and str(i) not in only:
            continue
        if src.count(old) != 1:
            print(f"SETUP ERROR  {i} {label}: pattern found {src.count(old)} times")
            return 2
        todo.append((i, label, old, new))
    for k, (label, old, new) in enumerate(CONSUMER_MUTANTS, len(MUTANTS) + 1):
        if only and str(k) not in only:
            continue
        if csrc.count(old) != 1:
            print(f"SETUP ERROR  {k} {label}: pattern found {csrc.count(old)} times")
            return 2
        ctodo.append((k, label, old, new))
    lines = []
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = [ex.submit(run, i, label, src, old, new, tmp, env) for i, label, old, new in todo]
        futs += [ex.submit(run, k, "SettlementDeadline: " + label, csrc, o, n, tmp, env, "SC_CONSUMER", ["tests/direct/test_consumer.py"])
                 for k, label, o, n in ctodo]
        for f in futs:
            i, label, ok = f.result()
            line = f"{'caught ' if ok else 'MISSED '} {i:3d} {label}"
            print(line, flush=True)
            lines.append((ok, line))
    caught = sum(1 for ok, _l in lines if ok)
    missed = [l for ok, l in lines if not ok]
    summary = f"{caught} of {len(lines)} mutants caught" + (": missed " + "; ".join(m.split(None, 2)[2] for m in missed) if missed else "")
    print(summary)
    if not only:
        h = hashlib.sha256((ROOT / SRC).read_bytes()).hexdigest()
        hc = hashlib.sha256((ROOT / CONSUMER).read_bytes()).hexdigest()
        out = args[args.index("--out") + 1] if "--out" in args else "examples/mutation-result.txt"
        (ROOT / out).write_text(
            f"Mutation run on {SRC} sha256 {h} and {CONSUMER} sha256 {hc}\n\n" + "\n".join(l for _o, l in lines) + "\n" + summary + "\n")
    return 0 if caught == len(lines) else 1


if __name__ == "__main__":
    sys.exit(main())
