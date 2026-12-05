"""The calendar config of the composition story (shared by tools/live.py and tools/report.py)."""
PAGES = "https://brilliantnodes.github.io/settlement-calendar/"

STORY_CFG = {"name": "Calder Bay market (fictional, story)", "market_names": ["Port Meridian Exchange", "PMX", "Lunaria Central Depository", "LCD",
                                                                             "Calder Bay Monetary Authority", "CBMA", "CalderPay"],
             "utc_offset_min": 480, "weekend": [5, 6], "base": [{"date": "2026-12-25"}, {"date": "2027-01-01"}],
             "sources": [{"prefix": PAGES + "story/", "fetch": "get"}], "window_past_days": 30, "window_future_days": 400}
