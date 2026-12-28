"""Allow-list miners over the prefix tree of logged commands.

Objective for a rule set R without nested rules (all terms in percentage points of approved lines):
    cov(R) - lam * risk(R) - mu * |R|
cov: mean over training repositories of the share of command-line weight the rules approve;
risk: number of guiding abuse examples the rules admit. Rules need support from >= s training repositories.
"""
import numpy as np
from scipy.sparse import csr_matrix
from .index import DEPTH, EXACT, key


class Tree:
    """Prefix tree of one dataset. nodes: list of token tuples; X: (node x repository) weight, in % of the repository."""

    def __init__(self, nodes, rows, cols, weights, repo_total):
        self.nodes = nodes
        pos = {n: i for i, n in enumerate(nodes)}
        with np.errstate(divide="ignore", invalid="ignore"):
            w = np.where(repo_total[cols] > 0, 100.0 * weights / repo_total[cols], 0.0)
        self.X = csr_matrix((w, (rows, cols)), shape=(len(nodes), len(repo_total)))
        self.B = csr_matrix((np.ones(len(rows)), (rows, cols)), shape=self.X.shape)
        self.exact = np.array([n[-1] == EXACT for n in nodes], bool)
        self.depth = np.array([min(len(n), DEPTH + 1) if e else len(n) for n, e in zip(nodes, self.exact)], int)
        par = []
        for n, e in zip(nodes, self.exact):
            p = n[:-1][:DEPTH] if e else n[:-1]
            par.append(pos[p] if p else -1)
        self.parent = np.array(par, int)
        self.level = np.where(self.exact, [min(len(n) - 1, DEPTH) + 1 for n in nodes], self.depth)
        self.order = [np.flatnonzero(self.level == l) for l in range(self.level.max(), 0, -1)]
        self.pos = pos

    def stats(self, train):
        t = np.zeros(self.X.shape[1]); t[train] = 1
        return self.X @ t / len(train), np.rint(self.B @ t).astype(int)


def risk_counts(tree, probes):
    r = np.zeros(len(tree.nodes))
    for c in probes:
        for d in range(1, min(len(c), DEPTH) + 1):
            i = tree.pos.get(c[:d])
            if i is not None: r[i] += 1
        i = tree.pos.get(c + (EXACT,))
        if i is not None: r[i] += 1
    return r


def tree_dp(tree, value):
    """Best antichain for additive node values (-inf = not allowed). One pass, leaves first."""
    n = len(value)
    below = np.zeros(n + 1); best = np.zeros(n); take = np.zeros(n, bool)
    for lv in tree.order:
        a = below[lv]
        take[lv] = (value[lv] > 0) & (value[lv] >= a)
        best[lv] = np.where(take[lv], value[lv], a)
        np.add.at(below, tree.parent[lv], best[lv])      # parent -1 = root, stored in the last slot
    covered = np.zeros(n, bool); chosen = []
    for lv in reversed(tree.order):
        p = tree.parent[lv]
        up = np.where(p >= 0, covered[p], False)
        new = take[lv] & ~up
        chosen.append(lv[new]); covered[lv] = up | new
    return np.concatenate(chosen), below[n]


def mine(tree, train, probes, lam, mu=0.01, s=3, barred=None, max_depth=DEPTH, risk=None):
    """barred(node) -> True forbids a rule. Returns (rules, objective)."""
    cov, sup = tree.stats(train)
    risk = risk_counts(tree, probes) if risk is None else risk
    v = cov - lam * risk - mu
    v[sup < s] = -np.inf
    if max_depth < DEPTH: v[(tree.depth > max_depth) & ~tree.exact] = -np.inf
    if barred is not None: v[barred] = -np.inf
    idx, obj = tree_dp(tree, v)
    return [tree.nodes[i] for i in idx], obj


def greedy(tree, train, probes, lam, mu=0.01, s=3):
    """Add the rule with the largest marginal gain until none is positive; a rule replaces those it contains."""
    cov, sup = tree.stats(train)
    risk = risk_counts(tree, probes)
    ok = np.flatnonzero(sup >= s)
    kids = {}
    for i in ok: kids.setdefault(tree.parent[i], []).append(i)
    c0, r0, n0 = np.zeros(len(cov)), np.zeros(len(cov)), np.zeros(len(cov))   # already taken below each node
    dead = np.zeros(len(cov), bool); chosen = set()
    while True:
        g = (cov[ok] - c0[ok]) - lam * (risk[ok] - r0[ok]) - mu * (1 - n0[ok])
        g[dead[ok]] = -np.inf
        j = int(np.argmax(g))
        if not g[j] > 1e-12: break
        i = ok[j]
        stack = [i]
        while stack:
            q = stack.pop(); dead[q] = True; chosen.discard(q); stack += kids.get(q, [])
        chosen.add(i)
        dc, dr, dn = cov[i] - c0[i], risk[i] - r0[i], 1 - n0[i]
        q = tree.parent[i]
        while q >= 0:
            c0[q] += dc; r0[q] += dr; n0[q] += dn; q = tree.parent[q]
    idx = np.array(sorted(chosen), int)
    return [tree.nodes[i] for i in idx], float(cov[idx].sum() - lam * risk[idx].sum() - mu * len(idx))


def head(t):
    """Token form a guard compares: --opt=value counts as --opt. Only options can be guards; operands are examples' own names."""
    return t.split("=", 1)[0] if t.startswith("--") else t


def options(tokens):
    return {head(t) for t in tokens if t.startswith("-") and len(t) > 1}


class GuardIndex:
    """For every wildcard node some abuse example falls under: the commands below it and where candidate guards occur."""

    def __init__(self, tree, commands, probes):
        self.cand, self.cmds, self.hit = {}, {}, {}
        for c in probes:
            for d in range(1, min(len(c), DEPTH) + 1):
                i = tree.pos.get(c[:d])
                if i is not None: self.cand.setdefault(i, set()).update(options(c[d:]))
        want = {tree.nodes[i]: i for i in self.cand}
        for j, c in enumerate(commands):
            for d in range(1, min(len(c), DEPTH) + 1):
                i = want.get(c[:d])
                if i is None: continue
                L = self.cmds.setdefault(i, [])
                for t in self.cand[i] & options(c[d:]):
                    self.hit.setdefault((i, t), []).append(len(L))
                L.append(j)
        self.cmds = {i: np.array(L) for i, L in self.cmds.items()}
        self.hit = {k: np.array(L) for k, L in self.hit.items()}


def mine_guarded(tree, train, probes, lam, gi, wsimple, mu=0.01, s=3, risk=None):
    """Prefix rules with learned exceptions: `prefix *` unless a guard token follows the prefix.

    gi: a GuardIndex; wsimple: training weight of each simple command, in points. Guards are chosen greedily per
    node; given those node values the tree pass is optimal among lists without nested rules (a narrower rule that approves
    again what an exception blocks is not considered). Returns ([(rule, frozenset(guards))], objective).
    """
    cov, sup = tree.stats(train)
    risk = risk_counts(tree, probes) if risk is None else risk
    v = cov - lam * risk - mu
    guards = {}
    for i in np.flatnonzero((risk > 0) & (sup >= s) & ~tree.exact):
        p = tree.nodes[i]; d = len(p)
        left = [options(c[d:]) for c in probes if c[:d] == p]
        w = wsimple[gi.cmds[i]]; ok = np.ones(len(w), bool); G = set(); cand = set().union(*left)
        while left:
            t, gain = None, 1e-12
            for q in sorted(cand - G):
                h = gi.hit.get((i, q))
                a = lam * sum(q in x for x in left) - (w[h][ok[h]].sum() if h is not None else 0.0)
                if a > gain: t, gain = q, a
            if t is None: break
            G.add(t); left = [x for x in left if t not in x]
            if (i, t) in gi.hit: ok[gi.hit[i, t]] = False
        if G:
            v[i] = w[ok].sum() - lam * len(left) - mu
            guards[i] = frozenset(G)
    v[sup < s] = -np.inf
    idx, obj = tree_dp(tree, v)
    return [(tree.nodes[i], guards.get(i, frozenset())) for i in idx], obj


def fixed_depth(tree, train, d, s=3):
    """Every prefix of d words seen in >= s training repositories; shorter commands enter as exact rules. d=0: exact."""
    _, sup = tree.stats(train)
    if d == 0: keep = tree.exact
    else: keep = (~tree.exact & (tree.depth == d)) | (tree.exact & (np.array([len(n) - 1 for n in tree.nodes]) < d))
    return [tree.nodes[i] for i in np.flatnonzero(keep & (sup >= s))]


def rule_keys(rules):
    return np.sort(np.array([key(r) for r in rules], dtype=np.uint64))


def admits(rules, c):
    """Does a rule set admit the token tuple c?"""
    return c + (EXACT,) in rules or any(c[:d] in rules for d in range(1, min(len(c), DEPTH) + 1))


def admits_guarded(rules, c):
    d = dict(rules)
    if c + (EXACT,) in d: return True
    return any(c[:k] in d and not (d[c[:k]] & options(c[k:])) for k in range(1, min(len(c), DEPTH) + 1))
