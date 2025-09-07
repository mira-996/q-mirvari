#!/usr/bin/env python3
import sys, numpy as np, pandas as pd
DIGITAL_PILLARS=["A","B","C","D","E"]
PILLAR_WEIGHTS={"A":0.22,"B":0.25,"C":0.22,"D":0.13,"E":0.18}
CATALOG = {
    "IT.NET.USER.ZS":      {"pillar":"B","direction":"↑"},  # Internet users
    "IT.NET.BBND.P2":      {"pillar":"A","direction":"↑"},  # Fixed broadband
    "IT.CEL.SETS.P2":      {"pillar":"A","direction":"↑"},  # Mobile cellular
    "GB.XPD.RSDV.GD.ZS":   {"pillar":"C","direction":"↑"},  # R&D expenditure
    "BX.GSR.CCIS.ZS":      {"pillar":"C","direction":"↑"},  # ICT service exports  
    "EG.ELC.RNEW.ZS":      {"pillar":"GM","direction":"↑"}, # Renewables share
    "EG.EGY.PRIM.PP.KD":   {"pillar":"GM","direction":"↓"}, # Energy intensity
    "EN.ATM.CO2E.PP.GD.KD":{"pillar":"GM","direction":"↓"}, # CO2 per PPP GDP
    "NY.GDP.PCAP.CD":      {"pillar":"F","direction":"↑"},  # GDP per capita (aux)
}
def winsorize(s,lower=0.01,upper=0.99):
    s=pd.to_numeric(s,errors="coerce"); lo,hi=s.quantile(lower),s.quantile(upper)
    return s.clip(lower=lo,upper=hi)
def normalize(df):
    out,diags=[],[]
    for code,g in df.groupby("WDI_Code"):
        vals=pd.to_numeric(g["Value"],errors="coerce")
        w=winsorize(vals); mn,mx=(w.min(),w.max()) if w.notna().sum() else (np.nan,np.nan)
        base=vals.copy(); 
        try: base.loc[w.index]=w
        except Exception: pass
        norm=pd.Series(np.nan,index=g.index)
        if pd.notna(mn) and pd.notna(mx) and mx>mn:
            if g["Direction"].iloc[0]=="↑": norm=100*(base-mn)/(mx-mn)
            else: norm=100*(mx-base)/(mx-mn)
        gg=g.copy(); gg["Value_normalized"]=norm; out.append(gg)
        diags.append({"WDI_Code":code,"Indicator":g["Indicator"].iloc[0],
                      "Direction":g["Direction"].iloc[0],"Min_used":mn,"Max_used":mx,
                      "Count":vals.notna().sum()})
    return pd.concat(out, ignore_index=True), pd.DataFrame(diags)
def main(path):
    raw=pd.read_csv(path)
    raw["Pillar"]=raw["WDI_Code"].map(lambda c:CATALOG.get(c,{}).get("pillar"))
    raw["Direction"]=raw["WDI_Code"].map(lambda c:CATALOG.get(c,{}).get("direction"))
    raw=raw[raw["Pillar"].notna()].copy()
    norm,diags=normalize(raw)
    piv=(norm.groupby(["Country","Year","Pillar"])["Value_normalized"].mean()
             .reset_index().rename(columns={"Value_normalized":"PillarScore"}))
    digital=(piv[piv["Pillar"].isin(DIGITAL_PILLARS)]
               .pivot(index=["Country","Year"],columns="Pillar",values="PillarScore"))
    for p in DIGITAL_PILLARS:
        if p not in digital.columns: digital[p]=np.nan

    w=pd.Series(PILLAR_WEIGHTS)
    # denom=w.where(~digital[w.index].isna()).sum()

    # ---- Weighted DI (row-wise denominator accounting for NaNs)

aligned = digital[w.index]                          # columns A..E in weight order
weight_mask = aligned.notna().astype(float)         # 1 where value exists, else 0
denom = (weight_mask * w).sum(axis=1)               # sum of available weights per row
num   = aligned.mul(w, axis=1).sum(axis=1)          # weighted sum of available pillars

digital["DI"] = np.where(denom > 0, num / denom, np.nan)
# fallback: if everything is missing, try simple mean (still NaN if nothing exists)
needs_fill = digital["DI"].isna()
digital.loc[needs_fill, "DI"] = aligned.mean(axis=1)[needs_fill]

    digital["DI"]=(digital[w.index]*w.values).sum(axis=1)/denom
    digital.loc[digital["DI"].isna(),"DI"]=digital.loc[digital["DI"].isna(),DIGITAL_PILLARS].mean(axis=1)
    gm=(piv[piv["Pillar"]=="GM"].groupby(["Country","Year"])["PillarScore"].mean().rename("GM"))
    out=digital.join(gm,how="left")
    out["SADI_plus"]=out["DI"]
    out.loc[out["GM"].notna(),"SADI_plus"]=0.8*out["DI"]+0.2*out["GM"]
    econ=(piv[piv["Pillar"]=="F"].groupby(["Country","Year"])["PillarScore"].mean().rename("ECON"))
    out=out.join(econ,how="left").reset_index()
    gdp=(norm[norm["WDI_Code"]=="NY.GDP.PCAP.KD"][["Country","Year","Value","Value_normalized"]]
         .groupby(["Country","Year"],as_index=False).mean(numeric_only=True)
         .rename(columns={"Value":"GDPpc_raw","Value_normalized":"GDPpc_norm"}))
    out=out.merge(gdp,on=["Country","Year"],how="left")
    norm.to_csv("sadi_normalized.csv",index=False)
    diags.to_csv("diagnostics.csv",index=False)
    out.to_csv("sadi_scores.csv",index=False)
    print("Saved: sadi_normalized.csv, diagnostics.csv, sadi_scores.csv")
if __name__=="__main__":
    if len(sys.argv)<2:
        print("Usage: python compute_sadi.py <values_csv_path>"); raise SystemExit(1)
    main(sys.argv[1])
