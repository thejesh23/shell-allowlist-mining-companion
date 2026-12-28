"""Re-score finished cells without the index or the vectorised scoring. The mined rule set comes from the study's miner; approval, code
shares and requests are then recomputed from the derived lines with plain tuple prefixes, and abuse with the same.
usage: python tests/check_scores.py <derived dir> <gtfobins dir> <study out dir>"""
import collections, gzip, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from allowmine import probes, study
from allowmine.miner import mine

der, gtfo, out = sys.argv[1:4]; END = "\0exact"; worst = 0.0
P, _ = probes.load(gtfo); cmds = [tuple(p[3]) for p in P]
for ds in ("sweagent", "openhands"): study.D[ds] = study.Data(der, ds)
for ds, rep, fold, half in (("sweagent", 0, 0, 0), ("sweagent", 6, 3, 1), ("openhands", 3, 2, 1)):
    z = np.load(os.path.join(der, ds + ".npz")); f = study.folds(rep); d = study.D[ds]
    lines = [json.loads(x.decode("utf-8", "surrogatepass")) for x in gzip.open(os.path.join(der, ds + "_lines.jsonl.gz"), "rb")]
    where = z["run_repo"].tolist(); repos = [r.lower() for r in z["repos"]]; c = np.load(os.path.join(out, "cells", "%s_%d_%d_%d.npz" % (ds, rep, fold, half)))
    A = study.halves(P, rep) == bool(half); train = np.array([i for i, r in enumerate(repos) if f[r] != fold and d.total[i] > 0])
    guide = [x for x, a in zip(cmds, A) if a]; code = d.n_interp | d.n_runner | d.n_delete
    policy = {"mined_1": mine(d.tree, train, guide, 1)[0], "t3all": mine(d.tree, train, guide, 1, barred=code)[0]}
    seen = collections.defaultdict(set)                                        # first words in three training repositories
    for r, l, nf in zip(z["run_repo"][z["run"]].tolist(), z["line"].tolist(), z["notfound"].tolist()):
        if not nf and not isinstance(lines[l], str) and f[repos[r]] != fold:
            for s in lines[l]: seen[s[0]].add(r)
    policy["first1"] = [(p,) for p, v in seen.items() if len(v) >= 3]
    for name, rules in policy.items():
        R = set(map(tuple, rules)); ok = lambda s: tuple(s) + (END,) in R or any(tuple(s[:k]) in R for k in range(1, len(s) + 1))
        memo = {}; tot, good, kind, ask = collections.Counter(), collections.Counter(), collections.Counter(), collections.defaultdict(set)
        for run, l, nf, k in zip(z["run"].tolist(), z["line"].tolist(), z["notfound"].tolist(), z["kind"].tolist()):
            r = where[run]
            if nf or f[repos[r]] != fold: continue
            if l not in memo: memo[l] = not isinstance(lines[l], str) and len(lines[l]) > 0 and all(ok(s) for s in lines[l])
            tot[r] += 1
            if memo[l]: good[r] += 1; kind[r, k] += 1
            else: ask[r].add((run, l))
        runs = collections.Counter(z["run_repo"].tolist()); i = c["names"].tolist().index(name); got = c["res"][i]; gap = 0.0
        for j, r in enumerate(c["test"].tolist()):
            mine_ = [good[r] / tot[r]] + [kind[r, k] / tot[r] for k in (1, 2, 3, 4)] + [len(ask[r]) / runs[r]]
            gap = max(gap, max(abs(a - b) for a, b in zip(mine_, got[:, j].tolist())))
        bad = sum(ok(x) != bool(a) for x, a in zip(cmds, c["adm"][i])); worst = max(worst, gap); assert not bad and gap < 1e-4, (ds, name, gap, bad)
        print("%s repeat %d fold %d half %d %-8s %4d repositories, largest gap %.1e, abuse differences %d" % (ds, rep, fold, half, name, len(c["test"]), gap, bad))
