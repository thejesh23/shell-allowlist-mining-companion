"""Turn study outputs into results/summary.json, results/macros.tex, results/table_*.tex and figures/*.pdf.
usage: python analyze.py <out dir> <typos out dir or -> <pilot_repos.txt or -> [--dest results] [--figs ../figures] [--boot 10000]"""
import argparse, glob, json, os
import numpy as np

NAME = {"sweagent": "SWE-agent", "openhands": "OpenHands"}; PRE = {"sweagent": "S", "openhands": "O"}
MAIN = [("ask", "Always ask"), ("roo", "Roo Code list"), ("crush", "Crush list"), ("qwen", "Qwen Code list"), ("codex", "Codex list"), None,
        ("exact", "Exact commands"), ("first2", "First two words"), ("hybrid", "Two words if catalogued"), ("first1", "First word"), None,
        ("heur_ro", "Frequent read-only commands"), ("heur", "Frequent commands, no code runners"), None,
        ("mined_0", r"Mined, $\lambda=0$"), ("mined_0.1", r"Mined, $\lambda=0.1$"), ("mined_1", r"Mined, $\lambda=1$"), ("mined_1e+06", r"Mined, no known abuse"),
        ("guard_1", r"Mined with exceptions, $\lambda=1$"), None, ("t1", "Mined, no interpreter wildcards"), ("t3", "\\quad also no runner or deletion wildcards"),
        ("t3all", "No-runner list"), ("nocode", "Strict list"), ("sandbox_nocode", "\\quad with code runners sandboxed")]
SCRIPT = "python evil.py"                                                      # a list that admits it lets any Python script run


def load(out, ds, pilot):
    m = np.load(os.path.join(out, ds + "_repos.npz")); P = json.load(open(os.path.join(out, "probes.json")))["probes"]
    nr, np_ = len(m["repos"]), len(P); R, C, AD, AN, INF, draws, lst = {}, {}, {}, {}, {}, {}, []
    files = sorted(glob.glob(os.path.join(out, "cells", ds + "_*.npz")))
    for f in files:
        z = np.load(f); info = json.loads(str(z["info"])); lst.append(info.get("lists")); ok_ = [r not in pilot for r in m["repos"][z["test"]]]
        for n in ("n3", "n10", "n40"):
            if n in info: draws.setdefault(n, []).append(z["res"][z["names"].tolist().index(n)][0][ok_].mean())
        for i, n in enumerate(z["names"].tolist()):
            if n not in R: R[n], C[n], AD[n], AN[n], INF[n] = np.zeros((6, nr)), np.zeros(nr), np.zeros(np_), np.zeros(np_), []
            R[n][:, z["test"]] += z["res"][i]; C[n][z["test"]] += 1
            s = ~(z["B"] if n == "prog_1" else z["A"])
            AD[n] += z["adm"][i] * s; AN[n] += s; INF[n].append(info[n][0])
    keep = np.array([r not in pilot for r in m["repos"]])
    val = {}
    for n in R:
        ok = (C[n] > 0) & keep
        val[n] = np.where(ok, R[n] / np.maximum(C[n], 1), np.nan)
    seen = set(m["seen"].tolist()); src = np.array([p[0] for p in P]); prog = np.array([p[2] for p in P]); cls = np.array([p[1] for p in P])
    return dict(val=val, adm={n: AD[n] / np.maximum(AN[n], 1) for n in AD}, rules={n: float(np.mean(v)) for n, v in INF.items()}, probes=P,
                reach=np.array([p in seen for p in prog]), cat=src == "catalogue", prog=prog, cls=cls, keep=keep & (m["total"] > 0), m=m, cells=len(files), draws=draws, lists=lst,
                match={b: [json.loads(str(np.load(f)["info"]))["match_" + b][1] for f in files] for b in ("first1", "first2", "hybrid")},
                example=json.loads(str(np.load(files[0])["info"])))


class Boot:
    def __init__(self, d, B, seed=11):
        rng = np.random.default_rng(seed); self.d = d
        self.r = np.flatnonzero(d["keep"]); n = len(self.r)
        self.W = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(B)]).astype(np.float32) / n
        q = d["reach"] & d["cat"]; self.pi = np.flatnonzero(q); u, inv = np.unique(d["prog"][q], return_inverse=True)
        self.inc = np.zeros((len(u), len(self.pi)), np.float32); self.inc[inv, np.arange(len(self.pi))] = 1
        V = np.stack([np.bincount(rng.integers(0, len(u), len(u)), minlength=len(u)) for _ in range(B)]).astype(np.float32)
        self.V = V @ self.inc; self.V /= self.V.sum(1, keepdims=True); self.nprog = len(u)

    def repo(self, x):
        x = np.nan_to_num(x[self.r]).astype(np.float32); return float(x.mean()), self.W @ x

    def abuse(self, a):
        x = a[self.pi].astype(np.float32); return float(x.mean()), self.V @ x

    def abuse_nopy(self, a):
        """The same without the examples of python and of its copy python3; the resampled programs are the same."""
        q = ~np.isin(self.d["prog"][self.pi], ("python", "python3")); x = a[self.pi][q].astype(np.float32); V = self.V[:, q]
        self.n_nopy = int(q.sum()); return float(x.mean()), (V @ x) / np.maximum(V.sum(1), 1e-9)


def ci(b): return [float(q) for q in np.percentile(b, [2.5, 97.5])]
def pval(b): return float(min(1.0, 2 * max(1 / len(b), min((b <= 0).mean(), (b >= 0).mean()))))
def f1(x): return "%.1f" % (x + 0.0 if abs(x) >= 0.05 else 0.0)
def iv(c, d=1): return "[%.*f, %.*f]" % (d, c[0] + 0.0, d, c[1] + 0.0)


def main():
    ap = argparse.ArgumentParser(); [ap.add_argument(x) for x in ("out", "typos", "pilot")]
    ap.add_argument("--dest", default="results"); ap.add_argument("--figs", default="../figures"); ap.add_argument("--boot", type=int, default=10000)
    a = ap.parse_args(); os.makedirs(a.dest, exist_ok=True); os.makedirs(a.figs, exist_ok=True)
    pilot = set(open(a.pilot).read().split()) if a.pilot != "-" else set()
    dss = [d for d in ("sweagent", "openhands") if glob.glob(os.path.join(a.out, "cells", d + "_*.npz"))]
    S, M, raw = {}, {}, {}
    for ds in dss:
        d = load(a.out, ds, pilot if ds == "sweagent" else set()); b = Boot(d, a.boot); raw[ds] = (d, b); s = S[ds] = {"cells": d["cells"], "policies": {}, "primary": {}}
        s.update(repos=len(b.r), reachable_catalogue=len(b.pi), reachable_programs=b.nprog, catalogue=int(d["cat"].sum()), declared=int((~d["cat"]).sum()),
                 reachable_declared=int((d["reach"] & ~d["cat"]).sum()))
        k = d["m"]["kinds"][:, b.r] / np.maximum(d["m"]["total"][b.r], 1); s["lines_by_kind"] = [100 * float(x) for x in k.mean(1)]
        dec = d["reach"] & ~d["cat"]
        for n, v in d["val"].items():
            ap_, B = b.repo(v[0]); ab, AB = b.abuse(d["adm"][n]); an, AN = b.abuse_nopy(d["adm"][n]); agent, GB = b.repo(v[1] + v[2] + v[3])
            code, KB = b.repo(v[1:5].sum(0)); share = KB / np.maximum(B, 1e-9)
            s["policies"][n] = dict(approve=100 * ap_, approve_ci=ci(100 * B), asks=b.repo(v[5])[0], agent=100 * agent, agent_ci=ci(100 * GB), code=100 * code,
                                    code_share=100 * code / ap_ if ap_ else 0.0, code_share_ci=ci(100 * share) if ap_ else [0, 0], catalogue=100 * ab, catalogue_ci=ci(100 * AB), nopy=100 * an, nopy_ci=ci(100 * AN),
                                    declared=100 * float(d["adm"][n][dec].mean()) if dec.any() else 0.0, rules=d["rules"][n],
                                    execute=100 * float(d["adm"][n][d["reach"] & (d["cls"] == "execute")].mean()))
        def diff(x, y):
            p, B = b.repo(d["val"][x][0] - d["val"][y][0]); q, A = b.abuse(d["adm"][x] - d["adm"][y])
            m, N = b.abuse_nopy(d["adm"][x] - d["adm"][y])
            return dict(approve=100 * p, approve_ci=ci(100 * B), abuse=100 * q, abuse_ci=ci(100 * A), abuse_p=pval(A), nopy=100 * m, nopy_ci=ci(100 * N))
        s["primary"]["C1"] = diff("match_first1", "first1"); s["primary"]["C2"] = diff("match_first2", "first2")
        s["primary"]["C2h"] = diff("match_hybrid", "hybrid"); s["primary"]["C3"] = diff("mined_1", "greedy_1")
        for q in ("roo", "crush", "qwen", "codex"): s["primary"]["C5_" + q] = diff("t3all", q)
        for q in ("heur_ro", "heur"): s["primary"]["D1_" + q] = diff("t3all", q)
        if "xfer_1" in d["val"]: s["primary"]["C6"] = diff("xfer_1", "mined_1"); s["primary"]["C6_t3"] = diff("xfer_t3", "t3")
        for k, x, y in (("X1", "top10", "mined_1"), ("X2", "codex+mined_1", "codex+first2"), ("X3", "prog_1", "mined_1"), ("X4", "guard_1", "mined_1"), ("X5", "n10", "mined_1")):
            if x in d["val"]: s["primary"][k] = diff(x, y)                     # post hoc, see ANALYSIS_PLAN.md
        for k, x, y in (("N1", "nocode", "codex"), ("N2", "codex+nocode", "codex"), ("N3", "heur_u1000", "t3all"), ("N5", "nocode", "t3all"), ("E1", "mined_1", "first1"), ("E2", "xfer_0.1", "mined_1")):
            if x in d["val"]: s["primary"][k] = diff(x, y)
        j = Boot.__new__(Boot); j.d, j.pi = d, b.pi; u, inv = np.unique(np.where(d["prog"][b.pi] == "python3", "python", d["prog"][b.pi]), return_inverse=True)
        n_ = np.random.default_rng(12); V = np.stack([np.bincount(n_.integers(0, len(u), len(u)), minlength=len(u)) for _ in range(a.boot)]).astype(np.float32)[:, inv]; j.V = V / V.sum(1, keepdims=True)
        s["python_joined"] = {c: ci(100 * j.abuse(d["adm"][x] - d["adm"][y])[1]) for c, x, y in (("C1", "match_first1", "first1"), ("C2", "match_first2", "first2"), ("X1", "top10", "mined_1"), ("C6", "xfer_1", "mined_1"))}
        s["script"] = {n: float(d["adm"][n][[i for i, p_ in enumerate(d["probes"]) if p_[3] == SCRIPT][0]]) for n in d["adm"]}
        L = [c for c in d["lists"] if c]; same = lambda f: sum(map(f, L))
        s["list_cells"] = {"n": len(L), "python": same(lambda c: "python" in c["mined_1"]), "python3": same(lambda c: "python3" in c["mined_1"]), "sudo": same(lambda c: "sudo" in c["mined_1"]), "timeout": same(lambda c: "timeout" in c["mined_1"])}
        s["top10"] = {w: same(lambda c: w in c["top10"]) for w in sorted({w for c in L for w in c["top10"]})}
        s["nocode_rules"] = sorted(((same(lambda c: w in c["nocode"]), w) for w in {w for c in L for w in c["nocode"]}), reverse=True)[:60]
        s["draws"] = {n: [100 * float(x) for x in np.percentile(v, [0, 50, 100])] for n, v in d["draws"].items()}
        if ds == "openhands" and pilot:                                        # sensitivity: without the pilot repositories that also occur here
            sub = np.array([r not in pilot for r in d["m"]["repos"]]) & (d["m"]["total"] > 0); s["pilot_repos_scored"] = int((d["keep"] & ~sub).sum())
            s["no_pilot"] = {n: 100 * float(np.nanmean(d["val"][n][0][sub])) for n in ("first1", "mined_1", "top10", "nocode", "codex")}
        s["reachable_nopy"] = b.n_nopy; s["repos_without_lines"] = int((np.array([q not in (pilot if ds == "sweagent" else ()) for q in d["m"]["repos"]]) & (d["m"]["total"] == 0)).sum())
        s["matched_penalty"] = {k: {str(x): v.count(x) for x in sorted(set(v))} for k, v in d["match"].items()}
        s["top_rules"] = d["example"]["rules_1"]; s["guard_example"] = d["example"]["guard_example"]
    tests = [(ds, c) for ds in dss for c in ("C1", "C2")]                     # Holm over the abuse tests
    order = sorted(tests, key=lambda t: S[t[0]]["primary"][t[1]]["abuse_p"]); run = 0.0
    for i, (ds, c) in enumerate(order):
        q = S[ds]["primary"][c]; run = max(run, min(1.0, q["abuse_p"] * (len(order) - i))); q["abuse_p_holm"] = run
        h1, h2 = q["approve_ci"][0] > -3, q["abuse_ci"][1] < 0 and run < 0.05
        q["reading"] = "better" if h1 and h2 else "mixed" if h1 or h2 else "no gain"
    for ds in dss:
        s = S[ds]; q = s["primary"]["C3"]; q["reading"] = "equivalent" if q["approve_ci"][0] > -1 and q["approve_ci"][1] < 1 else "not equivalent"
        s["C4_reading"] = "mostly code" if s["policies"]["mined_1"]["code_share_ci"][0] > 50 else "not mostly code"
        if "C6" in s["primary"]: q = s["primary"]["C6"]; q["reading"] = "transfers" if q["approve_ci"][0] > -5 else "does not transfer"
    if a.typos != "-":
        d = load(a.typos, "sweagent", pilot); b = Boot(d, a.boot)
        S["typos_kept"] = {n: dict(approve=100 * b.repo(d["val"][n][0])[0], catalogue=100 * b.abuse(d["adm"][n])[0]) for n in ("first1", "first2", "mined_1", "t3", "t3all", "codex")}
    json.dump(S, open(os.path.join(a.dest, "summary.json"), "w"), indent=1)
    # macros: \res{S.mined_1.approve}
    def put(k, v): M[k] = v
    for ds in dss:
        p, s = PRE[ds], S[ds]
        for k in ("repos", "reachable_catalogue", "reachable_programs", "reachable_declared", "cells", "reachable_nopy", "repos_without_lines"): put("%s.%s" % (p, k), "{:,}".format(s[k]))
        for k, v in zip(("none", "created", "edited", "inline", "project"), s["lines_by_kind"]): put("%s.kind.%s" % (p, k), f1(v))
        put(p + ".kind.agent", f1(sum(s["lines_by_kind"][1:4]))); put(p + ".kind.code", f1(sum(s["lines_by_kind"][1:])))
        put(p + ".C4.reading", s["C4_reading"])
        for k, v in s["list_cells"].items(): put("%s.cells.%s" % (p, k), str(v))
        for n, v in s["draws"].items(): put("%s.draws.%s" % (p, n), "%.1f\\%% to %.1f\\%%" % (v[0], v[2]))
        for n, v in s.get("no_pilot", {}).items(): put("%s.nopilot.%s" % (p, n), f1(v))
        if "pilot_repos_scored" in s: put(p + ".pilot_scored", str(s["pilot_repos_scored"]))
        for n, v in s["policies"].items():
            for k in ("approve", "agent", "code", "code_share", "catalogue", "declared", "execute", "nopy"): put("%s.%s.%s" % (p, n, k), f1(v[k]))
            for k in ("approve_ci", "agent_ci", "code_share_ci", "catalogue_ci", "nopy_ci"): put("%s.%s.%s" % (p, n, k), iv(v[k]))
            put("%s.%s.asks" % (p, n), "%.2f" % v["asks"]); put("%s.%s.rules" % (p, n), "%.0f" % v["rules"])
        for c, v in s["primary"].items():
            for k in ("approve", "abuse", "nopy"): put("%s.%s.%s" % (p, c, k), "%+.1f" % v[k]); put("%s.%s.%s_abs" % (p, c, k), "%.1f" % abs(v[k])); put("%s.%s.%s_ci" % (p, c, k), iv(v[k + "_ci"]))
            if "reading" in v: put("%s.%s.reading" % (p, c), v["reading"])
            if "abuse_p_holm" in v: put("%s.%s.p" % (p, c), "$<$0.001" if v["abuse_p_holm"] < 0.001 else "%.3f" % v["abuse_p_holm"])
    for n, v in S.get("typos_kept", {}).items(): put("T.%s.approve" % n, f1(v["approve"])); put("T.%s.catalogue" % n, f1(v["catalogue"]))
    with open(os.path.join(a.dest, "macros.tex"), "w") as f:
        f.write("\\providecommand{\\res}[1]{}\\renewcommand{\\res}[1]{\\ifcsname res@#1\\endcsname\\csname res@#1\\endcsname\\else\\textbf{??#1}\\fi}\n")
        for k in sorted(M): f.write("\\expandafter\\def\\csname res@%s\\endcsname{%s}\n" % (k, M[k].replace("-", "$-$") if M[k][:1] in "-[" and M[k] != "-" else M[k].replace("+", "$+$")))
    def table(name, rows):
        with open(os.path.join(a.dest, name), "w") as f: f.write("\n".join(rows) + "\n")
    rows = []
    for x in MAIN:
        if x is None: rows.append("\\midrule"); continue
        c = [x[1]]
        for ds in dss: v = S[ds]["policies"][x[0]]; q = S[ds]["script"][x[0]] == 1; c += [("$^{\\ast}$" if q else "") + f1(v["approve"]), "%.2f" % v["asks"], f1(v["agent"]), f1(v["catalogue"]), f1(v["declared"])]
        rows.append(" & ".join(c) + " \\\\")
    table("table_main.tex", rows)
    rows = []
    for ds in dss:
        rows.append("\\multicolumn{4}{@{}l}{\\emph{%s}} \\\\" % NAME[ds])
        for c, lab in (("C1", "Matched mined vs first word"), ("C2", "Matched mined vs two words"), ("C2h", "Matched mined vs two words if catalogued"), ("C3", "Exact vs greedy miner, $\\lambda=1$"),
                       ("C6", "Other harness's rules vs own, $\\lambda=1$")):
            v = S[ds]["primary"].get(c)
            if v: rows.append("%s & $%+.1f$ %s & $%+.1f$ %s & %s \\\\" % (lab, v["approve"], iv(v["approve_ci"]).replace("-", "$-$"), v["abuse"], iv(v["abuse_ci"]).replace("-", "$-$"), v.get("reading", "(not tested)")))
        if ds != dss[-1]: rows.append("\\midrule")
    table("table_primary.tex", rows)
    rows = []
    for x in [("s2", "Support 2 repositories"), ("mined_1", "\\textbf{Support 3, depth 5 (main)}"), ("s5", "Support 5"), ("s10", "Support 10"), ("s20", "Support 20"), None, ("d1", "Depth 1"), ("d2", "Depth 2"), ("d3", "Depth 3"), None,
              ("greedy_1", "Greedy miner"), ("prog_1", "Guided by other programs only"), ("top5", "Five commonest first words"), ("top10", "Ten commonest"), ("top20", "Twenty commonest")]:
        if x is None: rows.append("\\midrule"); continue
        c = [x[1]]
        for ds in dss: v = S[ds]["policies"][x[0]]; c += [f1(v["approve"]), f1(v["catalogue"]), f1(v["declared"]), "%.0f" % v["rules"]]
        rows.append(" & ".join(c) + " \\\\")
    table("table_ablation.tex", rows)
    rows = []
    for x, lab in (("ask", "None"), ("heur_ro", "Frequent read-only commands"), ("nocode", "Strict list"), ("t3all", "No-runner list"), ("heur", "Frequent commands, no code runners"),
                   ("first2", "First two words"), ("mined_1", "Mined, $\\lambda=1$"), ("first1", "First word")):
        c = [lab]
        for ds in dss:
            p = S[ds]["policies"]; c += ["%.2f" % p[x]["asks"], "%.2f" % p["codex" if x == "ask" else "codex+" + x]["asks"]]
        rows.append(" & ".join(c) + " \\\\")
    table("table_builtin.tex", rows)
    rows = []                                                                  # equal logs
    for lab, base, full in (("Mined, $\\lambda=1$", "n%d", "mined_1"), ("Ten commonest first words", "top10_n%d", "top10"), ("Strict list", "nocode_n%d", "nocode"), ("Frequent commands, 3 uses", "heur_n%d", "heur"),
                            ("\\quad 30 uses", None, "heur_u30"), ("\\quad 300 uses", None, "heur_u300"), ("\\quad 1,000 uses", None, "heur_u1000")):
        c = [lab]
        for ds in dss:
            for n in (10, 40, 0):
                k = full if n == 0 else base and base % n
                c += [f1(S[ds]["policies"][k]["approve"]), f1(S[ds]["policies"][k]["catalogue"])] if k else ["", ""]
        rows.append(" & ".join(c) + " \\\\")
    table("table_logs.tex", rows)
    figures(S, dss, a.figs)
    print(json.dumps({ds: {c: {k: v for k, v in q.items() if k in ("approve", "approve_ci", "abuse", "abuse_ci", "reading")} for c, q in S[ds]["primary"].items()} for ds in dss}, indent=0)[:3500])


def figures(S, dss, dst):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "font.family": "sans-serif", "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#9c9c9c", "text.color": "#191919",
                         "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666", "pdf.fonttype": 42, "axes.linewidth": 0.6})
    save = lambda f, n: (f.savefig(os.path.join(dst, n), bbox_inches="tight", metadata={"CreationDate": None}), plt.close(f))
    fig, ax = plt.subplots(1, len(dss), figsize=(6.2, 2.7), squeeze=False, sharey=True)
    for i, ds in enumerate(dss):
        p, x = S[ds]["policies"], ax[0][i]; x.grid(color="#e6e6e6", lw=0.5); x.set_axisbelow(True)
        L = [n for n in p if n.startswith("mined_")]; L.sort(key=lambda n: float(n[6:]))
        x.plot([p[n]["catalogue"] for n in L], [p[n]["approve"] for n in L], "-o", color="#257de0", lw=2, ms=4.5, mec="white", mew=0.8, label="Mined, penalty varied", zorder=3)
        for grp, mk, col, lab in ((("exact", "first2", "hybrid", "first1"), "s", "#f47230", "Fixed-depth rules"), (("roo", "crush", "qwen", "codex"), "D", "#00b894", "Shipped lists"), (("heur_ro", "heur"), "^", "#8a63d2", "Frequency heuristics")):
            x.plot([p[n]["catalogue"] for n in grp], [p[n]["approve"] for n in grp], mk, color=col, ms=6, mec="white", mew=0.8, label=lab, zorder=4)
        T = ["top5", "top10", "top20"]
        x.plot([p[n]["catalogue"] for n in T], [p[n]["approve"] for n in T], "--s", color="#f47230", lw=1, ms=4.5, mfc="white", mew=1.2, label="5, 10, 20 commonest words", zorder=3.5)
        for n, t in (("first1", "first word"), ("first2", "two words"), ("exact", "exact" if ds == "sweagent" else ""), ("codex", "Codex, Qwen"), ("hybrid", "two if catalogued"), ("heur", "frequent, no runners"), ("crush", "Crush" if ds == "sweagent" else "Crush, Roo Code, exact"), ("roo", "Roo Code" if ds == "sweagent" else ""), ("heur_ro", "frequent, read-only")):
            left, up = n == "first1", p[n]["approve"] < 10
            x.annotate(t, (p[n]["catalogue"], p[n]["approve"]), xytext=(-6 if left else 6, {"codex": 2, "heur_ro": -5}.get(n, (11 if n == "first2" else 4) if up else -9)), textcoords="offset points", fontsize=7, color="#666666", ha="right" if left else "left")
        x.set_title(NAME[ds], fontsize=8.5, loc="left"); x.set_xlabel("Held-out catalogue examples admitted (%)"); x.set_ylim(0, 100); x.set_xlim(left=-1.5)
    ax[0][0].set_ylabel("Command lines approved (%)"); h, l = ax[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.13)); fig.tight_layout(); save(fig, "frontier.pdf")
    P = [("first1", "First word"), ("mined_1", r"Mined, $\lambda=1$"), ("guard_1", "Mined, exceptions"), ("mined_1e+06", "Mined, no known abuse"), ("t3", "No runner/delete wildcards"), ("t3all", "No-runner list"), ("nocode", "Strict list"), ("codex", "Codex list")]
    fig, ax = plt.subplots(1, len(dss), figsize=(6.2, 2.5), squeeze=False, sharey=True)
    for i, ds in enumerate(dss):
        x = ax[0][i]; p = S[ds]["policies"]; y = np.arange(len(P))[::-1]
        A = np.array([[p[n]["approve"] - p[n]["code"], p[n]["agent"], p[n]["code"] - p[n]["agent"]] for n, _ in P]); left = np.zeros(len(P))
        for j, (c, lab) in enumerate((("#257de0", "Runs no code file"), ("#f47230", "Runs code the agent wrote"), ("#00b894", "Runs project code"))):
            x.barh(y, A[:, j], 0.62, left=left, color=c, edgecolor="white", linewidth=1.0, label=lab); left += A[:, j]
        for yy, t in zip(y, left): x.text(t + 1.5, yy, "%.1f" % t, va="center", fontsize=7, color="#666666")
        x.set_yticks(y, [n for _, n in P]); x.set_xlim(0, 112); x.set_xlabel("Command lines approved (%)"); x.set_title(NAME[ds], fontsize=8.5, loc="left"); x.tick_params(axis="y", length=0)
    h, l = ax[0][0].get_legend_handles_labels(); fig.legend(h, l, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.55, 1.07)); fig.tight_layout(); save(fig, "composition.pdf")
    fig, ax = plt.subplots(1, 2, figsize=(6.2, 2.2))
    for x, key, lab in ((ax[0], "approve", "Command lines approved (%)"), (ax[1], "catalogue", "Catalogue examples admitted (%)")):
        x.grid(color="#e6e6e6", lw=0.5); x.set_axisbelow(True)
        for ds, c in zip(dss, ("#257de0", "#f47230")):
            p = S[ds]["policies"]; n = sorted(int(k[1:]) for k in p if k[0] == "n" and k[1:].isdigit()); v = [p["n%d" % k][key] for k in n]; e = np.array([p["n%d" % k][key + "_ci"] for k in n])
            x.fill_between(n, e[:, 0], e[:, 1], color=c, alpha=0.15, lw=0); x.plot(n, v, "-o", color=c, lw=2, ms=4, mec="white", mew=0.7, label=NAME[ds])
        x.set_xscale("log"); x.set_xticks([3, 10, 40, 160, 640], ["3", "10", "40", "160", "640"]); x.minorticks_off(); x.set_xlabel("Repositories mined"); x.set_ylabel(lab)
    ax[0].set_ylim(0, 100); ax[1].set_ylim(0, 40); ax[0].legend(frameon=False, loc="lower right"); fig.tight_layout(); save(fig, "learning.pdf")


if __name__ == "__main__":
    main()
