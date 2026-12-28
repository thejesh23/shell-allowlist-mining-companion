"""Keep only the pilot's runs (SWE-agent shard 00 = the first 6,670 runs) for smoke tests, and list its repositories.
usage: python -m allowmine.pilot_subset <derived dir> <out dir>"""
import shutil, sys
import numpy as np
src, dst = sys.argv[1:3]
z = dict(np.load(src + "/sweagent.npz")); k = z["run"] < 6670
for f in ("run", "line", "notfound", "kind"): z[f] = z[f][k]
np.savez_compressed(dst + "/sweagent.npz", **z)
shutil.copy(src + "/sweagent_lines.jsonl.gz", dst)
r = sorted({str(z["repos"][i]).lower() for i in z["run_repo"][:6670]})
open(dst + "/pilot_repos.txt", "w").write("\n".join(r) + "\n"); print(len(r), "pilot repositories")
