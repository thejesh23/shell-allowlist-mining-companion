import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from allowmine.lists import codex, crush, qwen, roo
T = [  # command, codex, crush, qwen, roo (expected from reading the upstream sources)
    ("ls -la", 1, 1, 1, 0), ("cat a", 1, 0, 1, 0), ("find . -name x", 1, 0, 1, 0), ("find . -exec sh ;", 0, 0, 0, 0), ("find . -delete", 0, 0, 0, 0),
    ("git log --oneline", 1, 1, 1, 1), ("git diff --output=x", 0, 0, 0, 1), ("git push", 0, 0, 0, 0), ("git branch -D x", 0, 0, 0, 0), ("git branch", 1, 1, 1, 0),
    ("git -c a=b log", 0, 0, 0, 0), ("sed -n 1,5p f", 1, 0, 1, 0), ("sed -i s/a/b/ f", 0, 0, 0, 0), ("python a.py", 0, 0, 0, 0), ("pwd", 1, 1, 1, 0),
    ("grep -rn x .", 1, 0, 1, 0), ("rm x", 0, 0, 0, 0), ("env", 0, 1, 0, 0), ("env sh", 0, 0, 0, 0), ("head -5", 1, 0, 1, 0), ("awk {print} f", 0, 0, 1, 0),
    ("awk BEGIN{system(1)}", 0, 0, 0, 0), ("sed 1e f", 0, 0, 0, 0), ("git grep -Osh x", 0, 0, 0, 0), ("git status", 1, 1, 1, 0), ("rg --pre=x y", 0, 0, 0, 0),
    ("git log --ext-d", 1, 0, 1, 1), ("git diff --out=x", 1, 0, 1, 1), ("git grep -nOless x", 0, 0, 1, 0), ("git grep -rn x", 0, 1, 1, 0)]
for s, *want in T:
    c = tuple(s.split())
    got = [int(f(c)) for f in (codex, crush, qwen, roo)]
    assert got == want, (s, got, want)
print("ports: %d commands x 4 lists pass" % len(T))
