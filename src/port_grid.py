import sys, json, itertools, numpy as np, pandas as pd
from multiprocessing import Pool
from backtest import backtest, metrics
SY=["xauusd","eurusd","gbpjpy","usdchf"]
def pooled(p, s, e):
    Rs=[]; dd=[]; months=0
    for sym in SY:
        r=backtest(sym,"1H",p,start=s,end=e); m=metrics(r); dd.append(m["MaxDD"]); Rs.append(r["trades"].R.values)
        months=(r["end"]-r["start"]).days/30.44
    R=np.concatenate(Rs); w=R[R>0].sum(); L=-R[R<=0].sum()
    return dict(WR=round((R>0).mean()*100,1),PF=round(w/L,2),ER=round(R.mean(),3),tpm=round(len(R)/months,2),DD=max(dd))
def job(p):
    a=pooled(p,None,"2019-01-01"); b=pooled(p,"2019-01-01",None)
    return dict(cfg=json.dumps({k:p[k] for k in KEYS}),**{k+"_is":v for k,v in a.items()},**{k+"_oos":v for k,v in b.items()})
base=json.loads(sys.argv[1]); grid=json.loads(sys.argv[2]); KEYS=list(grid)
cfgs=[dict(base,**dict(zip(KEYS,v))) for v in itertools.product(*grid.values())]
if __name__=="__main__":
    with Pool(2) as pool: res=pool.map(job,cfgs)
    R=pd.DataFrame(res); pd.set_option("display.width",260); pd.set_option("display.max_colwidth",90)
    print(R.sort_values("PF_is",ascending=False).head(25).to_string())
    R.to_csv("port_grid.csv",index=False)
