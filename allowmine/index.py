"""Index one dataset's derived tables for mining and scoring.
usage: python -m allowmine.index <derived dir> <dataset>      writes <derived dir>/<dataset>.idx.npz + nodes

A rule is a token tuple ("ls",) = `ls *`, or the same tuple ending in EXACT = that command only.
Every distinct simple command gets 64-bit keys for its prefixes of length 1..DEPTH and for its exact form, so a
rule set is applied to all commands with one sorted lookup.
"""
import gzip, hashlib, json, os, sys
import numpy as np

DEPTH = 5
EXACT = "\0exact"


def key(t):
    return int.from_bytes(hashlib.blake2b("\1".join(t).encode("utf-8", "surrogatepass"), digest_size=8).digest(), "big")


def keys_of(c):
    k = [key(c[:d]) for d in range(1, min(len(c), DEPTH) + 1)]
    return k + [0] * (DEPTH - len(k)) + [key(c + (EXACT,))]


def build(d, ds):
    z = np.load(os.path.join(d, ds + ".npz"))
    with gzip.open(os.path.join(d, ds + "_lines.jsonl.gz"), "rb") as f:
        lines = [json.loads(x.decode("utf-8", "surrogatepass")) for x in f]
    ids, simple, flat, start = {}, [], [], [0]
    for x in lines:
        if not isinstance(x, str):
            for c in x:
                c = tuple(c)
                if c not in ids:
                    ids[c] = len(simple); simple.append(c)
                flat.append(ids[c])
        start.append(len(flat))
    K = np.array([keys_of(c) for c in simple], dtype=np.uint64)
    flat, start = np.array(flat, np.int64), np.array(start, np.int64)
    size = np.diff(start)
    keep = ~z["notfound"]
    run, line, kind = z["run"][keep], z["line"][keep], z["kind"][keep]
    repo = z["run_repo"][run]
    # weight of each (simple command, repository): every line counts 1, shared equally by its simple commands
    nrepo = len(z["repos"])
    u, n = np.unique(line.astype(np.int64) * nrepo + repo, return_counts=True)
    L, R = u // nrepo, u % nrepo
    m = size[L] > 0
    L, R, n = L[m], R[m], n[m]
    rep = np.repeat(np.arange(len(L)), size[L])
    off = np.arange(len(rep)) - np.repeat(np.cumsum(size[L]) - size[L], size[L])
    sc = flat[start[L[rep]] + off]
    w = n[rep] / size[L[rep]]
    u2, inv = np.unique(sc * nrepo + R[rep], return_inverse=True)
    sr_w = np.bincount(inv, w); sr_s, sr_r = u2 // nrepo, u2 % nrepo
    # nodes seen in at least two repositories
    nk, nr, nw, nd = [], [], [], []
    for dep in range(DEPTH + 1):
        k = K[sr_s, dep]; ok = k != 0
        nk.append(k[ok]); nr.append(sr_r[ok]); nw.append(sr_w[ok]); nd.append(np.full(ok.sum(), dep))
    nk, nr, nw, nd = map(np.concatenate, (nk, nr, nw, nd))
    order = np.lexsort((nr, nk)); nk, nr, nw = nk[order], nr[order], nw[order]
    first = np.r_[True, (nk[1:] != nk[:-1]) | (nr[1:] != nr[:-1])]
    g = np.cumsum(first) - 1
    W = np.bincount(g, nw); nk, nr = nk[first], nr[first]
    uk, idx, cnt = np.unique(nk, return_index=True, return_counts=True)
    many = cnt >= 2
    row = np.repeat(np.arange(len(uk)), cnt); sel = many[row]
    newid = np.cumsum(many) - 1
    node_key = uk[many]
    # a representative tuple for every kept node
    tup = {}
    want = set(node_key.tolist())
    for i, c in enumerate(simple):
        ks = K[i]
        for dep in range(DEPTH):
            k = int(ks[dep])
            if k == 0: break
            if k in want and k not in tup: tup[k] = c[:dep + 1]
        k = int(ks[DEPTH])
        if k in want and k not in tup: tup[k] = c + (EXACT,)
    np.savez(os.path.join(d, ds + ".idx.npz"), K=K, flat=flat, start=start, run=run, line=line, kind=kind, repo=repo,
             node_key=node_key, coo_n=newid[row[sel]], coo_r=nr[sel], coo_w=W[sel], sr_s=sr_s, sr_r=sr_r, sr_w=sr_w,
             run_repo=z["run_repo"], run_model=z["run_model"], repos=z["repos"], models=z["models"])
    with gzip.open(os.path.join(d, ds + ".nodes.jsonl.gz"), "wb") as f:
        f.write(("\n".join(json.dumps(tup[int(k)], ensure_ascii=False) for k in node_key)).encode("utf-8", "surrogatepass"))
    with gzip.open(os.path.join(d, ds + ".simple.jsonl.gz"), "wb", 3) as f:
        f.write(("\n".join(json.dumps(c, ensure_ascii=False) for c in simple)).encode("utf-8", "surrogatepass"))
    print(ds, "simple commands", len(simple), "nodes seen in 2+ repositories", len(node_key), "judged events", len(line))


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
