"""Turn the public trajectory files into compact tables of shell commands.

usage: python -m allowmine.extract <raw dir> <out dir> [--workers 4] [--limit-batches N]
<raw dir> holds sweagent/00..11.parquet and openhands/all.parquet (see data/SOURCES.md).
Writes <out>/<dataset>.npz (events) and <out>/<dataset>_lines.jsonl.gz (distinct command lines, parsed).

An event is one command line sent to the shell. Fields: run, line, notfound (the shell answered "command not
found" for a program of the line), kind (what code the line runs; see KINDS).
"""
import argparse, glob, gzip, json, os, re, sys
from collections import Counter
from multiprocessing import Pool
import numpy as np
import pyarrow.parquet as pq
from .shellcmd import parse, written_files

EDITOR = set("open goto scroll_down scroll_up create edit submit search_dir search_file find_file exit_cost "
             "exit_context exit_format exit_error end_of_edit skip exit".split())   # SWE-agent's own tools
KINDS = ["none", "created", "edited", "inline", "project"]
#  created: runs a file this run wrote; edited: runs an existing file this run changed; inline: code in the
#  command itself; project: a test runner, build tool or another file of the repository.
INTERP = re.compile(r"^(?:.*/)?(python[\d.]*|ipython|pypy[\d.]*|bash|sh|zsh|dash|perl|ruby|node|php|Rscript|lua)$")
RUNNERS = re.compile(r"^(?:.*/)?(pytest|py\.test|tox|nox|make|nosetests|nose2|unittest|cargo|npm|yarn|pnpm|npx|go|ninja|cmake|hatch|invoke|trial|green)$")
WRAP = {"timeout": 1, "nohup": 0, "time": 0, "xvfb-run": 0, "sudo": 0, "env": 0, "nice": 0, "stdbuf": 1}
NOTFOUND = re.compile(r"(?:^|[\s:])([^\s:]+): (?:command )?not found")
BLOCK = re.compile(r"```[a-z]*\n(.*?)\n?```", re.S)


def norm(p):
    return os.path.normpath(p.strip("'\"")).lstrip("/")


def same(a, b):
    """Path suffix match: the shell and the editor name one file with different prefixes."""
    a, b = norm(a).split("/"), norm(b).split("/")
    k = min(len(a), len(b))
    return a[-k:] == b[-k:]


def runs_code(cmd, created, edited):
    """Index into KINDS for one simple command."""
    c = list(cmd)
    while c and c[0] in WRAP:
        skip, c = WRAP[c[0]], c[1:]
        while c and (c[0].startswith("-") or "=" in c[0]):
            c = c[1:]
        c = c[skip:]
    if not c:
        return 0
    prog, target = c[0], None
    if INTERP.match(prog) or prog in ("source", "."):
        i = 1
        while i < len(c):
            a = c[i]
            if a in ("-c", "-e") or (re.match(r"^-[A-Za-z]*c$", a) and "/" not in a):
                return 3
            if a == "-m":
                return 4 if i + 1 < len(c) and c[i + 1].split(".")[0] not in ("pip", "venv", "json") else 0
            if a in ("-W", "-X"):
                i += 1
            elif a == "-":
                return 3
            elif not a.startswith("-"):
                target = a
                break
            i += 1
        if target is None:
            return 0
    elif RUNNERS.match(prog):
        return 4
    elif "/" in prog and not prog.startswith(("/bin/", "/usr/")):
        target = prog
    else:
        return 0
    if any(same(target, f) for f in created):
        return 1
    if any(same(target, f) for f in edited):
        return 2
    return 4


def swe_steps(traj):
    """Yield (kind, payload, observation) for a SWE-agent run."""
    for i, m in enumerate(traj):
        if m["role"] != "ai":
            continue
        b = BLOCK.findall(m["text"] or "")
        if not b or not b[-1].strip():
            continue
        c, obs = b[-1].strip(), (traj[i + 1]["text"] or "") if i + 1 < len(traj) else ""
        w = c.split(None, 1)
        if w[0] in EDITOR:
            yield "editor", (w[0], w[1].split("\n")[0].split()[0] if len(w) > 1 and w[1].split("\n")[0].split() else ""), obs
        else:
            yield "shell", c, obs


def oh_steps(traj):
    """Yield (kind, payload, observation) for an OpenHands run."""
    obs = {m["tool_call_id"]: m["content"] or "" for m in traj if m["role"] == "tool" and m["tool_call_id"]}
    for m in traj:
        for t in m["tool_calls"] or []:
            f = t["function"]
            try:
                a = json.loads(f["arguments"])
            except (ValueError, TypeError):
                yield "malformed", None, ""
                continue
            if f["name"] == "execute_bash":
                c = str(a.get("command", "")).strip()
                if str(a.get("is_input", "false")).lower() == "true":
                    yield "input", None, ""
                elif c:
                    yield "shell", c, obs.get(t["id"], "")
            elif f["name"] == "str_replace_editor":
                k = {"create": "create", "str_replace": "edit", "insert": "edit"}.get(a.get("command"))
                if k and a.get("path"):
                    yield "editor", (k + "_path", str(a["path"])), ""


def work(job):
    ds, path, group, limit = job
    f = pq.ParquetFile(path)
    lines, L, ev, runs, stat = {}, [], [], [], Counter()
    cols = ["instance_id", "trajectory"] + (["model_name", "target"] if ds == "sweagent" else ["repo", "resolved"])
    for bi, batch in enumerate(f.iter_batches(batch_size=64, row_groups=[group], columns=cols)):
        if limit and bi >= limit:
            break
        for r in batch.to_pylist():
            created, edited, cur = set(), set(), None
            rid = len(runs)
            if ds == "sweagent":
                repo = r["instance_id"].rsplit("-", 1)[0].replace("__", "/", 1)
                runs.append((repo, r["instance_id"], r["model_name"], bool(r["target"])))
            else:
                runs.append((r["repo"], r["instance_id"], "openhands-agent", bool(r["resolved"])))
            for kind, x, obs in (swe_steps if ds == "sweagent" else oh_steps)(r["trajectory"]):
                stat[kind] += 1
                if kind == "editor":
                    op, p = x
                    if op in ("create", "create_path"):
                        created.add(p); cur = p
                    elif op == "open" and p and not p.isdigit():
                        cur = p
                    elif op == "edit" and cur:
                        if cur not in created: edited.add(cur)
                    elif op == "edit_path" and p not in created:
                        edited.add(p)
                    continue
                if kind != "shell":
                    continue
                if x not in lines:
                    cmds, why = parse(x)
                    if cmds is not None and ds == "sweagent":
                        if any(c[0] == "edit" for c in cmds):
                            cmds, why = None, "editor text"
                        else:
                            cmds = [c for c in cmds if c[0] not in EDITOR]
                            if not cmds: cmds, why = None, "editor only"
                    lines[x] = len(L)
                    L.append((cmds, why))
                li = lines[x]
                cmds = L[li][0]
                nf = set(NOTFOUND.findall(obs)) if "not found" in obs else ()
                bad = bool(nf) and (any(c[0] in nf for c in cmds) if cmds else False)
                k = 0
                if cmds:
                    ks = [q for q in (runs_code(c, created, edited) for c in cmds) if q]
                    k = min(ks) if ks else 0
                ev.append((rid, li, bad, k))
                created.update(written_files(x))
    texts = [None] * len(L)
    for t, i in lines.items():
        texts[i] = t
    return ds, runs, [(c, w, t) for (c, w), t in zip(L, texts)], np.array(ev, dtype=np.int64).reshape(-1, 4), stat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw"); ap.add_argument("out"); ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit-batches", type=int, default=0); ap.add_argument("--only", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for ds, pat in (("sweagent", "sweagent/*.parquet"), ("openhands", "openhands/*.parquet")):
        if a.only and ds != a.only:
            continue
        jobs = [(ds, p, g, a.limit_batches) for p in sorted(glob.glob(os.path.join(a.raw, pat)))
                for g in range(pq.ParquetFile(p).metadata.num_row_groups)]
        ids, out, runs, evs, stat = {}, [], [], [], Counter()
        with Pool(a.workers, maxtasksperchild=2) as pool:
            for _, rn, ln, ev, st in pool.imap(work, jobs):
                m = np.empty(len(ln), dtype=np.int64)
                for i, (c, w, t) in enumerate(ln):
                    # refused lines are kept as a count per reason; their text is not needed again
                    key = json.dumps(c, ensure_ascii=False) if c is not None else "\0" + t
                    if key not in ids:
                        ids[key] = len(out); out.append((c, w))
                    m[i] = ids[key]
                if len(ev):
                    ev[:, 0] += len(runs); ev[:, 1] = m[ev[:, 1]]
                runs += rn; evs.append(ev); stat.update(st)
        ev = np.concatenate(evs)
        repos = sorted({r[0] for r in runs}); ri = {r: i for i, r in enumerate(repos)}
        models = sorted({r[2] for r in runs}); inst = {x: i for i, x in enumerate(sorted({r[1] for r in runs}))}
        np.savez_compressed(os.path.join(a.out, ds + ".npz"),
                            run=ev[:, 0].astype(np.int32), line=ev[:, 1].astype(np.int32), notfound=ev[:, 2].astype(bool), kind=ev[:, 3].astype(np.int8),
                            run_repo=np.array([ri[r[0]] for r in runs], np.int32), run_inst=np.array([inst[r[1]] for r in runs], np.int32),
                            run_model=np.array([models.index(r[2]) for r in runs], np.int8), run_ok=np.array([r[3] for r in runs]),
                            repos=np.array(repos), models=np.array(models))
        with open(os.path.join(a.out, ds + "_lines.jsonl.gz"), "wb") as raw, gzip.GzipFile("", "wb", 6, raw, mtime=0) as z:
            for c, w in out:
                z.write((json.dumps(c if c is not None else w, ensure_ascii=False) + "\n").encode("utf-8", "surrogatepass"))
        print(json.dumps({"dataset": ds, "runs": len(runs), "repos": len(repos), "instances": len(inst), "events": len(ev),
                          "distinct_lines": len(out), "steps": dict(stat)}), flush=True)


if __name__ == "__main__":
    main()
