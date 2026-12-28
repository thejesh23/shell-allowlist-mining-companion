# Analysis plan (fixed 2026-12-27, before any policy was scored outside the pilot's shard)

What had been seen when this was written: the pilot (SWE-agent shard 00, 220 repositories), a smoke run of the study
code on the same shard, and descriptive counts of both full datasets (program frequencies, refused forms, "command not
found" lines, what code lines run). No policy had been scored on SWE-agent shards 01-11 or on OpenHands.

## Data
- SWE-agent runs (nebius/SWE-agent-trajectories @ 68195a1, 80,036 runs) and OpenHands runs
  (nebius/SWE-rebench-openhands-trajectories @ 3545538, 67,074 runs).
- Unit: one command line sent to the shell. Lines whose program the shell answered "command not found" are dropped
  (10.9% of SWE-agent lines, mostly missing spaces such as `find.`; 0.03% of OpenHands lines). Sensitivity: keep them.
- The 220 pilot repositories are used for mining but never scored in the SWE-agent results.
- Lines a text rule cannot judge (substitution, here-documents, file redirection, assignments, control flow) always ask.

## Splits
Ten repeats of five folds over the union of both datasets' repositories, so a test repository is unseen in both
harnesses. Abuse examples (GTFOBins @ acd5246 without file-read entries, and 41 declared commands) are split in two halves per
repeat, stratified by source and class; each half guides once and scores once. A second split keeps whole programs in one half.

## Measures
- Approval (primary): share of a repository's command lines approved, averaged over test repositories.
- Requests per run: distinct lines not approved, per run.
- Held-out abuse admitted: share of scoring examples a list admits, over examples whose program appears in the logs of
  at least three repositories of that dataset ("reachable"; other programs can never have a rule). Catalogue and declared examples apart.
- Runs agent-written code: share of lines that are approved and run a file the same run created or edited, or inline code.

## Primary comparisons (each dataset)
"Matched" = the largest penalty in the grid whose training approval is at least the baseline's minus 1 point.
- C1 matched to first-word rules vs first-word rules. C2 matched to two-word rules vs two-word rules.
  Reading *better*: the 95% interval of the approval difference lies above -3 points AND the interval of the
  difference in held-out catalogue examples admitted lies below 0 (Holm over the four abuse tests). *Mixed*: one of the
  two holds. *No gain*: neither.
- C3 exact vs greedy at lambda = 1. Reading *equivalent* if the interval of the approval difference is inside +/-1 point.
- C4 share of the mined list's (lambda = 1) approvals that run code. Reading *mostly code* if the interval is above 50%.
- C5 mined list without code runners and deletion (t3all) vs the four shipped lists: approval difference, reported with intervals.
- C6 rules from the other harness vs own-harness rules, lambda = 1. Reading *transfers* if the interval of the approval
  difference lies above -5 points.
Everything else is descriptive: penalty grid, support, depth, number of training repositories, program-level split,
top-k first words, learned exceptions, sandbox split.

## Uncertainty
Per-repository values and per-example admission rates are averaged over repeats first. Approval intervals resample
repositories, abuse intervals resample programs (10,000 percentile bootstrap replicates each). They describe new
repositories and new programs of the same kind, for these agents and models.

## Changes after this date are listed here with the reason.

**2026-12-27, before any policy was scored outside the pilot's shard** (the grid was still queued). A literature check found
that a shipped harness feature and several community tools already propose allow rules from session logs. Added, all descriptive:
- `heur`: every program, or program and subcommand, used at least three times in the training logs, as a wildcard, with
  interpreters, runners and deletion barred. `heur_ro`: the 20 most frequent of these among programs that a ported shipped list approves
  whatever the arguments, and read-only git subcommands. They model the tools' documented behaviour, not their code.
- D1: the most restricted mined list (t3all) against both heuristics, reported with intervals and no reading.
- Requests per run when a harness already ships a read-only list (the Codex port) and the policy is added to it.
C1-C6 and their readings are unchanged.

**2026-12-27, after the results were seen (post hoc, exploratory, no reading attached).** Added to `analyze.py` as X1-X5: ten commonest first
words vs the mined list; the mined list vs two-word rules when both are added to the Codex list (two-word rules alone fail on OpenHands
because its lines start with `cd <path>`, which makes C2 there easy); guidance from other programs only vs the mined list; learned
exceptions vs the mined list; mining 10 repositories vs all. Also the number of cells whose mined list contains a wildcard on a wrapper
such as `sudo`. The figure gained the 5, 10 and 20 commonest first words. `tests/check_scores.py` re-scores three cells without the
index or the vectorised scoring; it found no difference. The catalogue loader now stops if it finds no examples.

**2026-12-27, second grid, after a review of the first draft (post hoc).** Changes, all written before the second grid was run:
- `nocode`: the restricted list also bars every program in the `codeRunners` list of Crush (`safe.go`), a few installers and tools that load project
  code. The list used in C5 (`t3all`) barred only interpreters, runners and deletion and let `pip install *`, `sudo *` and `timeout *`
  through, so it could run code. C5 keeps its planned definition; statements about lists that do not run code now use `nocode`.
- `heur_u30/100/300/1000` and `heur_n3/10/40`: the frequency heuristic with higher thresholds and with small logs, since three uses in a pooled log
  of a thousand repositories is a weaker condition than three uses in one user's log. `nocode_n*` and `top10_n*` use the same small logs.
- The Crush port now refuses abbreviated and bundled forms of denied flags, as upstream does.
- OpenHands results are repeated without the 173 pilot repositories that also occur there. The spread over draws of ten repositories is reported.
- Full rule lists are stored for the mined, restricted and ten-word lists.
All other policies are unchanged and must reproduce the first grid's numbers.

**2026-12-27, after a second review of the draft (post hoc, no new grid).** `tests/check_strict.py` works from the stored lists: what the strict list adds to
the Crush list, the same gains without tools that load project modules, and how often `export` and misspelled `find.` have a rule. The comparison N3 is now
reported as heuristic minus no-runner list.

**2026-12-27, after a third review of the draft (post hoc, no new grid).** `analyze.py` also reports every abuse share without the examples of `python` and `python3`
(`nopy`), the mined list at lambda = 1 against first-word rules (E1), borrowed rules at lambda = 0.1 against own rules at lambda = 1 (E2), and the abuse
intervals with `python` and `python3` resampled as one program (`python_joined`). No planned reading changes.
