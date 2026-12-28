# Claims to experiments

| Paper element | Source | Produced by |
|---|---|---|
| Table 1, data counts | `results/describe.json` | `describe.py` |
| Parser agreement with bashlex | printed output | `tests/diff_bashlex.py` |
| Exact miner vs exhaustive search; greedy misses | printed output | `tests/test_miner.py` |
| Main policy table | `results/table_main.tex`, `summary.json` -> `policies` | `analyze.py` |
| Fixed comparisons C1-C6 and D1, with readings | `results/table_primary.tex`, `summary.json` -> `primary` | `analyze.py` |
| Support, depth, greedy, program-level split, top-k | `results/table_ablation.tex` | `analyze.py` |
| Requests with a built-in read-only list | `results/table_builtin.tex` | `analyze.py` |
| Frontier, composition and learning-curve figures | `../figures/*.pdf` | `analyze.py` |
| Post hoc comparisons X1-X5, N1-N5 (marked as such in the text) | `summary.json` -> `primary` | `analyze.py` |
| Lists from small logs and higher thresholds | `results/table_logs.tex` | `analyze.py` |
| Lists containing `python *`, `sudo *` or `timeout *`; the ten commonest words | `summary.json` -> `list_cells`, `top10` | `analyze.py` |
| Accuracy of the agent-written label | printed output | `tests/check_provenance.py` |
| Independent re-scoring of three cells | printed output | `tests/check_scores.py` |
| Strict list added to the Crush list; tools that load modules; `export`; remaining misspellings | printed output | `tests/check_strict.py` |
| Numbers quoted in the text | `results/macros.tex` | `analyze.py` |
| Runs with misspelled programs kept | `summary.json` -> `typos_kept` | `allowmine/keep_typos.py`, then the grid |
