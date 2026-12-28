# Companion: Learning What to Allow

Code, plan and results for *Learning What to Allow: Mining Shell Allow-Lists for Coding-Agent Harnesses from
Execution Logs* (Avula). Code is MIT-licensed and data CC BY 4.0 (see `LICENSE`), except `allowmine/lists.py`,
which derives from four other projects and keeps their licenses (see `THIRD_PARTY.md`).

Source: <https://github.com/thejesh23/shell-allowlist-mining-companion>.

| Path | What it is |
|---|---|
| `ANALYSIS_PLAN.md` | comparisons and readings, committed before any policy was scored on unseen data; later changes are listed at its end |
| `data/SOURCES.md` | where to download the raw inputs, with revisions and checksums |
| `allowmine/extract.py` | agent runs -> shell lines, replies, and what each line runs |
| `allowmine/shellcmd.py` | splits a line into simple commands, or refuses it |
| `allowmine/probes.py` | abuse examples from GTFOBins, and the 41 declared ones |
| `allowmine/index.py`, `miner.py` | prefix tree, exact miner, greedy miner, rules with exceptions, fixed-depth rules |
| `allowmine/lists.py` | ports of the Codex, Qwen Code, Crush and Roo Code lists, with source commits |
| `allowmine/study.py` | the grid: 10 repeats x 5 folds x 2 example halves x 2 collections; resumable |
| `analyze.py` | bootstrap intervals, readings, tables, figures and the numbers quoted in the text |
| `describe.py` | the counts in the paper's data table |
| `tests/` | parser cases, comparison with `bashlex`, miner against exhaustive search, ported lists; `check_provenance.py` checks which lines are counted as agent-written code against absolute paths; `check_scores.py` re-scores three finished cells without the index or the vectorised scoring; `check_strict.py` examines the stored strict lists (gain over the Crush list, tools that load project modules, `export`) |
| `pilot/` | the earlier pilot on one file of the first collection |
| `results/` | outputs of `analyze.py` and `describe.py` |
| `THIRD_PARTY.md`, `licenses/` | sources and licenses of the ported lists |

## Tests

Need only `numpy` and `scipy`; each takes seconds.

```
python3 tests/test_shellcmd.py
python3 tests/test_miner.py
python3 tests/test_lists.py
```

## Full study

Install `requirements.txt` (Python 3.12), download the inputs as `data/SOURCES.md` says, then run `run_all.sh` with the
raw folder and a work folder. It extracts the logs, builds the indexes and runs the grid; no model inference and no GPU. Then run
`analyze.py` on the output folders, and optionally `tests/check_scores.py <derived> <gtfobins> <out>` to re-score three cells independently. `studio_wait_and_run.sh` is the launcher we used on a shared machine.
