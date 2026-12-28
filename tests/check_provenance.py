"""How often is a line counted as running agent-written code right? Both harnesses print the working directory after each
command, so on a sample of runs the script's absolute path can be compared with the absolute paths the agent wrote.
usage: python tests/check_provenance.py <raw dir> [runs per collection, default 2000]"""
import collections, glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pyarrow.parquet as pq
from allowmine.extract import INTERP, RUNNERS, oh_steps, runs_code, swe_steps
from allowmine.shellcmd import parse, written_files

raw, N = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2000
CWD = re.compile(r"\((?:Current directory): ([^)\n]*)\)|\[Current working directory: ([^\]\n]*)\]")
MISSING = re.compile(r"can't open file|No such file or directory")


def target(c):
    """The script a simple command runs, or None."""
    if INTERP.match(c[0]) or c[0] in ("source", "."): return next((a for a in c[1:] if not a.startswith("-")), None)
    return c[0] if "/" in c[0] else None


def batches(ds):
    files = sorted(glob.glob(os.path.join(raw, ds, "*.parquet"))); n = 0
    parts = [(p, g) for p in files for g in range(pq.ParquetFile(p).metadata.num_row_groups)]
    for p, g in parts[:: max(1, len(parts) // 10)][:10]:                       # ten row groups spread over the collection
        for i, b in enumerate(pq.ParquetFile(p).iter_batches(batch_size=N // 20, row_groups=[g], columns=["trajectory"])):
            if i == 2: break
            yield from b.to_pylist()


for ds, steps in (("sweagent", swe_steps), ("openhands", oh_steps)):
    n = collections.Counter()
    for r in batches(ds):
        n["runs"] += 1; created, edited, absolute, cur, cwd = set(), set(), set(), None, None
        for kind, x, obs in steps(r["trajectory"]):
            m = CWD.findall(obs); after = (m[-1][0] or m[-1][1]) if m else cwd
            here = lambda p, d: os.path.normpath(os.path.join(d or "/?", p))
            if kind == "editor":
                op, p = x
                if op in ("create", "create_path"): created.add(p); cur = p; absolute.add(here(p, after))
                elif op == "open" and p and not p.isdigit(): cur = p
                elif op == "edit" and cur and cur not in created: edited.add(cur); absolute.add(here(cur, after))
                elif op == "edit_path" and p not in created: edited.add(p); absolute.add(p)
            elif kind == "shell":
                cmds, _ = parse(x); d = cwd; tested = False
                for c in cmds or []:
                    if c[0] == "cd" and len(c) > 1: d = here(c[1], d); continue
                    k = runs_code(c, created, edited)
                    if k in (1, 2):
                        n["counted"] += 1; t = target(c)
                        same = t is not None and here(t, d) in absolute
                        n["same absolute path"] += same; n["reply: file missing"] += bool(MISSING.search(obs[:3000])) and not same
                        n["same path but reply: missing"] += same and bool(re.search(r"can't open file", obs[:3000]))
                    elif k == 4 and any(here(a.split("::")[0], d) in absolute for a in c[1:] if not a.startswith("-")): tested = True
                    if c[0] in ("pip", "pip3") and "install" in c: n["pip install"] += 1
                n["lines"] += cmds is not None; n["project code or tests on an agent-written file"] += tested
                for p in written_files(x): created.add(p); absolute.add(here(p, d))
            cwd = after
    print(ds, dict(n), "| share of counted lines whose absolute path the agent wrote: %.1f%%" % (100 * n["same absolute path"] / n["counted"]))
