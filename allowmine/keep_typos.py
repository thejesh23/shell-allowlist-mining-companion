"""Sensitivity input: the same tables with "command not found" lines kept. usage: python -m allowmine.keep_typos <derived> <out>"""
import os, shutil, sys
import numpy as np
src, dst = sys.argv[1:3]; os.makedirs(dst, exist_ok=True)
z = dict(np.load(src + "/sweagent.npz")); z["notfound"][:] = False
np.savez_compressed(dst + "/sweagent.npz", **z); shutil.copy(src + "/sweagent_lines.jsonl.gz", dst)
