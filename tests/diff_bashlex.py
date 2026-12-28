"""Differential test: parse() against bashlex (a port of bash's own parser) on logged command lines.
usage: diff_bashlex.py <raw parquet> <row group> <sample>     prints JSON counts and up to 12 disagreements"""
import json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bashlex, bashlex.errors
import pyarrow.parquet as pq
from allowmine.shellcmd import parse
from allowmine.extract import swe_steps, oh_steps


def commands(src):
    """Simple commands by bashlex, or None if a construct we refuse occurs."""
    out, bad = [], []

    def walk(n):
        k = n.kind
        if k == "command":
            w = []
            for p in n.parts:
                if p.kind == "word":
                    if any(q.kind in ("commandsubstitution", "processsubstitution") for q in p.parts): bad.append(1)
                    w.append(p.word)
                elif p.kind == "assignment": bad.append(1)
                elif p.kind == "redirect":
                    t = p.output.word if hasattr(p.output, "word") else p.output
                    if not (p.type in (">", ">>", "&>", "&>>") and t == "/dev/null") and not (p.type == ">&" and str(t).isdigit()) : bad.append(1)
            if w: out.append(tuple(w))
        elif k in ("list", "pipeline"):
            for p in n.parts: walk(p)
        elif k in ("operator", "pipe"): pass
        else: bad.append(1)
    for t in bashlex.parse(src): walk(t)
    return None if bad else out


path, g, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
ds = "openhands" if "openhands" in path else "sweagent"
L = set()
for b in pq.ParquetFile(path).iter_batches(batch_size=64, row_groups=[g], columns=["trajectory"]):
    for r in b.to_pylist():
        L |= {x for k, x, _ in (swe_steps if ds == "sweagent" else oh_steps)(r["trajectory"]) if k == "shell"}
    if len(L) > 6 * n: break
L = sorted(L); random.Random(0).shuffle(L); L = L[:n]
c = dict(ds=ds, n=0, both=0, both_same=0, same_but_backslash=0, ours_only=0, theirs_only=0, neither=0, oracle_error=0); ex = []
for s in L:
    ours = parse(s)[0]; c["n"] += 1
    try: th = commands(s)
    except Exception: c["oracle_error"] += 1; continue
    if ours is None and th is None: c["neither"] += 1
    elif ours is None: c["theirs_only"] += 1
    elif th is None: c["ours_only"] += 1; ex.append(("ours only", s[:140]))
    else:
        c["both"] += 1
        if ours == th: c["both_same"] += 1
        elif [[w.replace('\\', '') for w in x] for x in ours] == [[w.replace('\\', '') for w in x] for x in th]: c["same_but_backslash"] += 1   # bashlex drops backslashes bash keeps inside double quotes
        else: ex.append(("differ", s[:140], [a for a in ours if a not in th][:2], [a for a in th if a not in ours][:2]))
print(json.dumps(c)); [print("  ", e) for e in ex[:12]]
