# ==== calendar_engine: begin (pure Python, no GenLayer imports; copy freely) ====
# Settlement Calendar's deterministic half: civil dates as integers, the business-day engine with
# scope bits, joint calendars and "as of" folds, the scheduled/unscheduled test, page cleaning and
# the checks applied to a model's reading of a notice. The contract carries a byte-identical copy of
# this block; tests fail if they drift. Every function is pure: same input, same output on every node.
import hashlib
import json
import unicodedata
from html.parser import HTMLParser

TRADING, SETTLEMENT, PAYMENTS = 1, 2, 4
SCOPES = {"TRADING": TRADING, "SETTLEMENT": SETTLEMENT, "PAYMENTS": PAYMENTS}
SCOPE_ORDER = ("TRADING", "SETTLEMENT", "PAYMENTS")
ALL_SCOPES = 7
KINDS = ("CLOSED", "EARLY_CLOSE", "CANCEL_CLOSURE")
CONVENTIONS = ("UNADJUSTED", "FOLLOWING", "MODIFIED_FOLLOWING", "PRECEDING", "MODIFIED_PRECEDING")
VERDICTS = ("RECORD", "NOT_A_CLOSURE", "WRONG_MARKET", "CONDITIONAL", "UNCLEAR")
MIN_DAY = 10957   # 2000-01-01
MAX_DAY = 47846   # 2100-12-31
MAX_EVENTS = 4
MAX_ADD = 260
MAX_SPAN = 1830
MAX_STEPS = 400   # longest run of closed days the engine will walk past
PAGE_CHARS = 14000
MAX_QUOTE = 600
DAY_MIN = 1440
ZERO_WIDTH = ("​", "‌", "‍", "⁠", "⁡", "⁢", "⁣", "⁤", "﻿", "­", "᠎")
BIDI = ("‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩", "‎", "‏", "؜")
QUOTE_FOLD = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "“": '"', "”": '"',
              "„": '"', "‟": '"', "″": '"', "‐": "-", "‑": "-", "‒": "-", "–": "-",
              "—": "-", "―": "-", "−": "-", " ": " ", "　": " "}
LAYER = {"M": "model", "S": "schema", "Q": "quote", "W": "window", "F": "fetch", "H": "host"}

# ------------------------------------------------------------------ civil dates (Howard Hinnant's algorithms)


def days_from_civil(y: int, m: int, d: int) -> int:
    y2 = y - (1 if m <= 2 else 0)
    era = (y2 if y2 >= 0 else y2 - 399) // 400
    yoe = y2 - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z: int) -> tuple:
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    return (y + (1 if m <= 2 else 0), m, d)


def month_length(y: int, m: int) -> int:
    if m == 2:
        return 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def valid_ymd(y: int, m: int, d: int) -> bool:
    return 2000 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= month_length(y, m)


def parse_iso(s) -> int:
    """'YYYY-MM-DD' -> day number; -1 if malformed or outside 2000-2100."""
    if not isinstance(s, str) or len(s) != 10 or s[4] != "-" or s[7] != "-":
        return -1
    a, b, c = s[0:4], s[5:7], s[8:10]
    if not (a.isdigit() and b.isdigit() and c.isdigit()) or not (a.isascii() and b.isascii() and c.isascii()):
        return -1
    y, m, d = int(a), int(b), int(c)
    return days_from_civil(y, m, d) if valid_ymd(y, m, d) else -1


def iso(day: int) -> str:
    y, m, d = civil_from_days(day)
    return f"{y:04d}-{m:02d}-{d:02d}"


def weekday(day: int) -> int:
    """Monday 0 ... Sunday 6 (1970-01-01 was a Thursday)."""
    return (day + 3) % 7


def parse_hhmm(s) -> int:
    """'HH:MM' (24 h) -> minutes after midnight; -1 if malformed."""
    if not isinstance(s, str) or len(s) != 5 or s[2] != ":" or not (s[:2] + s[3:]).isdigit() or not s.isascii():
        return -1
    h, mi = int(s[:2]), int(s[3:])
    return h * 60 + mi if h <= 23 and mi <= 59 else -1


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def iso_minute(utc_minute: int) -> str:
    d, r = divmod(utc_minute, DAY_MIN)
    return iso(d) + "T" + hhmm(r) + "Z"


def tx_minute(stamp) -> int:
    """A transaction timestamp (ISO 8601, UTC) -> whole minutes since 1970."""
    s = str(stamp).strip().replace("Z", "+00:00")
    head = s.split(".")[0].split("+")[0]
    date, _t, clock = head.partition("T")
    y, mo, d = (int(x) for x in date.split("-"))
    parts = (clock or "00:00:00").split(":")
    return days_from_civil(y, mo, d) * DAY_MIN + int(parts[0]) * 60 + int(parts[1])


# ------------------------------------------------------------------ scopes and conventions


def scope_mask(words) -> int:
    """['TRADING', ...] -> bit mask; -1 if not a non-empty list of known words."""
    if not isinstance(words, list) or not words or len(words) > 3:
        return -1
    m = 0
    for w in words:
        if not isinstance(w, str) or w.strip().upper() not in SCOPES:
            return -1
        m |= SCOPES[w.strip().upper()]
    return m


def scope_words(mask: int) -> list:
    return [w for w in SCOPE_ORDER if mask & SCOPES[w]]


def scope_bit(word) -> int:
    if not isinstance(word, str) or word.strip().upper() not in SCOPES:
        return -1
    return SCOPES[word.strip().upper()]


# ------------------------------------------------------------------ the engine
# A "source" gives the engine its data: config(cal) -> dict with "weekend" (list of weekday numbers),
# base(cal, day) -> scope mask of scheduled holidays, events(cal, day) -> list of event dicts
# {"seq", "kind", "mask", "close", "recorded_at"} in seq order. The contract and the tests each
# supply one. Nothing here reads storage directly.


def status(src, cal: str, day: int, bit: int, as_of: int) -> tuple:
    """(state, close_minute): state in CLOSED, EARLY, OPEN for one scope bit as of a UTC minute (0 = latest)."""
    cfg = src.config(cal)
    if weekday(day) in cfg["weekend"]:
        return ("CLOSED", -1)
    state, close = ("CLOSED", -1) if src.base(cal, day) & bit else ("OPEN", -1)
    for e in src.events(cal, day):
        if as_of and e["recorded_at"] > as_of:
            continue
        if not e["mask"] & bit:
            continue
        if e["kind"] == "CLOSED":
            state, close = "CLOSED", -1
        elif e["kind"] == "EARLY_CLOSE":
            if state != "CLOSED":
                state, close = "EARLY", e["close"]
        elif e["kind"] == "CANCEL_CLOSURE":
            state, close = "OPEN", -1
    return (state, close)


def is_business_day(src, cals: list, day: int, bit: int, as_of: int) -> bool:
    for c in cals:
        if status(src, c, day, bit, as_of)[0] == "CLOSED":
            return False
    return True


def _walk(src, cals, day, bit, as_of, step) -> int:
    d = day
    for _ in range(MAX_STEPS):
        if is_business_day(src, cals, d, bit, as_of):
            return d
        d += step
        if d < MIN_DAY or d > MAX_DAY:
            break
    raise ValueError("no business day within reach")


def adjust(src, cals: list, day: int, convention: str, bit: int, as_of: int) -> int:
    if convention == "UNADJUSTED":
        return day
    if convention in ("FOLLOWING", "MODIFIED_FOLLOWING"):
        d = _walk(src, cals, day, bit, as_of, 1)
        if convention == "MODIFIED_FOLLOWING" and civil_from_days(d)[1] != civil_from_days(day)[1]:
            d = _walk(src, cals, day, bit, as_of, -1)
        return d
    if convention in ("PRECEDING", "MODIFIED_PRECEDING"):
        d = _walk(src, cals, day, bit, as_of, -1)
        if convention == "MODIFIED_PRECEDING" and civil_from_days(d)[1] != civil_from_days(day)[1]:
            d = _walk(src, cals, day, bit, as_of, 1)
        return d
    raise ValueError("unknown convention")


def add_business_days(src, cals: list, day: int, n: int, bit: int, as_of: int) -> int:
    """QuantLib's advance(d, n, Days): n = 0 adjusts FOLLOWING; otherwise step n business days."""
    if n == 0:
        return adjust(src, cals, day, "FOLLOWING", bit, as_of)
    step = 1 if n > 0 else -1
    d, left = day, abs(n)
    while left > 0:
        d = _walk(src, cals, d + step, bit, as_of, step)
        left -= 1
    return d


def business_days_between(src, cals: list, start: int, end: int, bit: int, as_of: int) -> int:
    """Business days in [start, end) (QuantLib's default: first included, last excluded); negative if end < start."""
    if end < start:
        return -business_days_between(src, cals, end, start, bit, as_of)
    n = 0
    for d in range(start, end):
        if is_business_day(src, cals, d, bit, as_of):
            n += 1
    return n


def previous_business_days(src, cal: str, day: int, k: int, bit: int, as_of: int) -> int:
    """The business day k business days before `day` (k >= 1)."""
    return add_business_days(src, [cal], day, -k, bit, as_of)


def cutoff_minute(src, cal: str, day: int, bit: int, as_of: int) -> int:
    """UTC minute of the scheduled/unscheduled cutoff for a closure of `day`: cutoff_minute_local on the
    business day cutoff_bd business days before, on the calendar as it stood at as_of."""
    cfg = src.config(cal)
    prior = previous_business_days(src, cal, day, cfg["cutoff_bd"], bit, as_of)
    return prior * DAY_MIN + cfg["cutoff_minute_local"] - cfg["utc_offset_min"]


def is_unscheduled(src, cal: str, day: int, bit: int, announced_at: int, recorded_at: int) -> bool:
    """True if the closure of `day` for this bit was announced after the cutoff (calendar as of just before it was recorded)."""
    return announced_at > cutoff_minute(src, cal, day, bit, max(1, recorded_at - 1))


def classify(src, cal: str, day: int, bit: int, as_of: int) -> str:
    cfg = src.config(cal)
    if weekday(day) in cfg["weekend"]:
        return "WEEKEND"
    state, _close = status(src, cal, day, bit, as_of)
    if state == "EARLY":
        return "EARLY_CLOSE"
    if state == "OPEN":
        return "BUSINESS_DAY"
    # closed: by an event (the last CLOSED event for this bit that is in force) or by the base calendar
    last = None
    for e in src.events(cal, day):
        if as_of and e["recorded_at"] > as_of:
            continue
        if e["mask"] & bit:
            last = e
    if last is not None and last["kind"] == "CLOSED":
        return "UNSCHEDULED_HOLIDAY" if last.get("unscheduled", 0) & bit else "SCHEDULED_HOLIDAY"
    return "SCHEDULED_HOLIDAY"


class MemorySource:
    """An in-memory source (tests, the results page builder, the QuantLib cross-check)."""

    def __init__(self):
        self.cfgs, self.bases, self.evs = {}, {}, {}

    def add_calendar(self, cal, weekend=(5, 6), base=None, utc_offset_min=0, cutoff_bd=2, cutoff_minute_local=540):
        self.cfgs[cal] = {"weekend": list(weekend), "utc_offset_min": utc_offset_min, "cutoff_bd": cutoff_bd,
                          "cutoff_minute_local": cutoff_minute_local}
        self.bases[cal] = dict(base or {})
        self.evs[cal] = {}

    def add_event(self, cal, day, kind, mask, recorded_at, close=-1, unscheduled=0):
        lst = self.evs[cal].setdefault(day, [])
        seq = sum(len(v) for v in self.evs[cal].values())
        lst.append({"seq": seq, "kind": kind, "mask": mask, "close": close, "recorded_at": recorded_at, "unscheduled": unscheduled})

    def config(self, cal):
        return self.cfgs[cal]

    def base(self, cal, day):
        return self.bases[cal].get(day, 0)

    def events(self, cal, day):
        return self.evs[cal].get(day, [])


# ------------------------------------------------------------------ page text


def strip_controls(s: str) -> str:
    for c in ZERO_WIDTH + BIDI:
        s = s.replace(c, "")
    return s


class _Text(HTMLParser):
    SKIP = ("script", "style", "noscript", "template", "svg", "head")
    BLOCK = ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article",
             "header", "footer", "ul", "ol", "dt", "dd", "blockquote", "pre", "hr", "title", "main", "aside", "nav")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(html) -> str:
    if isinstance(html, (bytes, bytearray)):
        html = bytes(html).decode("utf-8", "replace")
    p = _Text()
    try:
        p.feed(str(html))
        p.close()
    except Exception:
        return ""
    return "".join(p.out)


def clean_text(text) -> tuple:
    """(clean text, too_long): NFKC, controls stripped, spaces collapsed per line, blank lines dropped."""
    t = strip_controls(unicodedata.normalize("NFKC", str(text)))
    lines = []
    for raw in t.replace("\r", "\n").split("\n"):
        line = " ".join(raw.split())
        if line and line != "|":
            lines.append(line)
    out = "\n".join(lines)
    return (out[:PAGE_CHARS], len(out) > PAGE_CHARS)


def fold(s: str) -> str:
    """The form quotes are matched in: NFKC, controls stripped, typographic quotes/dashes folded,
    case folded, every run of whitespace (and table bars) one space."""
    t = strip_controls(unicodedata.normalize("NFKC", str(s)))
    t = "".join(QUOTE_FOLD.get(c, c) for c in t).casefold().replace("|", " ")
    return " ".join(t.split())


def on_page(page_folded: str, quote) -> bool:
    if not isinstance(quote, str):
        return False
    q = fold(quote)
    return 8 <= len(q) <= MAX_QUOTE and q in page_folded


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def fence_tag(text: str) -> str:
    return sha(text)[:12]


# ------------------------------------------------------------------ dates mentioned in a quote

MONTHS = {"january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4, "may": 5,
          "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
          "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12}
WEEKDAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3,
            "thur": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
CJK_WEEKDAYS = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
RELATIVE = {"today": 0, "tomorrow": 1, "今日": 0, "今天": 0, "本日": 0, "明日": 1, "明天": 1, "翌日": 1}


def _tokens(s: str) -> list:
    """Lower-case word and number tokens; punctuation is a separator (except inside 'sept.' etc.)."""
    out, cur = [], ""
    for c in s:
        if c.isalnum() and c.isascii():
            cur += c
        else:
            if cur:
                out.append(cur)
                cur = ""
    if cur:
        out.append(cur)
    return out


def _nearest_year(m: int, d: int, ref: int) -> int:
    """A year-less date: the year that puts it nearest the reference day; -1 if invalid."""
    y0 = civil_from_days(ref)[0]
    best, bestgap = -1, 10**9
    for y in (y0 - 1, y0, y0 + 1):
        if valid_ymd(y, m, d):
            gap = abs(days_from_civil(y, m, d) - ref)
            if gap < bestgap:
                best, bestgap = days_from_civil(y, m, d), gap
    return best


def _num(t: str) -> int:
    t2 = t[:-2] if len(t) > 2 and t[-2:] in ("st", "nd", "rd", "th") and t[:-2].isdigit() else t
    return int(t2) if t2.isdigit() and len(t2) <= 4 else -1


def mentioned_days(quote: str, notice_day: int, ref_day: int) -> set:
    """Every day a quote names, by the forms in DESIGN.md section 6.1. notice_day (-1 if unknown)
    resolves relative words; ref_day picks the year of year-less dates (the notice day if known)."""
    if not isinstance(quote, str):
        return set()
    q = unicodedata.normalize("NFKC", quote)
    low = q.lower()
    anchor = notice_day if notice_day >= 0 else ref_day
    found = set()
    # ISO and year-first numeric: 2026-12-04, 2026/12/04, 2026.12.04
    n = len(low)
    for i in range(n - 9):
        chunk = low[i:i + 10]
        if chunk[:4].isdigit() and chunk[4] in "-/." and chunk[7] == chunk[4] and chunk[5:7].isdigit() and chunk[8:10].isdigit():
            if (i == 0 or not low[i - 1].isdigit()) and (i + 10 == n or not low[i + 10].isdigit()):
                y, m, d = int(chunk[:4]), int(chunk[5:7]), int(chunk[8:10])
                if valid_ymd(y, m, d):
                    found.add(days_from_civil(y, m, d))
    # East Asian: [YYYY年|ROC年]M月D日
    i = 0
    while i < n:
        j = low.find("月", i)
        if j < 0:
            break
        a = j - 1
        while a >= 0 and low[a].isdigit():
            a -= 1
        mtxt = low[a + 1:j]
        b = j + 1
        while b < n and low[b].isdigit():
            b += 1
        dtxt = low[j + 1:b]
        if mtxt and dtxt and b < n and low[b] in "日号號" and len(mtxt) <= 2 and len(dtxt) <= 2:
            m, d = int(mtxt), int(dtxt)
            y = -1
            if a >= 0 and low[a] == "年":
                c = a - 1
                while c >= 0 and low[c].isdigit():
                    c -= 1
                ytxt = low[c + 1:a]
                if ytxt:
                    yv = int(ytxt)
                    y = yv if yv >= 1000 else (yv + 1911 if 80 <= yv <= 189 else -1)
            if y > 0:
                if valid_ymd(y, m, d):
                    found.add(days_from_civil(y, m, d))
            elif 1 <= m <= 12:
                day = _nearest_year(m, d, anchor)
                if day >= 0:
                    found.add(day)
        i = j + 1
    # words: "4 December 2026", "December 4, 2026", "Dec. 4", "4th of December"
    toks = _tokens(low)
    for k, t in enumerate(toks):
        if t in MONTHS:
            m = MONTHS[t]
            cand = []
            # day after month: December 4 [, 2026]
            if k + 1 < len(toks) and 1 <= _num(toks[k + 1]) <= 31:
                d = _num(toks[k + 1])
                y = _num(toks[k + 2]) if k + 2 < len(toks) and 2000 <= _num(toks[k + 2]) <= 2100 else -1
                cand.append((y, d))
            # day before month: 4 December [2026] / 4th of December
            back = k - 1
            if back >= 0 and toks[back] == "of":
                back -= 1
            if back >= 0 and 1 <= _num(toks[back]) <= 31:
                d = _num(toks[back])
                y = _num(toks[k + 1]) if k + 1 < len(toks) and 2000 <= _num(toks[k + 1]) <= 2100 else -1
                cand.append((y, d))
            for y, d in cand:
                if y > 0:
                    if valid_ymd(y, m, d):
                        found.add(days_from_civil(y, m, d))
                else:
                    day = _nearest_year(m, d, anchor)
                    if day >= 0:
                        found.add(day)
    # relative words, resolved from the notice date only
    if notice_day >= 0:
        for w, off in RELATIVE.items():
            if w.isascii():
                if w in toks:
                    found.add(notice_day + off)
            elif w in low:
                found.add(notice_day + off)
        for k, t in enumerate(toks):
            if t in WEEKDAYS and k > 0 and toks[k - 1] in ("this", "next", "coming"):
                wd = WEEKDAYS[t]
                ahead = (wd - weekday(notice_day)) % 7
                if toks[k - 1] == "next" and ahead == 0:
                    ahead = 7
                found.add(notice_day + ahead)
        for k in range(n - 1):
            if low[k] in "本這这下" and low[k + 1] in "週周" and k + 2 < n and low[k + 2] in CJK_WEEKDAYS:
                wd = CJK_WEEKDAYS[low[k + 2]]
                ahead = (wd - weekday(notice_day)) % 7
                if low[k] == "下":
                    ahead += 7 if ahead == 0 else 0
                found.add(notice_day + ahead)
    return found


# ------------------------------------------------------------------ checking a model's reading


def refusal(code: str, verdict: str = "", detail: str = "") -> dict:
    return {"decision": "REFUSE", "code": code, "layer": LAYER[code[0]], "verdict": verdict, "events": [],
            "announced_at": 0, "notice_day": -1, "detail": detail[:160]}


def _quote_ok(page_folded, q) -> bool:
    return isinstance(q, str) and on_page(page_folded, q)


def _market_ok(market_quote: str, names: list) -> bool:
    f = fold(market_quote)
    for name in names:
        nf = fold(name)
        if not nf:
            continue
        i = f.find(nf)
        while i >= 0:
            before = f[i - 1] if i > 0 else " "
            after = f[i + len(nf)] if i + len(nf) < len(f) else " "
            if not (before.isalnum() and before.isascii()) and not (after.isalnum() and after.isascii()):
                return True
            i = f.find(nf, i + 1)
    return False


def check_reading(page_text: str, ans, cfg: dict, now_minute: int) -> dict:
    """The code checks of DESIGN.md section 6 on one node's model answer. `cfg` is the calendar config
    (market_names, utc_offset_min, window_past_days, window_future_days). Returns a decision dict."""
    if not isinstance(ans, dict):
        return refusal("S_SHAPE")
    verdict = ans.get("verdict")
    if not isinstance(verdict, str) or verdict.strip().upper() not in VERDICTS:
        return refusal("S_SHAPE")
    verdict = verdict.strip().upper()
    if verdict != "RECORD":
        return refusal("M_" + verdict, verdict)
    page = fold(page_text)
    mq = ans.get("market_quote")
    if not _quote_ok(page, mq):
        return refusal("Q_NOT_ON_PAGE", verdict, "market quote")
    if not _market_ok(mq, cfg["market_names"]):
        return refusal("Q_MARKET", verdict)
    tx_day = now_minute // DAY_MIN
    # notice date: must be stated in its own verified quote to count
    notice_day = -1
    nd, ndq = ans.get("notice_date"), ans.get("notice_date_quote")
    if nd not in (None, ""):
        d = parse_iso(nd)
        if d < 0:
            return refusal("S_SHAPE", verdict, "notice_date")
        if isinstance(ndq, str) and ndq and _quote_ok(page, ndq) and d in mentioned_days(ndq, -1, tx_day):
            notice_day = d
    # announcement time: only from a verified quote that contains it
    announced = 0
    at, aq = ans.get("announced_time"), ans.get("announced_quote")
    if notice_day >= 0:
        local = notice_day * DAY_MIN + 23 * 60 + 59
        if at not in (None, ""):
            t = parse_hhmm(at)
            if t < 0:
                return refusal("S_TIME", verdict)
            if isinstance(aq, str) and _quote_ok(page, aq) and _time_in(aq, t):
                local = notice_day * DAY_MIN + t
        announced = min(local - cfg["utc_offset_min"], now_minute)
    else:
        announced = now_minute
    evs = ans.get("events")
    if not isinstance(evs, list) or not evs:
        return refusal("S_SHAPE", verdict, "events")
    if len(evs) > MAX_EVENTS:
        return refusal("S_TOO_MANY", verdict)
    out = []
    for e in evs:
        if not isinstance(e, dict):
            return refusal("S_SHAPE", verdict, "event")
        day = parse_iso(e.get("date"))
        if day < 0:
            return refusal("W_YEAR" if isinstance(e.get("date"), str) and len(e.get("date")) == 10 else "S_SHAPE", verdict, "date")
        kind = e.get("kind")
        if not isinstance(kind, str) or kind.strip().upper() not in KINDS:
            return refusal("S_KIND", verdict)
        kind = kind.strip().upper()
        mask = scope_mask(e.get("scope"))
        if mask < 0:
            return refusal("S_SCOPE", verdict)
        close = -1
        if kind == "EARLY_CLOSE":
            close = parse_hhmm(e.get("close_time"))
            if close < 0:
                return refusal("S_TIME", verdict, "close_time")
        elif e.get("close_time") not in (None, ""):
            return refusal("S_TIME", verdict, "close_time on a non-early event")
        q = e.get("quote")
        if not _quote_ok(page, q):
            return refusal("Q_NOT_ON_PAGE", verdict, "event quote")
        if day not in mentioned_days(q, notice_day, notice_day if notice_day >= 0 else tx_day):
            return refusal("Q_DATE", verdict, iso(day))
        if kind == "EARLY_CLOSE" and not _time_in(q, close):
            return refusal("Q_TIME", verdict)
        if day < tx_day - cfg["window_past_days"] or day > tx_day + cfg["window_future_days"]:
            return refusal("W_WINDOW", verdict, iso(day))
        out.append((day, kind, mask, close))
    canon = sorted(set(out))
    if len(canon) != len(out):
        return refusal("S_SHAPE", verdict, "duplicate events")
    days_kinds = {}
    for day, kind, mask, close in canon:
        for bit in (TRADING, SETTLEMENT, PAYMENTS):
            if mask & bit:
                if (day, bit) in days_kinds:
                    return refusal("S_SCOPE", verdict, "two events for one day and service")
                days_kinds[(day, bit)] = kind
    return {"decision": "RECORD", "code": "OK", "layer": "", "verdict": verdict,
            "events": [list(x) for x in canon], "announced_at": announced, "notice_day": notice_day, "detail": ""}


def _time_in(quote: str, minutes: int) -> bool:
    """Does the quote state this clock time (14:00, 2:00 pm, 2 p.m., 2pm, 14.00, 14時)?"""
    low = unicodedata.normalize("NFKC", quote).lower().replace(" ", " ")
    h, m = divmod(minutes, 60)
    forms = [f"{h:02d}:{m:02d}", f"{h}:{m:02d}", f"{h:02d}.{m:02d}", f"{h}.{m:02d}", f"{h:02d}h{m:02d}"]
    if m == 0:
        forms += [f"{h}時", f"{h}点", f"{h}點"]
    h12 = h % 12 or 12
    suffix = ("am", "a.m.", "a. m.") if h < 12 else ("pm", "p.m.", "p. m.")
    for sfx in suffix:
        forms += [f"{h12}:{m:02d} {sfx}", f"{h12}:{m:02d}{sfx}", f"{h12}.{m:02d} {sfx}", f"{h12}.{m:02d}{sfx}"]
        if m == 0:
            forms += [f"{h12} {sfx}", f"{h12}{sfx}"]
    if h == 12 and m == 0:
        forms += ["noon", "midday"]
    for f in forms:
        i = low.find(f)
        while i >= 0:
            before = low[i - 1] if i > 0 else " "
            after = low[i + len(f)] if i + len(f) < len(low) else " "
            if not before.isdigit() and not (f[-1].isdigit() and after.isdigit()):
                return True
            i = low.find(f, i + 1)
    return False


def canonical(r: dict) -> tuple:
    """What validators compare: RECORD with its events and announcement minute, or REFUSE."""
    if r["decision"] != "RECORD":
        return ("REFUSE",)
    return ("RECORD", tuple(tuple(e) for e in r["events"]), r["announced_at"])


def canon_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
# ==== calendar_engine: end ====
