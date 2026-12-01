import sys, json, itertools, numpy as np, pandas as pd
from multiprocessing import Pool
from backtest import SPECS, COMM_RATE
from signals import label_partial
from partial_study import signals_for, stats
from features import bar_features
pd.set_option("display.width",260)
FEAT={}
def feats(sym,tf):
    if (sym,tf) not in FEAT: FEAT[(sym,tf)]=bar_features(sym,tf)
    return FEAT[(sym,tf)]
EX=[(1.0,0.5,3,False,0),(1.0,0.5,0,False,3.0),(0.75,0.5,3,False,0),(1.5,0.5,3,False,0)]
def job(args):
    tf,p=args
    rows=[]
    allr={i:[] for i in range(len(EX))}; alli=[]
    for sym in ["xauusd","eurusd","gbpjpy","usdchf"]:
        df,(o,h,l,c,atr),s=signals_for(sym,tf,p)
        bar,d,sl,brk,tch,span,slope,sfok,sfia,sfy0,sfsl,sfib=s
        F=feats(sym,tf).iloc[bar]
        top="htf_1D_ema" if tf=="1H" else "htf_1W_ema"
        m=(np.sign(F[top].values)*d==1)&(F.e50_vs_e200.values*d==1)
        bar,d,sl,sfok,sfia,sfy0,sfsl=bar[m],d[m],sl[m],sfok[m],sfia[m],sfy0[m],sfsl[m]
        sp=SPECS[sym]; ep=np.where(d==1,o[bar+1]+sp["spread"],o[bar+1]); comm=2*COMM_RATE*ep/np.abs(ep-sl)
        IS=df.index[bar]<pd.Timestamp("2019-01-01",tz="UTC"); alli.append(IS)
        for i,(a,b,cc,us,tr) in enumerate(EX):
            r,_=label_partial(o,h,l,c,bar,d,sl,sp["spread"],sp["slip"],a,b,cc,us,sfok,sfia,sfy0,sfsl,True,tr,atr,5000)
            allr[i].append(r-comm)
    IS=np.concatenate(alli)
    for i in range(len(EX)):
        r=np.concatenate(allr[i]); A=stats(r[IS]); B=stats(r[~IS])
        rows.append(dict(cfg=json.dumps(p),exit=str(EX[i]),n_is=A["n"],tpm=round(A["n"]/4/168,2),WR_is=A["WR"],PF_is=A["PF"],WR_oos=B["WR"],PF_oos=B["PF"],ER_is=A["ER"],ER_oos=B["ER"]))
    return rows
if __name__=="__main__":
    tf=sys.argv[1]; grid=json.loads(sys.argv[2])
    keys=list(grid); cfgs=[dict(mode=int(sys.argv[3]) if len(sys.argv)>3 else 1,**dict(zip(keys,v))) for v in itertools.product(*grid.values())]
    for c in cfgs:
        if "piv" in c: c["piv_l"]=c["piv_r"]=c.pop("piv")
    for tf_ in [tf]:
        for s in ["xauusd","eurusd","gbpjpy","usdchf"]: feats(s,tf_)
    with Pool(2) as pool: res=sum(pool.map(job,[(tf,c) for c in cfgs]),[])
    R=pd.DataFrame(res); R.to_csv(f"param_{tf}.csv",index=False)
    print(R.sort_values("PF_is",ascending=False).head(30).to_string())
