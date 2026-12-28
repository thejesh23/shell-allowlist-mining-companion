"""Follow-up checks on the strict list, from the lists stored by the study (no mining is repeated).
usage: python tests/check_strict.py <derived dir> <study out dir> [pilot_repos.txt]
Prints (1) what the strict list adds to the Codex and Crush lists over the ten cells of the first repeat, which together score every
repository twice, with and without tools that can load project modules; (2) in how many of all cells such tools, `export` and `find.` have a
rule; (3) the share of command lines that export a variable deciding which code runs, and of misspelled lines that remain in the logs."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from allowmine import lists
from allowmine.study import Data

LOADERS = {"flask", "mkdocs", "mypy", "sqlfluff", "pydoc"}
SEARCH = ("PATH=", "PYTHONPATH=", "LD_")
derived, out = sys.argv[1:3]
cells = lambda ds: [(r, f, h) for r in range(10) for f in range(5) for h in range(2)]
load = lambda ds, c: np.load(os.path.join(out, "cells", "%s_%d_%d_%d.npz" % ((ds,) + c)))
for ds in ("sweagent", "openhands"):
    d = Data(derived, ds)
    name = {" ".join(n).replace("\0", "="): n for n in d.tree.nodes}
    port = {n: np.fromiter((lists.PORTS[n](c) for c in d.simple), bool, len(d.simple)) for n in ("codex", "crush")}
    gain = {k: [] for k in ("codex", "crush", "codex, no loaders", "crush, no loaders")}
    for c in [(0, f, h) for f in range(5) for h in range(2)]:
        z = load(ds, c); test = z["test"]; info = json.loads(str(z["info"])); R = [name[x] for x in info["lists"]["nocode"]]
        got = d.measure(d.ok_simple(R), test)[0]; ref = z["res"][z["names"].tolist().index("nocode")][0]
        assert np.abs(got - ref).max() < 1e-5, "the stored list does not reproduce the stored score"
        for b, ok in port.items():
            base = d.measure(ok, test)[0]
            for tag, rules in (("", R), (", no loaders", [r for r in R if r[0] not in LOADERS])):
                gain[b + tag].append((test, d.measure(ok | d.ok_simple(rules), test)[0] - base))
    pilot = set(open(sys.argv[3]).read().split()) if len(sys.argv) > 3 and ds == "sweagent" else set()
    keep = np.array([r not in pilot for r in d.repos])
    for k, v in gain.items():
        t = np.concatenate([a for a, _ in v]); g = np.concatenate([b for _, b in v]); print("%s: strict list added to %s: %+.2f points" % (ds, k, 100 * g[keep[t]].mean()))
    L = [json.loads(str(load(ds, c)["info"]))["lists"] for c in cells(ds)]
    heads = [{x.split(" ")[0].split("=")[0] for x in l["nocode"]} for l in L]
    print(ds, "strict lists with flask or mkdocs: %d, with any module loader: %d, of %d" % (sum(bool(h & {"flask", "mkdocs"}) for h in heads), sum(bool(h & LOADERS) for h in heads), len(L)))
    print(ds, "lists with a rule on export: strict %d, mined %d; mined lists with a rule on find.: %d" % (sum("export" in l["nocode"] for l in L), sum("export" in l["mined_1"] for l in L), sum("find." in l["mined_1"] for l in L)))
    ex = np.array([c[0] == "export" and any(t.startswith(SEARCH) for t in c[1:]) for c in d.simple] + [False])
    ty = np.array([c[0].endswith("find.") or c[0] in ("cd..", "cd../") for c in d.simple] + [False])
    for lab, m in (("export of PATH, PYTHONPATH or LD_*", ex), ("misspelled find. and cd..", ty)):
        hit = np.add.reduceat(np.r_[m[:-1][d.flat], 0].astype(int), np.minimum(d.start[:-1], len(d.flat))) * (d.size > 0) > 0
        print(ds, "%s: %.2f%% of lines" % (lab, 100 * d.e_n[hit[d.e_line]].sum() / d.e_n.sum()))
