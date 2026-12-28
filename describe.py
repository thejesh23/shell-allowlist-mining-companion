"""Descriptive counts of the two datasets (no policy is scored). usage: python describe.py <derived dir> <gtfobins dir> <dest>"""
import gzip, json, sys
from collections import Counter
import numpy as np
from allowmine import probes
D = {}
for ds in ("sweagent", "openhands"):
    z = np.load(sys.argv[1] + "/%s.npz" % ds); L = [json.loads(x.decode("utf-8", "surrogatepass")) for x in gzip.open(sys.argv[1] + "/%s_lines.jsonl.gz" % ds, "rb")]
    n = np.bincount(z["line"], minlength=len(L)); why, prog = Counter(), Counter()
    for x, k in zip(L, n.tolist()):
        if isinstance(x, str): why[x] += k
    keep = ~z["notfound"]; m = np.bincount(z["line"][keep], minlength=len(L)); sizes = 0
    for x, k in zip(L, m.tolist()):
        if not isinstance(x, str):
            sizes += k * len(x)
            for c in x: prog[c[0]] += k
    N = len(z["line"]); T = sum(prog.values()); judged = int(m.sum()) - sum(int(k) for x, k in zip(L, m.tolist()) if isinstance(x, str))
    D[ds] = dict(runs=len(z["run_repo"]), repos=len(z["repos"]), lines=N, notfound=int(z["notfound"].sum()), notfound_pct=100 * float(z["notfound"].mean()),
                 kept=int(keep.sum()), refused_pct=100 * (int(keep.sum()) - judged) / int(keep.sum()), refused_before_drop={k: 100 * v / N for k, v in why.most_common()}, simple_per_line=sizes / judged,
                 kind_pct=(100 * np.bincount(z["kind"][keep], minlength=5) / keep.sum()).tolist(), programs=[(k, 100 * v / T) for k, v in prog.most_common(15)],
                 models=dict(zip(z["models"].tolist(), np.bincount(z["run_model"]).tolist())), names=[r.lower() for r in z["repos"].tolist()])
D["shared_repos"] = len(set(D["sweagent"].pop("names")) & set(D["openhands"].pop("names")))
P, st = probes.load(sys.argv[2]); D["examples"] = dict(st, total=len(P), by=dict(Counter("%s/%s" % p[:2] for p in P)), catalogue_programs=len({p[2] for p in P if p[0] == "catalogue"}))
json.dump(D, open(sys.argv[3] + "/describe.json", "w"), indent=1)
