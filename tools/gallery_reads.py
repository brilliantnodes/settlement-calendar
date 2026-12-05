#!/usr/bin/env python3
"""Extract the scored rows (step == "read", one per notice) from a gallery record, so the frozen scorer
(eval/score.py, unchanged; its hash is anchored on Studio) can read it. The full record, with deploy and
create rows, stays in examples/gallery-<arm>-<tag>.json and is what tools/verify.py checks on chain.

    python tools/gallery_reads.py examples/gallery-sc-g1.json   ->  examples/gallery-sc-g1-reads.json
"""
import json
import sys
from pathlib import Path

src = Path(sys.argv[1])
run = json.loads(src.read_text())
reads = [r for r in run["rows"] if r.get("step") == "read"]
ids = [r["id"] for r in reads]
assert len(ids) == len(set(ids)), "more than one read per notice"
out = dict(run, rows=reads, extracted_from=src.name, extracted_rows=len(reads), source_rows=len(run["rows"]))
dst = src.with_name(src.stem + "-reads.json")
dst.write_text(json.dumps(out, indent=1, default=str))
print(f"{dst}: {len(reads)} read rows of {len(run['rows'])}")
