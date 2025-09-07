#!/usr/bin/env python3
# ""fetch_wdi_to_csv.py — v2 (robust fetcher)""
import argparse, time, sys, requests, pandas as pd
WB_API = "https://api.worldbank.org/v2"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "SADI-Fetcher/2.0 (+https://worldbank.org)"})
RATE_DELAY = 0.25
ISO3_MAP = {
    "Azerbaijan": "AZE", "Hungary": "HUN", "Turkey": "TUR", "Georgia": "GEO", "Kazakhstan": "KAZ",
    "Poland": "POL", "Austria": "AUT", "Germany": "DEU", "France": "FRA", "Italy": "ITA",
    "Spain": "ESP", "Portugal": "PRT", "Czech Republic": "CZE", "Slovakia": "SVK", "Romania": "ROU",
    "Bulgaria": "BGR", "Croatia": "HRV", "Slovenia": "SVN", "Lithuania": "LTU", "Latvia": "LVA",
    "Estonia": "EST", "Finland": "FIN", "Sweden": "SWE", "Norway": "NOR", "Denmark": "DNK",
    "Netherlands": "NLD", "Belgium": "BEL", "Switzerland": "CHE", "United Kingdom": "GBR", "Ireland": "IRL",
    "United States": "USA", "Canada": "CAN", "Japan": "JPN", "Korea, Rep.": "KOR", "Singapore": "SGP",
    "Brazil": "BRA", "India": "IND", "China": "CHN", "South Africa": "ZAF",
}
def backoff_get(url, max_retries=4, timeout=60):
    delay=0.5
    for i in range(max_retries):
        try:
            r=SESSION.get(url,timeout=timeout); r.raise_for_status(); return r
        except requests.RequestException:
            if i==max_retries-1: raise
            time.sleep(delay); delay*=2
def fetch_series(code, iso3_list, start_year, end_year):
    base=f"{WB_API}/country/{';'.join(iso3_list)}/indicator/{code}?date={start_year}:{end_year}&format=json&per_page=20000"
    r=backoff_get(base); data=r.json()
    if not isinstance(data,list) or len(data)<2 or data[1] is None:
        return pd.DataFrame(columns=["countryiso3code","date","value"])
    pages=data[0].get("pages",1)
    rows=[]
    def add(items):
        for it in items or []:
            rows.append({"countryiso3code":it.get("countryiso3code"),
                         "date":int(it["date"]) if it.get("date") else None,
                         "value":it.get("value")})
    add(data[1])
    for p in range(2,pages+1):
        url=base+f"&page={p}"; time.sleep(RATE_DELAY)
        r=backoff_get(url); add(r.json()[1])
    return pd.DataFrame(rows)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--start",type=int,default=2010)
    ap.add_argument("--end",type=int,default=2023)
    ap.add_argument("--out",type=str,default="sadi_values_39countries.csv")
    ap.add_argument("--countries",type=str,default="sadi_countries_39.csv")
    ap.add_argument("--catalog",type=str,default="sadi_indicator_catalog_wdi.csv")
    a=ap.parse_args()
    countries=pd.read_csv(a.countries); 
    catalog = pd.read_csv(a.catalog, skipinitialspace=True)
    catalog.columns = catalog.columns.str.strip()

    iso_map={c:ISO3_MAP[c] for c in countries["Country"] if c in ISO3_MAP}
    iso_list=list(iso_map.values())
    frames=[]
    for _,row in catalog.iterrows():
        code=str(row["WDI_Code"]).strip(); name=row["Indicator"]; src=row.get("Source","WDI")
        print(f"[INFO] {code} — {name}")
        df=fetch_series(code, iso_list, a.start, a.end)
        inv={v:k for k,v in iso_map.items()}
        df["Country"]=df["countryiso3code"].map(inv)
        df["Year"]=df["date"]; df["Indicator"]=name
        df["WDI_Code"]=code; df["Source"]=src
        df=df[["Country","Year","Indicator","WDI_Code","Source","value"]].rename(columns={"value":"Value"})
        frames.append(df); time.sleep(RATE_DELAY)
    out=pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["Country", "Year", "Indicator", "WDI_Code", "Source", "Value"])
    out.sort_values(["Country", "Indicator", "Year"], inplace=True)
    out.to_csv(a.out, index=False); print(f"[DONE] Saved {a.out} (rows={len(out)})")
if __name__=="__main__": main()
