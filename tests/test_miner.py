"""The tree pass against exhaustive search over all rule sets, and the greedy miner against the optimum."""
import itertools, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from allowmine.index import DEPTH, EXACT
from allowmine.miner import GuardIndex, Tree, admits, admits_guarded, greedy, mine, mine_guarded


def make(rng, alphabet=("a", "b", "-c"), ncmd=6, nrepo=4, maxlen=3):
    C = sorted({tuple(rng.choice(alphabet) for _ in range(rng.randint(1, maxlen))) for _ in range(ncmd)})
    W = np.array([[rng.choice([0, 0, 1, 2, 5]) for _ in range(nrepo)] for _ in C], float)
    W[0, W.sum(0) == 0] = 1
    acc = {}
    for i, c in enumerate(C):
        for n in [c[:d] for d in range(1, min(len(c), DEPTH) + 1)] + [c + (EXACT,)]:
            acc[n] = acc.get(n, 0) + W[i]
    nodes = [n for n in acc if acc[n].sum() > 0]
    r, k = np.nonzero(np.array([acc[n] for n in nodes]))
    w = np.array([acc[nodes[a]][b] for a, b in zip(r, k)])
    return C, W, Tree(nodes, r, k, w, W.sum(0) + 1)


def objective(R, C, W, tot, probes, lam, mu):
    share = np.array([100 * W[i] / tot for i, c in enumerate(C) if admits(R, c)]).sum(0).mean() if any(admits(R, c) for c in C) else 0
    return share - lam * sum(admits(R, p) for p in probes) - mu * len(R)


def main(cases=1500):
    rng = random.Random(3); n = bad = gsub = gbad = gused = 0; worst = 1.0
    for _ in range(cases):
        C, W, T = make(rng)
        if len(T.nodes) > 12: continue
        probes = [tuple(rng.choice(("a", "b", "-c")) for _ in range(rng.randint(1, 3))) for _ in range(4)]
        lam, mu = rng.choice([0.5, 3, 10, 40]), rng.choice([0.01, 2])
        s = rng.choice([1, 2]); train = np.arange(W.shape[1]); tot = W.sum(0) + 1
        ok = [x for x, k in zip(T.nodes, T.stats(train)[1]) if k >= s]
        opt = max(objective(set(R), C, W, tot, probes, lam, mu) for k in range(len(ok) + 1) for R in itertools.combinations(ok, k))
        R, obj = mine(T, train, probes, lam, mu, s)
        got = objective(set(R), C, W, tot, probes, lam, mu)
        n += 1; bad += abs(got - opt) > 1e-9 or abs(obj - opt) > 1e-9
        G, gobj = greedy(T, train, probes, lam, mu, s)
        g = objective(set(G), C, W, tot, probes, lam, mu)
        assert abs(g - gobj) < 1e-9, (g, gobj)
        assert g <= opt + 1e-9
        gsub += g < opt - 1e-9
        if opt > 1e-9: worst = min(worst, g / opt)
        # guarded rules: the reported objective equals a direct evaluation, and is never below the plain optimum
        ws = (100 * W / tot).mean(1)
        gr, go = mine_guarded(T, train, probes, lam, GuardIndex(T, C, probes), ws, mu, s)
        cov = sum(ws[j] for j, c in enumerate(C) if admits_guarded(gr, c))
        direct = cov - lam * sum(admits_guarded(gr, p) for p in probes) - mu * len(gr)
        gused += any(g for _, g in gr)
        gbad += abs(direct - go) > 1e-9 or go < opt - 1e-9
    print("exhaustive search: %d trees, %d mismatches; greedy below the optimum on %d (worst ratio %.2f); guarded lists %d with exceptions, %d inconsistencies" % (n, bad, gsub, worst, gused, gbad))
    assert bad == 0 and gbad == 0


if __name__ == "__main__":
    main()
