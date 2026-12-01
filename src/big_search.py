import itertools, numpy as np, pandas as pd
pd.set_option("display.width",280); pd.set_option("display.max_colwidth",70); pd.set_option("display.max_rows",200)
D=pd.read_parquet("big.parquet")
tz="UTC"; T1=pd.Timestamp("2015-01-01",tz=tz); T2=pd.Timestamp("2019-01-01",tz=tz)
F={
 "top":lambda X:X.al_top>0, "mid":lambda X:X.al_mid>0, "ltf":lambda X:X.al_ltf>0, "c200":lambda X:X.al_c200>0,
 "slope":lambda X:X.al_slope>0, "tl":lambda X:X.al_tl>0, "ctr_top":lambda X:X.al_top<0,
 "adx<20":lambda X:X.adx<20, "adx>25":lambda X:X.adx>25, "atr_lo":lambda X:X.atr_rel<0.9, "atr_hi":lambda X:X.atr_rel>1.1,
 "LDN":lambda X:X.hour.between(7,11), "NY":lambda X:X.hour.between(12,16), "Asia":lambda X:(X.hour<7)|(X.hour>=21),
 "no_mon":lambda X:X.dow!=0, "no_fri":lambda X:X.dow!=4,
 "t4":lambda X:X.touches>=4, "quick":lambda X:X.wait<=2, "long_line":lambda X:X.span>=80,
 "mom+":lambda X:X.al_mom>1.5, "mom-":lambda X:X.al_mom<0.5, "tight":lambda X:X.stopatr_swing<3,
}
rcols=[c for c in D.columns if c.startswith("R|")]
rows=[]
for (tf,mode),X in D.groupby(["tf","mode"]):
    X=X.reset_index(drop=True); R=np.nan_to_num(X[rcols].values.astype(np.float64))
    Rp=np.clip(R,0,None); Rn=-np.clip(R,None,0); W=(R>0).astype(float)
    per={"tr":(X.time<T1).values,"va":((X.time>=T1)&(X.time<T2)).values,"te":(X.time>=T2).values}
    months={"tr":120,"va":48,"te":94}
    masks={k:f(X).values for k,f in F.items()}
    names=list(F)
    combos=[()]+[(a,) for a in names]+list(itertools.combinations(names,2))+list(itertools.combinations(names,3))
    for cmb in combos:
        m=np.ones(len(X),bool)
        for k in cmb: m&=masks[k]
        st={}
        for p,pm in per.items():
            mm=(m&pm).astype(float); n=mm.sum()
            st[p]=(n,(mm@W)/max(n,1)*100,(mm@Rp)/np.maximum(mm@Rn,1e-9),(mm@R)/max(n,1))
        if st["tr"][0]<120 or st["va"][0]<48: continue   # >=1 trade/month portfolio-wide
        ok=(st["tr"][1]>50)&(st["va"][1]>50)&(st["tr"][2]>1.5)&(st["va"][2]>1.5)
        for j in np.where(ok)[0]:
            rows.append(dict(tf=tf,mode=mode,filters="+".join(cmb) or "-",exit=rcols[j],
              n_tr=int(st["tr"][0]),tpm=round(st["tr"][0]/120,2),WR_tr=round(st["tr"][1][j],1),PF_tr=round(st["tr"][2][j],2),
              WR_va=round(st["va"][1][j],1),PF_va=round(st["va"][2][j],2),n_va=int(st["va"][0]),
              WR_te=round(st["te"][1][j],1),PF_te=round(st["te"][2][j],2),n_te=int(st["te"][0]),ER_te=round(st["te"][3][j],3)))
Rr=pd.DataFrame(rows); Rr.to_csv("big_search.csv",index=False)
print("passing train+val:",len(Rr))
if len(Rr):
    Rr["minPF"]=Rr[["PF_tr","PF_va"]].min(axis=1)
    print(Rr.sort_values("minPF",ascending=False).drop(columns=["WR_te","PF_te","n_te","ER_te"]).head(30).to_string())
