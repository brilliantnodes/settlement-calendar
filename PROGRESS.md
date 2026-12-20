# Progress (UTC; times from git log, corrected after the final audit)

- 13:45 start; Studio probes of real official hosts (examples/fetch-probe-r2.json, 13:47-13:50).
- 13:51 DESIGN.md and eval/TAXONOMY.md v1 committed (211a92de) for the design review and the blind author.
- 14:03 TAXONOMY v2 (e300dfe0); 14:06 review-fix rewrite, with the blind corpus swept into the same commit (d3072a3c; see REVIEWS.md).
- 14:08 labels frozen and hashed (9f1ab912); 14:10 real-notice set registered (fc894af0).
- 14:22-14:25 E3 run e1 (committed 14:27, 338079b7); 14:39 one-line prompt change (219d184b); 14:44 E3 run e2 (ad4dbd3a); 14:50 mutation 121/121 (0a851571).
- After the final audit: issue-key ordering and the other fixes (REVIEWS.md section 4); E3 run e3 on the final contract; mutation re-run.
- 21:16 UTC first push to GitHub; Pages enabled. 21:21-21:48 gallery (both arms); 21:52 story s2; 21:55 try contract v1.
- 22:43 demonstration d1 found the local-day bug (REVIEWS section 6); fixed, try contract v2, demonstration d2.
- 18 Dec 2026: strict review of the code checks found that a time on a 12-hour clock ("1:00 p.m.") confirmed the other half of
  the day; fixed (contract a3b7cb2b), 54 new tests (566), mutation 146/146, try contract v3 (13:11) with its run and check,
  results page rebuilt and run in a browser on it (REVIEWS section 7).
- 20 Dec 2026: live attack on the try contract (19 pre-registered trick notices): 1 wrong, a bare "2:00" stored as 02:00;
  fixed (contract 97721328), 33 new tests (599), mutation 150/150, try contract v4 (16:08 UTC) with its run and check, re-check
  of 5 notices on v4 with 0 wrong, page rebuilt on v4 (REVIEWS section 8).
