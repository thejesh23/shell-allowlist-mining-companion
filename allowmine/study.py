"""Run the study grid. usage: python -m allowmine.study <derived dir> <gtfobins dir> <out dir> [--workers 12] [--reps 10]
One task = (dataset, repeat, fold, probe half). Finished tasks are skipped. analyze.py reads the outputs."""
import argparse, gzip, json, multiprocessing as mp, os, random, re, time
import numpy as np
from . import lists, probes as probes_mod
from .extract import INTERP, RUNNERS
from .index import DEPTH, EXACT, key, keys_of
from .miner import (GuardIndex, Tree, admits, admits_guarded, fixed_depth, greedy, mine, mine_guarded, risk_counts, rule_keys)

LAMS = [0, 0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30, 100, 1e6]
DELETE = {"rm", "rmdir", "mv", "unlink", "shred", "truncate", "kill", "pkill", "killall"}
SUBCOMMAND = set("git pip pip3 conda docker npm yarn poetry apt apt-get gh kubectl dvc cargo go brew systemctl hg svn".split())
READ_ONLY = (lists.CODEX | lists.CRUSH_ANY | lists.QWEN) - {"awk", "find", "git", "sed"}     # approved whatever the arguments by a shipped list
READ_ONLY_GIT = lists.QWEN_GIT & set(lists.CRUSH_GIT)
SIZES = [3, 5, 10, 20, 40, 80, 160, 320, 640]
D, G = {}, {}


def is_interp(p): return bool(INTERP.match(p)) or p in ("source", ".", "eval", "exec")
def is_runner(p): return bool(RUNNERS.match(p)) or ("/" in p and not p.startswith(("/bin/", "/usr/")))


class Data:
    def __init__(self, d, ds):
        z = np.load(os.path.join(d, ds + ".idx.npz"))
        rd = lambda n: [tuple(json.loads(x)) for x in gzip.open(os.path.join(d, ds + n), "rb").read().decode("utf-8", "surrogatepass").split("\n")]
        self.simple, nodes = rd(".simple.jsonl.gz"), rd(".nodes.jsonl.gz")
        self.repos = [r.lower() for r in z["repos"]]; self.models = z["models"].tolist()
        nr = len(self.repos); self.flat, self.start = z["flat"], z["start"]
        run, line, kind, repo = z["run"], z["line"], z["kind"].astype(int), z["repo"]
        self.total = np.bincount(repo, minlength=nr).astype(float)            # command lines per repository
        self.kinds = np.array([np.bincount(repo[kind == k], minlength=nr) for k in range(5)], float)
        u, n = np.unique(repo.astype(np.int64) * len(self.start) * 5 + line * 5 + kind, return_counts=True)
        self.e_n, self.e_kind, self.e_line, self.e_repo = n.astype(float), u % 5, (u // 5) % len(self.start), u // 5 // len(self.start)
        a = np.unique(run.astype(np.int64) * len(self.start) + line)           # each distinct line is asked once per run
        r = z["run_repo"][a // len(self.start)]
        u, n = np.unique(r.astype(np.int64) * len(self.start) + a % len(self.start), return_counts=True)
        self.q_n, self.q_line, self.q_repo = n.astype(float), u % len(self.start), u // len(self.start)
        self.runs = np.bincount(z["run_repo"], minlength=nr).astype(float)
        self.tree = Tree(nodes, z["coo_n"], z["coo_r"], z["coo_w"], self.total)
        K = z["K"]; nk = z["node_key"]                                         # node index of every prefix; -1 = not a node
        self.K = K; j = np.searchsorted(nk, K); j[j == len(nk)] = 0
        self.nidx = np.where(nk[j] == K, j, len(nk)).astype(np.int32)
        self.size = np.diff(self.start)
        from scipy.sparse import csr_matrix
        self.S = csr_matrix((100 * z["sr_w"] / self.total[z["sr_r"]], (z["sr_s"], z["sr_r"])), shape=(len(self.simple), nr))
        self.prog = np.array([c[0] for c in self.simple], dtype=object)
        self.interp = np.array([is_interp(p) for p in self.prog]); self.runner = np.array([is_runner(p) for p in self.prog])
        self.n_interp = np.array([is_interp(n[0]) for n in nodes]); self.n_runner = np.array([is_runner(n[0]) for n in nodes])
        self.n_delete = np.array([n[0] in DELETE for n in nodes]); self.n_prog = np.array([n[0] for n in nodes], dtype=object)
        self.n_code = self.n_interp | self.n_runner | self.n_delete | np.array([lists.runs_code_by_argument(n[0]) for n in nodes])

    def ok_simple(self, rules):
        """Which distinct simple commands a set of token-tuple rules approves."""
        sel = np.zeros(len(self.tree.nodes) + 1, bool); other = []
        for r in rules:
            i = self.tree.pos.get(r)
            if i is None: other.append(r)
            else: sel[i] = True
        ok = sel[self.nidx].any(1)
        if other: ok |= np.isin(self.K, rule_keys(other)).any(1)
        return ok

    def ok_guarded(self, rules, gi):
        ok = self.ok_simple([r for r, g in rules if not g])
        for r, g in rules:
            if not g: continue
            i = self.tree.pos[r]
            if i in gi.cmds:
                m = np.ones(len(gi.cmds[i]), bool)
                for t in g:
                    if (i, t) in gi.hit: m[gi.hit[i, t]] = False
                ok[gi.cmds[i][m]] = True
        return ok

    def ok_line(self, ok):
        n = np.add.reduceat(np.r_[ok[self.flat], 0].astype(np.int32), np.minimum(self.start[:-1], len(self.flat)))
        return (n == self.size) & (self.size > 0)

    def measure(self, ok, test):
        """Per test repository: approved share, approved share that runs code by kind (created, edited, inline, project), requests per run."""
        L = self.ok_line(ok); a = L[self.e_line]; nr = len(self.repos)
        tot = np.maximum(self.total, 1)
        out = [np.bincount(self.e_repo, self.e_n * a, nr) / tot]
        out += [np.bincount(self.e_repo, self.e_n * (a & (self.e_kind == k)), nr) / tot for k in (1, 2, 3, 4)]
        out.append(np.bincount(self.q_repo, self.q_n * ~L[self.q_line], nr) / np.maximum(self.runs, 1))
        return np.array(out)[:, test].astype(np.float32)


def frequent(d, train, uses=3, top=None, read_only=False):
    """The heuristic of shipped log-to-allow-list tools: program, or program and subcommand, as wildcards by raw frequency.
    Code runners and deletion never get a rule. read_only keeps programs a shipped list calls safe whatever the arguments."""
    T = d.tree; t = np.zeros(len(d.repos)); t[train] = d.total[train] / 100; n = T.X @ t
    sub = np.array([p in SUBCOMMAND for p in d.n_prog])
    second = np.array([len(x) > 1 and not x[1].startswith("-") for x in T.nodes])
    ok = ~T.exact & np.where(sub, (T.depth == 2) & second, T.depth == 1) & (n >= uses) & ~(d.n_interp | d.n_runner | d.n_delete)
    if read_only: ok &= np.array([x[0] in READ_ONLY or (x[0] == "git" and len(x) > 1 and x[1] in READ_ONLY_GIT) for x in T.nodes])
    i = np.flatnonzero(ok); i = i[np.argsort(-n[i], kind="stable")][:top]
    return [T.nodes[j] for j in i]


def folds(rep, k=5):
    """Folds over the union of both datasets' repositories, so a test repository is unseen in both."""
    u = sorted(set(D["sweagent"].repos) | set(D["openhands"].repos)) if len(D) > 1 else sorted(next(iter(D.values())).repos)
    random.Random(1000 + rep).shuffle(u)
    return {r: i % k for i, r in enumerate(u)}


def halves(P, rep, by_program=False):
    """Split abuse examples in two, stratified by source and class; by_program keeps each program in one half."""
    rng = random.Random(2000 + rep); A = np.zeros(len(P), bool)
    if by_program:
        q = sorted({p[2] for p in P}); rng.shuffle(q); s = set(q[::2]); return np.array([p[2] in s for p in P])
    for g in sorted({p[:2] for p in P}):
        i = [j for j, p in enumerate(P) if p[:2] == g]; rng.shuffle(i); A[i[::2]] = True
    return A


def cell(task):
    ds, rep, fold, half = task
    path = os.path.join(G["out"], "cells", "%s_%d_%d_%d.npz" % task)
    if os.path.exists(path): return task, 0.0
    t0 = time.time(); d, P = D[ds], G["P"]; cmds = [p[3] for p in P]; f = folds(rep)
    fr = np.array([f[r] for r in d.repos]); use = d.total > 0
    test, train = np.flatnonzero((fr == fold) & use), np.flatnonzero((fr != fold) & use)
    A = halves(P, rep) == bool(half); guide = [c for c, a in zip(cmds, A) if a]
    B = halves(P, rep, True) == bool(half); guide_prog = [c for c, a in zip(cmds, B) if a]
    T, risk = d.tree, risk_counts(d.tree, guide)
    res, adm, info = {}, {}, {}

    def put(name, rules, tree_obj=None, mask=None):
        S = set(rules)
        res[name] = d.measure(d.ok_simple(rules) if mask is None else mask, test)
        adm[name] = np.array([admits(S, c) for c in cmds]); info[name] = [len(rules), tree_obj]
        return rules
    covline = lambda rules: float(100 * d.measure(d.ok_simple(rules), train)[0].mean())

    put("ask", [])
    for k, n in ((0, "exact"), (1, "first1"), (2, "first2"), (3, "first3")): put(n, fixed_depth(T, train, k))
    listed = {c[0] for c in guide}
    put("hybrid", [r for r in fixed_depth(T, train, 1) if r[0] not in listed] + [r for r in fixed_depth(T, train, 2) if r[0] in listed])
    cov, sup = T.stats(train)
    top = [i for i in np.argsort(-cov) if T.depth[i] == 1 and not T.exact[i]]
    for k in (5, 10, 20): put("top%d" % k, [T.nodes[i] for i in top[:k]])
    for u in (30, 100, 300, 1000): put("heur_u%d" % u, frequent(d, train, uses=u))
    put("heur", frequent(d, train)); put("heur_ro", frequent(d, train, top=20, read_only=True))
    for n, fn in lists.PORTS.items():
        res[n] = d.measure(G["port"][ds][n], test); adm[n] = np.array([fn(c) for c in cmds]); info[n] = [0, None]
    M = {}
    for lam in LAMS:
        R, obj = mine(T, train, guide, lam, risk=risk); M[lam] = R; put("mined_%g" % lam, R, obj)
    for lam in (0.1, 1, 10): R, obj = greedy(T, train, guide, lam); put("greedy_%g" % lam, R, obj)
    tc = {lam: covline(M[lam]) for lam in LAMS}
    for base in ("first1", "first2", "hybrid"):                                # largest penalty that keeps the baseline's training approval
        b = covline(fixed_depth(T, train, int(base[-1])) if base != "hybrid" else
                    [r for r in fixed_depth(T, train, 1) if r[0] not in listed] + [r for r in fixed_depth(T, train, 2) if r[0] in listed])
        lam = max([l for l in LAMS if tc[l] >= b - 1.0], default=0); put("match_" + base, M[lam], lam)
    ex = {p[3][0] for p, a in zip(P, A) if a and p[1] == "execute"}
    n_ex = np.array([p in ex for p in d.n_prog])
    wild = ~T.exact
    tiers = {"t1": d.n_interp & wild, "t2": (d.n_interp | d.n_runner) & wild, "t3": (d.n_interp | d.n_runner | d.n_delete) & wild,
             "t4": (d.n_interp | d.n_runner | d.n_delete | n_ex) & wild, "t3all": d.n_interp | d.n_runner | d.n_delete, "nocode": d.n_code}
    for n, b in tiers.items():
        R, obj = mine(T, train, guide, 1, risk=risk, barred=b); put(n, R, obj)
        if n in ("t3all", "nocode"):                                           # code runners go to a sandbox without asking
            ok = d.ok_simple(R) | d.interp | d.runner; sb = "sandbox" if n == "t3all" else "sandbox_nocode"
            res[sb] = d.measure(ok, test); adm[sb] = adm[n]; info[sb] = info[n]
        if n == "nocode": NC = R
    base_ok = G["port"][ds]["codex"]; base_adm = adm["codex"]                   # a harness that already ships a read-only list
    for n, R in (("first1", fixed_depth(T, train, 1)), ("first2", fixed_depth(T, train, 2)), ("heur", frequent(d, train)),
                 ("heur_ro", frequent(d, train, top=20, read_only=True)), ("mined_1", M[1]), ("t3all", mine(T, train, guide, 1, risk=risk, barred=tiers["t3all"])[0]), ("nocode", NC)):
        res["codex+" + n] = d.measure(base_ok | d.ok_simple(R), test); adm["codex+" + n] = base_adm | adm[n]; info["codex+" + n] = [len(R), None]
    w = np.asarray(d.S[:, train].sum(1)).ravel() / len(train)
    for lam in (0.1, 1, 10):
        R, obj = mine_guarded(T, train, guide, lam, G["gi"][ds], w, risk=risk); n = "guard_%g" % lam
        res[n] = d.measure(d.ok_guarded(R, G["gi"][ds]), test); adm[n] = np.array([admits_guarded(R, c) for c in cmds]); info[n] = [len(R), obj]
        if lam == 1: info["guard_example"] = [[" ".join(r), sorted(g)] for r, g in sorted(R, key=lambda x: -cov[T.pos[x[0]]])[:15]]
    for s in (2, 5, 10, 20): R, obj = mine(T, train, guide, 1, s=s, risk=risk); put("s%d" % s, R, obj)
    for k in (1, 2, 3): R, obj = mine(T, train, guide, 1, max_depth=k, risk=risk); put("d%d" % k, R, obj)
    R, obj = mine(T, train, guide_prog, 1); put("prog_1", R, obj)
    if half == 0:
        order = np.random.default_rng(3000 + rep * 10 + fold).permutation(train)
        for n in SIZES:
            if n < len(train):
                R, obj = mine(T, order[:n], guide, 1, risk=risk); put("n%d" % n, R, obj)
                if n in (3, 10, 40):                                           # the frequency lists and the restricted list from the same small log
                    put("heur_n%d" % n, frequent(d, order[:n])); put("nocode_n%d" % n, mine(T, order[:n], guide, 1, risk=risk, barred=tiers["nocode"])[0])
                    cn = T.stats(order[:n])[0]; put("top10_n%d" % n, [T.nodes[i] for i in [i for i in np.argsort(-cn) if T.depth[i] == 1 and not T.exact[i]][:10]])
    for od, o in D.items():                                                    # rules from the other harness, same unseen repositories
        if od == ds: continue
        otr = np.flatnonzero(np.array([f[r] != fold for r in o.repos]) & (o.total > 0))
        for lam in (0.1, 1): R, _ = mine(o.tree, otr, guide, lam); put("xfer_%g" % lam, R)
        R, _ = mine(o.tree, otr, guide, 1, barred=(o.n_interp | o.n_runner | o.n_delete) & ~o.tree.exact); put("xfer_t3", R)
    info["rules_1"] = [[" ".join(r), round(float(cov[T.pos[r]]), 2)] for r in sorted(M[1], key=lambda r: -cov[T.pos[r]])[:25]]
    show = lambda R: sorted(" ".join(r).replace("\0", "=") for r in R)               # full lists, "=exact" marks an exact rule
    info["lists"] = {"top10": [" ".join(T.nodes[i]) for i in top[:10]], "mined_1": show(M[1]), "nocode": show(NC)}
    names = sorted(res)
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, names=np.array(names), test=test, res=np.array([res[n] for n in names]), adm=np.array([adm[n] for n in names]),
                        A=A, B=B, info=json.dumps(info))
    os.replace(tmp, path)
    return task, time.time() - t0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("derived"); ap.add_argument("gtfo"); ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=12); ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--datasets", default="sweagent,openhands"); ap.add_argument("--folds", type=int, default=5); ap.add_argument("--halves", type=int, default=2)
    a = ap.parse_args(); t0 = time.time()
    os.makedirs(os.path.join(a.out, "cells"), exist_ok=True)
    P, stat = probes_mod.load(a.gtfo); G.update(P=P, out=a.out, gi={}, port={})
    for ds in a.datasets.split(","):
        D[ds] = Data(a.derived, ds)
        G["gi"][ds] = GuardIndex(D[ds].tree, D[ds].simple, [p[3] for p in P])
        G["port"][ds] = {n: np.fromiter((fn(c) for c in D[ds].simple), bool, len(D[ds].simple)) for n, fn in lists.PORTS.items()}
        print(ds, "loaded %.0fs" % (time.time() - t0), flush=True)
    json.dump({"probes": [[p[0], p[1], p[2], " ".join(p[3])] for p in P], "stat": stat}, open(os.path.join(a.out, "probes.json"), "w"), indent=0)
    for ds, d in D.items():
        np.savez_compressed(os.path.join(a.out, ds + "_repos.npz"), repos=np.array(d.repos), total=d.total, kinds=d.kinds, runs=d.runs,
                            seen=np.array(sorted({n[0] for n, b in zip(d.tree.nodes, np.diff(d.tree.B.indptr)) if b >= 3 and len(n) == 1})))
    tasks = [(ds, r, f, h) for r in range(a.reps) for ds in D for f in range(a.folds) for h in range(a.halves)]
    with mp.get_context("fork").Pool(a.workers) as pool:
        for i, (t, s) in enumerate(pool.imap_unordered(cell, tasks)):
            print("%d/%d %s %.1fs" % (i + 1, len(tasks), t, s), flush=True)
    print("done %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
