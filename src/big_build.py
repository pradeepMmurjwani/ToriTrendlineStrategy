"""Signal-level dataset for all symbols with many stop/exit variants (research only)."""
import sys, json, numpy as np, pandas as pd
from multiprocessing import Pool
from backtest import SPECS, COMM_RATE
from signals import label_partial
from partial_study import signals_for
from features import bar_features
SYMS=["xauusd","eurusd","gbpusd","usdjpy","usdchf","usdcad","audusd","nzdusd","eurgbp","gbpjpy","gbpchf","chfjpy"]
SLV={"swing":None,"retest0.5":0.5,"retest1":1.0}
# tp1, frac, tp2, safety, trail_atr, max_bars
EXITS={"tp1":(1,1,0,False,0,5000),"tp1.5":(1.5,1,0,False,0,5000),"tp2":(2,1,0,False,0,5000),
 "p1_2":(1,.5,2,False,0,5000),"p1_3":(1,.5,3,False,0,5000),"p0.5_2":(.5,.5,2,False,0,5000),
 "p1_tr2":(1,.5,0,False,2.0,5000),"p1_tr3":(1,.5,0,False,3.0,5000),"p0.7_tr3":(.7,.5,0,False,3.0,5000),
 "tp1_t24":(1,1,0,False,0,24),"p1_3_t48":(1,.5,3,False,0,48),"tp0.7":(0.7,1,0,False,0,5000)}
def one(a):
    sym,tf,mode=a
    p=dict(mode=mode)
    df,(o,h,l,c,atr),s=signals_for(sym,tf,p)
    bar,d,sl,brk,tch,span,slope,sfok,sfia,sfy0,sfsl,sfib=s
    ok=bar+1<len(c); bar,d,sl,brk,tch,span=bar[ok],d[ok],sl[ok],brk[ok],tch[ok],span[ok]
    sfok,sfia,sfy0,sfsl=sfok[ok],sfia[ok],sfy0[ok],sfsl[ok]
    F=bar_features(sym,tf).iloc[bar].reset_index(drop=True)
    X=pd.DataFrame(dict(sym=sym,tf=tf,mode=mode,bar=bar,dir=d,touches=tch,span=span,wait=bar-brk,time=df.index[bar]))
    X=pd.concat([X,F],axis=1); sp=SPECS[sym]
    for vn,k in SLV.items():
        slv=sl if k is None else np.where(d==1,l[bar]-k*atr[bar],h[bar]+sp["spread"]+k*atr[bar])
        ep=np.where(d==1,o[bar+1]+sp["spread"],o[bar+1]); dist=np.abs(ep-slv)
        X[f"stopatr_{vn}"]=dist/atr[bar]; comm=2*COMM_RATE*ep/dist
        for en,(a1,fr,a2,us,tr,mb) in EXITS.items():
            r,_=label_partial(o,h,l,c,bar,d,slv,sp["spread"],sp["slip"],a1,fr,a2,us,sfok,sfia,sfy0,sfsl,True,tr,atr,mb)
            X[f"R|{vn}|{en}"]=(r-comm).astype(np.float32)
    top=("htf_4H_ema","htf_1D_ema") if tf=="1H" else ("htf_1D_ema","htf_1W_ema")
    X["al_mid"]=np.sign(X[top[0]])*X.dir; X["al_top"]=np.sign(X[top[1]])*X.dir
    X["al_ltf"]=X.e50_vs_e200*X.dir; X["al_c200"]=X.c_vs_e200*X.dir
    X["al_slope"]=X["htf_1D_e50slope" if tf=="1H" else "htf_1W_e50slope"]*X.dir
    X["al_tl"]=X["tl_1D" if tf=="1H" else "tl_1W"]*X.dir
    X["al_mom"]=X.mom20*X.dir
    return X
if __name__=="__main__":
    jobs=[(s,tf,m) for tf in ["1H","4H"] for m in [0,1] for s in SYMS]
    for s in SYMS: pass
    with Pool(2) as pool: parts=pool.map(one,jobs)
    D=pd.concat(parts,ignore_index=True); D.to_parquet("big.parquet")
    print(D.groupby(["tf","mode"]).size())
