import sys, json, itertools, pandas as pd, numpy as np
from multiprocessing import Pool
from backtest import backtest, metrics
SYMS=["xauusd","eurusd","gbpjpy","usdchf"]
def job(args):
    sym,tf,p,end,start=args
    try:
        m=metrics(backtest(sym,tf,p,start=start,end=end))
    except Exception as e:
        return None
    m["cfg"]=json.dumps(p,sort_keys=True); return m
def evaluate(cfgs, tfs=("1H","4H"), start=None, end="2019-01-01", procs=2):
    jobs=[(s,tf,p,end,start) for p in cfgs for tf in tfs for s in SYMS]
    with Pool(procs) as pool: res=[r for r in pool.map(job,jobs,chunksize=4) if r]
    return pd.DataFrame(res)
def summarize(d):
    g=d.groupby(["cfg","TF"]).agg(PF=("PF","mean"),PFmin=("PF","min"),WR=("WinPct","mean"),DD=("MaxDD","max"),
        TPM=("PerMonth","mean"),Ret=("TotalReturn","mean"),Score=("Score","mean")).reset_index()
    return g.sort_values("Score",ascending=False)
if __name__=="__main__":
    base=json.loads(sys.argv[1]); grid=json.loads(sys.argv[2])
    keys=list(grid); cfgs=[]
    for vals in itertools.product(*[grid[k] for k in keys]):
        p=dict(base); p.update(dict(zip(keys,vals))); cfgs.append(p)
    d=evaluate(cfgs)
    s=summarize(d)
    pd.set_option("display.width",300); pd.set_option("display.max_colwidth",200)
    # shorten cfg to varied keys
    s["cfg"]=s["cfg"].apply(lambda c: {k:json.loads(c)[k] for k in keys})
    print(s.head(int(sys.argv[3]) if len(sys.argv)>3 else 30).to_string())
