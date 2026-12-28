import sys,random,itertools; sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import allow_pilot as m
from collections import Counter
rng=random.Random(3); bad=0; n=0
for t in range(300):
    V="abc"; cs=[tuple(rng.choice(V) for _ in range(rng.randint(1,3))) for _ in range(rng.randint(2,5))]
    runs=[(str(rng.randint(0,2)),0,[("x",[c]) for c in cs])]; P=[("g",tuple(rng.choice(V) for _ in range(rng.randint(1,3)))) for _ in range(4)]
    lam,mu=rng.choice([.5,5,20,60]),rng.choice([.01,3])
    N={c[:k] for c in cs for k in range(1,len(c)+1)}|{c+(None,) for c in cs}
    def val(R): return 100*sum(m.ok(c,R) for c in cs)/len(cs)-lam*sum(m.ok(p,R) for _,p in P)-mu*len(R)
    if len(N)>13: continue
    b=max(val(set(R)) for k in range(len(N)+1) for R in itertools.combinations(N,k)); n+=1; bad+=abs(b-val(m.mine(runs,P,lam,mu,1)))>1e-9
print("brute-force cases",n,"mismatches",bad)
