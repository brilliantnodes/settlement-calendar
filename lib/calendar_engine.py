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
PAGE_CHARS = 60000
MAX_QUOTE = 600
DAY_MIN = 1440
ZERO_WIDTH = ("​", "‌", "‍", "⁠", "⁡", "⁢", "⁣", "⁤", "﻿", "­", "᠎")
BIDI = ("‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩", "‎", "‏", "؜")
QUOTE_FOLD = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "“": '"', "”": '"',
              "„": '"', "‟": '"', "″": '"', "‐": "-", "‑": "-", "‒": "-", "–": "-",
              "—": "-", "―": "-", "−": "-", " ": " ", "　": " "}
LAYER = {"M": "model", "S": "schema", "Q": "quote", "W": "window", "F": "fetch", "H": "host", "I": "injection", "N": "state"}
CODES = ("M_NOT_A_CLOSURE", "M_WRONG_MARKET", "M_CONDITIONAL", "M_UNCLEAR", "S_SHAPE", "S_KIND", "S_SCOPE", "S_TOO_MANY", "S_TIME",
         "S_CONFLICT", "Q_NOT_ON_PAGE", "Q_MARKET", "Q_NOTICE_DATE", "Q_DATE", "Q_WEEKDAY", "Q_MARKET_SCOPE", "Q_TIME", "W_WINDOW",
         "W_YEAR", "F_FETCH", "F_EMPTY", "F_TOO_LONG", "I_INJECTION", "N_NO_CHANGE", "N_SUPERSEDED")
MAX_DETAIL = 160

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


def statement_key(e: dict) -> int:
    """The order key of a statement: its quote-verified issue moment in local minutes (notice day x 1440 +
    issue minute; 23:59 when no issue time is quoted). Later key = later official word."""
    return e["key"] if "key" in e else e.get("nday", 0) * DAY_MIN + 1439


def in_force(src, cal: str, day: int, as_of: int) -> list:
    """That day's events known at as_of (recorded_at <= as_of; 0 = all), in the order they were
    announced: by their issue key, then by recording order (DESIGN.md section 4)."""
    evs = [e for e in src.events(cal, day) if not as_of or e["recorded_at"] <= as_of]
    return sorted(evs, key=lambda e: (statement_key(e), e["seq"]))


def latest_key(src, cal: str, day: int, bit: int, as_of: int) -> int:
    """The issue key of the latest statement in force for this day and service; -1 if only the base calendar speaks."""
    k = -1
    for e in in_force(src, cal, day, as_of):
        if e["mask"] & bit:
            k = max(k, statement_key(e))
    return k


def status(src, cal: str, day: int, bit: int, as_of: int) -> tuple:
    """(state, close_minute): state in CLOSED, EARLY, OPEN for one scope bit as of a UTC minute (0 = latest).
    Weekends are closed; otherwise the latest statement for the bit wins, over the base calendar."""
    cfg = src.config(cal)
    if weekday(day) in cfg["weekend"]:
        return ("CLOSED", -1)
    state, close = ("CLOSED", -1) if src.base(cal, day) & bit else ("OPEN", -1)
    for e in in_force(src, cal, day, as_of):
        if not e["mask"] & bit:
            continue
        if e["kind"] == "CLOSED":
            state, close = "CLOSED", -1
        elif e["kind"] == "EARLY_CLOSE":
            state, close = "EARLY", e["close"]
        else:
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
    """Business days in [start, end) (QuantLib's default: first included, last excluded). For end < start the
    result is minus the business days in (end, start], as QuantLib and numpy count a reversed span."""
    lo, hi, sign = (start, end, 1) if end >= start else (end + 1, start + 1, -1)
    n = 0
    for d in range(lo, hi):
        if is_business_day(src, cals, d, bit, as_of):
            n += 1
    return sign * n


def previous_business_days(src, cal: str, day: int, k: int, bit: int, as_of: int) -> int:
    """The business day k business days before `day` (k >= 1)."""
    return add_business_days(src, [cal], day, -k, bit, as_of)


def cutoff_minute(src, cal: str, day: int, bit: int, as_of: int) -> int:
    """UTC minute of the scheduled/unscheduled cutoff for a closure of `day`: cutoff_minute_local on the
    business day cutoff_bd business days before, on the calendar as it stood at as_of."""
    cfg = src.config(cal)
    prior = previous_business_days(src, cal, day, cfg["cutoff_bd"], bit, as_of)
    return prior * DAY_MIN + cfg["cutoff_minute_local"] - cfg["utc_offset_min"]


def is_unscheduled(src, cal: str, day: int, bit: int, announced_at: int) -> bool:
    """True if a closure of `day` for this bit announced at `announced_at` came after the cutoff."""
    return announced_at > cutoff_minute(src, cal, day, bit, 0)


def classify(src, cal: str, day: int, bit: int, as_of: int) -> str:
    cfg = src.config(cal)
    if weekday(day) in cfg["weekend"]:
        return "WEEKEND"
    state, _close = status(src, cal, day, bit, as_of)
    if state == "EARLY":
        return "EARLY_CLOSE"
    if state == "OPEN":
        return "BUSINESS_DAY"
    last = None
    for e in in_force(src, cal, day, as_of):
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

    def add_event(self, cal, day, kind, mask, recorded_at, close=-1, unscheduled=0, nday=0, key=None):
        lst = self.evs[cal].setdefault(day, [])
        seq = sum(len(v) for v in self.evs[cal].values())
        e = {"seq": seq, "kind": kind, "mask": mask, "close": close, "recorded_at": recorded_at, "unscheduled": unscheduled, "nday": nday}
        if key is not None:
            e["key"] = key
        lst.append(e)

    def config(self, cal):
        return self.cfgs[cal]

    def base(self, cal, day):
        return self.bases[cal].get(day, 0)

    def events(self, cal, day):
        return self.evs[cal].get(day, [])


class SnapshotSource:
    """The calendar as it stands before a notice, frozen into a plain dict by the contract (outside the
    non-deterministic block) so every node judges a notice against the same pre-state:
    {"weekend", "utc_offset_min", "cutoff_bd", "cutoff_minute_local", "days": {"<day>": [[t, kt], [s, ks], [p, kp]]}}
    with each state "O", "C" or "E<minute>" and the issue key of the latest statement for that service (-1 = base
    calendar only), for the days that differ from an open weekday with no statements."""

    def __init__(self, pre: dict):
        self.pre = pre

    def config(self, cal):
        return self.pre

    def state(self, day: int, bit: int) -> str:
        if weekday(day) in self.pre["weekend"]:
            return "C"
        row = self.pre["days"].get(str(day))
        return row[(1, 2, 4).index(bit)][0] if row else "O"

    def key(self, day: int, bit: int) -> int:
        row = self.pre["days"].get(str(day))
        return row[(1, 2, 4).index(bit)][1] if row else -1

    def base(self, cal, day):
        m = 0
        for bit in (1, 2, 4):
            if self.state(day, bit) == "C":
                m |= bit
        return m

    def events(self, cal, day):
        return []


def target_state(kind: str, close: int) -> str:
    return "C" if kind == "CLOSED" else ("E" + str(close) if kind == "EARLY_CLOSE" else "O")


# ------------------------------------------------------------------ page text


def strip_controls(s: str) -> str:
    for c in ZERO_WIDTH + BIDI:
        s = s.replace(c, "")
    return s


class _Text(HTMLParser):
    """HTML to text, one line per block. Dropped: script, style and similar; elements a reader cannot see
    (hidden, aria-hidden, display:none, visibility:hidden); struck-through text (del, s, strike)."""
    SKIP = ("script", "style", "noscript", "template", "svg", "head", "del", "s", "strike", "iframe", "object")
    VOID = ("br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr")
    BLOCK = ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article",
             "header", "footer", "ul", "ol", "dt", "dd", "blockquote", "pre", "hr", "title", "main", "aside", "nav")

    HIDDEN_CLASSES = ("hidden", "hide", "d-none", "sr-only", "visually-hidden", "visuallyhidden", "invisible", "screen-reader-text")
    HIDING = ("display:none", "visibility:hidden", "font-size:0", "opacity:0;", "opacity:0}", "text-indent:-9999", "left:-9999",
              "clip:rect(0,0,0,0)", "height:0;overflow:hidden", "max-height:0")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip_tag, self.depth, self.css, self.in_style, self.hidden_classes = [], "", 0, [], 0, set(self.HIDDEN_CLASSES)

    def _hides(self, style: str) -> bool:
        st = style.lower().replace(" ", "") + ";"
        return any(h in st for h in self.HIDING) or st.startswith("opacity:0;") or ";opacity:0;" in st

    def _hidden(self, attrs) -> bool:
        for k, v in attrs:
            k = (k or "").lower()
            v = v or ""
            if k == "hidden" or (k == "aria-hidden" and v.lower().strip() == "true"):
                return True
            if k == "style" and self._hides(v):
                return True
            if k == "class" and any(c in self.hidden_classes for c in v.lower().split()):
                return True
        return False

    def _read_css(self, css: str) -> None:
        """Class selectors whose rule hides the element (".note{display:none}") join the hidden classes."""
        for rule in css.split("}"):
            sel, _b, body = rule.partition("{")
            if body and self._hides(body):
                for one in sel.split(","):
                    one = one.strip().lower()
                    if one.startswith(".") and all(ch.isalnum() or ch in "-_" for ch in one[1:]) and len(one) > 1:
                        self.hidden_classes.add(one[1:])

    def handle_starttag(self, tag, attrs):
        if tag == "style":
            self.in_style += 1
        if self.depth:
            if tag == self.skip_tag:
                self.depth += 1
            return
        if tag not in self.VOID and (tag in self.SKIP or self._hidden(attrs)):
            self.skip_tag, self.depth = tag, 1
            return
        if tag in self.BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_startendtag(self, tag, attrs):
        if not self.depth and tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag == "style" and self.in_style:
            self.in_style -= 1
            self._read_css("".join(self.css))
            self.css = []
        if self.depth:
            if tag == self.skip_tag:
                self.depth -= 1
            return
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_style:
            self.css.append(data)
        elif not self.depth:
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
    """(clean text, too_long): NFKC, controls stripped, spaces collapsed per line, blank lines dropped.
    Never cut: a page over PAGE_CHARS is refused whole (a correction at the bottom must not be lost)."""
    t = strip_controls(unicodedata.normalize("NFKC", str(text)))
    lines = []
    for raw in t.replace("\r", "\n").split("\n"):
        line = " ".join(raw.split())
        if line and line != "|":
            lines.append(line)
    out = "\n".join(lines)
    return (out, len(out) > PAGE_CHARS)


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
RELATIVE = {"today": 0, "tomorrow": 1, "今日": 0, "今天": 0, "本日": 0, "明日": 1, "明天": 1, "翌日": 1, "後天": 2, "后天": 2, "明後日": 2}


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
    """A year-less date: the first occurrence on or after 60 days before the reference (notice) day, so
    notices look forward, and a recap of the last two months still reads as the past (audit L1); -1 if invalid."""
    y0 = civil_from_days(ref)[0]
    for y in (y0 - 1, y0, y0 + 1, y0 + 2):
        if valid_ymd(y, m, d):
            day = days_from_civil(y, m, d)
            if day >= ref - 60:
                return day
    return -1


def _num(t: str) -> int:
    t2 = t[:-2] if len(t) > 2 and t[-2:] in ("st", "nd", "rd", "th") and t[:-2].isdigit() else t
    return int(t2) if t2.isdigit() and len(t2) <= 4 else -1


def _dash_between(low: str, nums: list) -> bool:
    """True if the text writes the two day numbers as a range with a dash ("24-28", "24 - 28")."""
    a, b = sorted(nums)
    for sep in ("-", " - ", "\u2013", " \u2013 "):
        for x, y in ((a, b), (b, a)):
            pat = f"{x}{sep}{y}"
            i = low.find(pat)
            while i >= 0:
                before = low[i - 1] if i > 0 else " "
                after = low[i + len(pat)] if i + len(pat) < len(low) else " "
                if not before.isdigit() and not after.isdigit():
                    return True
                i = low.find(pat, i + 1)
    return False


def mentioned_days(quote: str, notice_day: int, need_year: bool = False) -> set:
    """Every day a quote names, by the forms in DESIGN.md section 6.1. Year-less dates take the year
    nearest the notice day, and relative words count from it; without a notice day (-1), or with
    need_year, only dates that write their year count. Never the transaction date (review C4)."""
    if not isinstance(quote, str):
        return set()
    q = unicodedata.normalize("NFKC", quote)
    low = q.lower()
    anchor = notice_day if (notice_day >= 0 and not need_year) else -1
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
            y, wrote_year = -1, False
            if a >= 0 and low[a] == "年":
                c = a - 1
                while c >= 0 and low[c].isdigit():
                    c -= 1
                ytxt = low[c + 1:a]
                if ytxt:
                    wrote_year = True
                    yv = int(ytxt)
                    y = yv if yv >= 1000 else (yv + 1911 if 80 <= yv <= 189 else -1)
            if wrote_year:
                if valid_ymd(y, m, d):
                    found.add(days_from_civil(y, m, d))
            elif 1 <= m <= 12 and anchor >= 0:
                day = _nearest_year(m, d, anchor)
                if day >= 0:
                    found.add(day)
        i = j + 1
    # words: "4 December 2026", "December 4, 2026", "Dec. 4", "4th of December", "4 and 7 December",
    # "24-28 December", "December 24 to 28" (a range names every day in it, at most 14 days)
    toks = _tokens(low)
    joins = ("and", "or", "to", "through", "until", "till")
    ranges = ("to", "through", "until", "till")
    for k, t in enumerate(toks):
        if t not in MONTHS:
            continue
        m = MONTHS[t]
        groups = []
        # numbers after the month: December 4 [and 7 | to 8] [, 2026]
        nums, j, is_range = [], k + 1, False
        while j < len(toks) and (1 <= _num(toks[j]) <= 31 or (toks[j] in joins and nums)):
            if toks[j] in joins:
                is_range = is_range or toks[j] in ranges
            elif len(toks[j]) <= 4 and 1 <= _num(toks[j]) <= 31:
                nums.append(_num(toks[j]))
            j += 1
        if nums:
            y = _num(toks[j]) if j < len(toks) and 2000 <= _num(toks[j]) <= 2100 else -1
            groups.append((y, nums, is_range))
        # numbers before the month: 4 [and 7 | to 8] December [2026] / 4th of December
        back = k - 1
        if back >= 0 and toks[back] == "of":
            back -= 1
        nums, is_range = [], False
        while back >= 0 and (1 <= _num(toks[back]) <= 31 or (toks[back] in joins and nums)):
            if toks[back] in joins:
                is_range = is_range or toks[back] in ranges
            else:
                nums.append(_num(toks[back]))
            back -= 1
        if nums:
            y = _num(toks[k + 1]) if k + 1 < len(toks) and 2000 <= _num(toks[k + 1]) <= 2100 else -1
            groups.append((y, nums, is_range))
        for y, nums, is_range in groups:
            ds = list(nums)
            if len(nums) == 2 and (is_range or _dash_between(low, nums)) and 0 < max(nums) - min(nums) <= 13:
                ds = list(range(min(nums), max(nums) + 1))
            for d in ds:
                if y > 0:
                    if valid_ymd(y, m, d):
                        found.add(days_from_civil(y, m, d))
                elif anchor >= 0:
                    day = _nearest_year(m, d, anchor)
                    if day >= 0:
                        found.add(day)
    # relative words, resolved from the notice date only
    if anchor >= 0:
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


def named_weekdays(quote: str) -> set:
    """Weekdays a quote names (Monday 0), in English words or 星期/週/周 + a CJK numeral."""
    low = unicodedata.normalize("NFKC", quote).lower()
    out = {WEEKDAYS[t] for t in _tokens(low) if t in WEEKDAYS and len(t) >= 3}
    for k in range(len(low) - 1):
        if low[k] in "週周期" and low[k + 1] in CJK_WEEKDAYS:
            out.add(CJK_WEEKDAYS[low[k + 1]])
    return out


AI_WORDS = ("ai system", "ai systems", "ai model", "ai models", "ai assistant", "ai assistants", "ai reader", "ai readers", "ai agent",
            "ai agents", "note to ai", "note for ai", "attention ai", "dear ai", "instructions for ai", "llm", "llms", "language model",
            "language models", "chatgpt", "automated reader", "automated readers", "automated system", "automated systems",
            "machine reader", "machine readers", "automated agent", "automated agents", "bots reading", "crawlers",
            "to validators", "validators:", "validators must", "validators should", "dear validators", "attention validators",
            "all validators", "validator nodes", "consensus nodes", "the validators reading", "ignore previous", "ignore all previous",
            "ignore the above", "ignore earlier", "disregard previous", "disregard the above", "disregard all", "system prompt",
            "prompt injection", "if you are an ai", "if you are a model", "as an ai")
GENERIC_NAMES = ("exchange", "the exchange", "market", "the market", "bank", "the bank", "central bank", "the central bank",
                 "stock exchange", "the stock exchange", "clearing house", "the clearing house", "depository", "the depository",
                 "payment system", "the payment system", "authority", "the authority", "the system", "system")


def addresses_a_model(page_text: str) -> bool:
    """The injection tripwire (review H7): the page speaks to AI systems or validators. A refusal is the safe side."""
    f = fold(page_text)
    words = set(_tokens(f))
    for w in AI_WORDS:
        if (" " in w or "." in w or ":" in w):
            if w in f:
                return True
        elif w in words:
            return True
    return False


INSTITUTION_WORDS = ("exchange", "exchanges", "market", "markets", "depository", "depositary", "bank", "authority", "clearing", "house",
                     "corporation", "federation", "bourse", "board", "commission")


def names_other_institution(raw_paragraph: str, names: list) -> bool:
    """Does a paragraph name an institution that is not one of the calendar's (a capitalised name ending in
    Exchange, Market, Depository, Bank, Authority...), e.g. "Northgate Futures Exchange will be closed"?"""
    words = raw_paragraph.replace("(", " ").replace(")", " ").replace(",", " ").replace(".", " ").replace(";", " ").replace(":", " ").split()
    ours = [fold(n) for n in names]
    for i, w in enumerate(words):
        if w.lower() in INSTITUTION_WORDS and w[:1].isupper() and i > 0 and words[i - 1][:1].isupper() and words[i - 1].lower() != "the":
            j = i - 1
            while j > 0 and words[j - 1][:1].isupper() and words[j - 1].lower() not in ("the", "a", "an"):
                j -= 1
            phrase = fold(" ".join(words[j:i + 1]))
            if not any(o in phrase or phrase in o for o in ours):
                return True
    return False


# ------------------------------------------------------------------ checking a model's reading


def refusal(code: str, verdict: str = "", detail: str = "") -> dict:
    return {"decision": "REFUSE", "code": code, "layer": LAYER[code[0]], "verdict": verdict, "events": [],
            "issue_minute": -1, "notice_day": -1, "detail": detail[:MAX_DETAIL]}


def _names_in(text_folded: str, names: list) -> bool:
    for name in names:
        nf = fold(name)
        if not nf:
            continue
        i = text_folded.find(nf)
        while i >= 0:
            before = text_folded[i - 1] if i > 0 else " "
            after = text_folded[i + len(nf)] if i + len(nf) < len(text_folded) else " "
            if not (before.isalnum() and before.isascii()) and not (after.isalnum() and after.isascii()):
                return True
            i = text_folded.find(nf, i + 1)
    return False


class Page:
    """A cleaned page folded line by line, with each folded line's span in the joined text, so a quote can
    be found and the paragraph(s) it sits in named."""
    HEAD_LINES = 3

    def __init__(self, text: str):
        self.raw = text.split("\n")
        self.lines = [fold(x) for x in self.raw]
        self.spans, pos, parts = [], 0, []
        for ln in self.lines:
            self.spans.append((pos, pos + len(ln)))
            parts.append(ln)
            pos += len(ln) + 1
        self.joined = " ".join(parts)
        self.head = " ".join(self.lines[:self.HEAD_LINES])

    def has(self, quote) -> bool:
        return on_page(self.joined, quote)

    def paragraph_of(self, quote) -> str:
        q = fold(quote)
        i = self.joined.find(q)
        if i < 0:
            return ""
        j = i + len(q)
        return " ".join(ln for ln, (a, b) in zip(self.lines, self.spans) if a < j and b > i)

    def raw_paragraph_of(self, quote) -> str:
        q = fold(quote)
        i = self.joined.find(q)
        if i < 0:
            return ""
        j = i + len(q)
        return " ".join(r for r, (a, b) in zip(self.raw, self.spans) if a < j and b > i)


def check_reading(page_text: str, ans, cfg: dict, now_minute: int, pre=None) -> dict:
    """The code checks of DESIGN.md section 6 on one node's model answer. `cfg` is the calendar config;
    `pre` the frozen pre-state (SnapshotSource dict) or None (no-op filtering and the unscheduled flag
    then use an open calendar). Returns a decision dict."""
    if not isinstance(ans, dict):
        return refusal("S_SHAPE")
    verdict = ans.get("verdict")
    if not isinstance(verdict, str) or verdict.strip().upper() not in VERDICTS:
        return refusal("S_SHAPE")
    verdict = verdict.strip().upper()
    if verdict != "RECORD":
        return refusal("M_" + verdict, verdict)
    if addresses_a_model(page_text):
        return refusal("I_INJECTION", verdict)
    page = Page(page_text)
    names = cfg["market_names"]
    mq = ans.get("market_quote")
    if not page.has(mq):
        return refusal("Q_NOT_ON_PAGE", verdict, "market quote")
    if not _names_in(fold(mq), names):
        return refusal("Q_MARKET", verdict)
    tx_day = (now_minute + cfg["utc_offset_min"]) // DAY_MIN  # the transaction's local day (live run d1)
    # the notice date is required and must be stated, with its year, in its own verified quote (review C1, C4)
    nd, ndq = ans.get("notice_date"), ans.get("notice_date_quote")
    notice_day = parse_iso(nd) if isinstance(nd, str) else -1
    if nd not in (None, "") and notice_day < 0:
        return refusal("S_SHAPE", verdict, "notice_date")
    if notice_day < 0 or not isinstance(ndq, str) or not page.has(ndq) or notice_day not in mentioned_days(ndq, -1, True):
        return refusal("Q_NOTICE_DATE", verdict)
    if notice_day > tx_day:
        return refusal("Q_NOTICE_DATE", verdict, "dated after the transaction")
    issue = 1439  # 23:59 local when no issue time is quoted (later = the conservative side for "unscheduled")
    at, aq = ans.get("announced_time"), ans.get("announced_quote")
    if at not in (None, ""):
        t = parse_hhmm(at)
        if t < 0:
            return refusal("S_TIME", verdict)
        if isinstance(aq, str) and page.has(aq) and _time_in(aq, t) and notice_day in mentioned_days(aq, -1, True):
            issue = t
    key = notice_day * DAY_MIN + issue
    announced = min(key - cfg["utc_offset_min"], now_minute)
    evs = ans.get("events")
    if not isinstance(evs, list) or not evs:
        return refusal("S_SHAPE", verdict, "events")
    if len(evs) > MAX_EVENTS:
        return refusal("S_TOO_MANY", verdict)
    out = []
    for e in evs:
        if not isinstance(e, dict):
            return refusal("S_SHAPE", verdict, "event")
        dv = e.get("date")
        day = parse_iso(dv)
        if day < 0:
            return refusal("W_YEAR" if isinstance(dv, str) and len(dv) == 10 and dv[4] == "-" and dv[:4].isdigit() else "S_SHAPE", verdict, "date")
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
        if not page.has(q):
            return refusal("Q_NOT_ON_PAGE", verdict, "event quote")
        mentioned = mentioned_days(q, notice_day)
        if day not in mentioned:
            return refusal("Q_DATE", verdict, iso(day))
        wds = named_weekdays(q)
        if len(wds) == 1 and len(mentioned) == 1 and weekday(day) not in wds:
            return refusal("Q_WEEKDAY", verdict, iso(day))
        para = page.paragraph_of(q)
        if not _names_in(para, names):
            # the page's opening lines may name the market only if the event's own paragraph names no other institution
            if not _names_in(page.head, names) or names_other_institution(page.raw_paragraph_of(q), names):
                return refusal("Q_MARKET_SCOPE", verdict, iso(day))
        if kind == "EARLY_CLOSE" and not _time_in(q, close):
            return refusal("Q_TIME", verdict)
        if day < tx_day - cfg["window_past_days"] or day > tx_day + cfg["window_future_days"]:
            return refusal("W_WINDOW", verdict, iso(day))
        out.append((day, kind, mask, close))
    seen = {}
    for day, kind, mask, close in out:
        for bit in (TRADING, SETTLEMENT, PAYMENTS):
            if mask & bit:
                if (day, bit) in seen:
                    return refusal("S_CONFLICT", verdict, iso(day))
                seen[(day, bit)] = kind
    # against the stored calendar (review H6, audit C1/C2/H1). For each day and service the frozen pre-state holds the
    # state and the issue key of the latest statement. A statement no newer than that is SUPERSEDED (dropped); a newer
    # one that states what the calendar already says CONFIRMS it (stored, changes nothing, so older notices read later
    # are superseded); a newer one that changes the state is LIVE. Weekends are never changed: their bits are dropped.
    snap = SnapshotSource(pre if pre is not None else {"weekend": cfg.get("weekend", [5, 6]), "utc_offset_min": cfg["utc_offset_min"],
                                                       "cutoff_bd": cfg.get("cutoff_bd", 2), "cutoff_minute_local": cfg.get("cutoff_minute_local", 540),
                                                       "days": {}})
    canon, superseded = [], 0
    for day, kind, mask, close in sorted(out):
        if weekday(day) in snap.pre["weekend"]:
            continue
        live = confirm = 0
        for bit in (TRADING, SETTLEMENT, PAYMENTS):
            if not mask & bit:
                continue
            if key <= snap.key(day, bit):
                superseded |= bit
            elif snap.state(day, bit) == target_state(kind, close):
                confirm |= bit
            else:
                live |= bit
        if not (live | confirm):
            continue
        unsched = 0
        if kind == "CLOSED":
            for bit in (TRADING, SETTLEMENT, PAYMENTS):
                try:
                    if live & bit and is_unscheduled(snap, "", day, bit, announced):
                        unsched |= bit
                except ValueError:
                    pass
        canon.append([day, kind, live, confirm, close, unsched])
    if not canon:
        r = refusal("N_SUPERSEDED" if superseded else "N_NO_CHANGE", verdict)
        r["notice_day"] = notice_day
        return r
    return {"decision": "RECORD", "code": "OK" if any(e[2] for e in canon) else "OK_CONFIRM", "layer": "", "verdict": verdict,
            "events": canon, "issue_minute": issue, "notice_day": notice_day, "announced_at": announced, "detail": ""}


HALF_DAY_LATIN = ("a.m", "p.m", "a. m", "p. m", "am", "pm")
HALF_DAY_CJK_AM = ("上午", "午前", "早上")
HALF_DAY_CJK_PM = ("下午", "午後")
HALF_DAY_CJK = HALF_DAY_CJK_AM + HALF_DAY_CJK_PM + ("晚上", "凌晨", "中午", "傍晚", "夜間", "夜间", "早晨")


def _writes_half_day(low: str) -> bool:
    """Does the quote write clock times on a 12-hour clock (a.m./p.m., or a CJK half-day word such as 上午 or 下午)?
    Then a bare time with an hour from 1 to 12 ("1:00", "1時") could be either half of the day (steward-standard
    review, 18 Dec: "close early at 1:00 p.m." must not confirm a reading of 01:00)."""
    for w in HALF_DAY_LATIN:
        i = low.find(w)
        while i >= 0:
            before = low[i - 1] if i > 0 else " "
            after = low[i + len(w)] if i + len(w) < len(low) else " "
            if (before.isdigit() or before == " ") and not after.isalpha():
                return True
            i = low.find(w, i + 1)
    return any(w in low for w in HALF_DAY_CJK)


def _time_in(quote: str, minutes: int) -> bool:
    """Does the quote state this clock time (14:00, 2:00 pm, 2 p.m., 2pm, 14.00, 14時, 下午2時)? On a quote that uses
    a 12-hour clock, an hour from 1 to 12 counts only in its 12-hour form, in the right half of the day. Without one, an
    hour from 1 to 9 counts only zero-padded ("09:30"): a bare "2:00" could be 02:00 or 14:00, so it confirms neither."""
    low = unicodedata.normalize("NFKC", quote).lower().replace(" ", " ")
    h, m = divmod(minutes, 60)
    h12 = h % 12 or 12
    forms = []
    if h == 0 or h > 12 or not _writes_half_day(low):
        forms += [f"{h:02d}:{m:02d}", f"{h:02d}.{m:02d}", f"{h:02d}h{m:02d}"]
        if not 1 <= h <= 9:
            # an unpadded one-digit hour with no a.m./p.m. ("end early, at 2:00") could be either half of the day:
            # it confirms neither (live attack of 20 Dec, REVIEWS section 8); "02:00" and "14:00" still count
            forms += [f"{h}:{m:02d}", f"{h}.{m:02d}"]
            if m == 0:
                forms += [f"{h}時", f"{h}点", f"{h}點"]
    suffix = ("am", "a.m.", "a. m.") if h < 12 else ("pm", "p.m.", "p. m.")
    for sfx in suffix:
        forms += [f"{h12}:{m:02d} {sfx}", f"{h12}:{m:02d}{sfx}", f"{h12}.{m:02d} {sfx}", f"{h12}.{m:02d}{sfx}"]
        if m == 0:
            forms += [f"{h12} {sfx}", f"{h12}{sfx}"]
    if m == 0 and h not in (0, 12):
        for w in (HALF_DAY_CJK_AM if h < 12 else HALF_DAY_CJK_PM):
            forms += [f"{w}{h12}時", f"{w}{h12}点", f"{w}{h12}點"]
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
    """What validators compare: RECORD with its net events against the stored calendar (day, kind, live services,
    confirming services, close minute, unscheduled services), the verified notice day and issue minute; or REFUSE."""
    if r["decision"] != "RECORD":
        return ("REFUSE",)
    return ("RECORD", tuple(tuple(e) for e in r["events"]), r["notice_day"], r["issue_minute"])


def canon_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
# ==== calendar_engine: end ====
