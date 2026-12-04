import sys, numpy as np, pandas as pd
pd.set_option("display.width",250); pd.set_option("display.max_rows",500)
D=pd.read_parquet(sys.argv[1]); IS=D[D.time<"2019-01-01"]
Rs=["R_safety","R_tp1","R_tp1.5","R_tp2","R_tp3","R_tp2_sf","R_tp2_be1"]
print("ALL IS mean R by tf:"); print(IS.groupby("tf")[Rs].mean().round(3)); print(IS.groupby(["tf","sym"])[Rs].mean().round(3))
cat=[c for c in IS.columns if c.startswith("al_")]+["touches","hour"]
for col in cat:
    if col=="hour":
        g=IS.assign(b=(IS.hour//4)*4).groupby(["tf","b"])
    elif col=="al_mom20":
        g=IS.assign(b=pd.qcut(IS[col],5,duplicates="drop")).groupby(["tf","b"],observed=True)
    else:
        g=IS.groupby(["tf",IS[col].clip(upper=6) if col=="touches" else IS[col]])
    print("\n==",col); print(pd.concat([g.size().rename("n"),g[Rs].mean().round(3)],axis=1))
for col in ["stop_atr","adx","atr_rel","span","wait","sf_slope_atr"]:
    g=IS.assign(b=pd.qcut(IS[col],5,duplicates="drop")).groupby(["tf","b"],observed=True)
    print("\n==",col); print(pd.concat([g.size().rename("n"),g[Rs].mean().round(3)],axis=1))
