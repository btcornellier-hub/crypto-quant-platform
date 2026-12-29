"""Download Binance USD-M perpetual funding-rate history (8h) from data.binance.vision.
Output: user_data/data/funding/<COIN>_funding.feather with columns time (UTC), rate."""
import io, sys, zipfile
from pathlib import Path
import pandas as pd, requests

OUT = Path(__file__).resolve().parents[1] / "user_data" / "data" / "funding"
COINS = sys.argv[1:] or ["BTC", "ETH", "SOL", "XRP"]
START, END = "2020-01", (pd.Timestamp.now(tz="UTC").tz_localize(None).to_period("M") - 1).strftime("%Y-%m")

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for c in COINS:
        sym, parts = f"{c}USDT", []
        for m in pd.period_range(START, END, freq="M"):
            url = f"https://data.binance.vision/data/futures/um/monthly/fundingRate/{sym}/{sym}-fundingRate-{m}.zip"
            r = requests.get(url, timeout=60)
            if r.status_code != 200:
                continue
            z = zipfile.ZipFile(io.BytesIO(r.content))
            df = pd.read_csv(z.open(z.namelist()[0]))
            if "calc_time" not in df.columns:                      # older files have no header
                df = pd.read_csv(z.open(z.namelist()[0]), header=None, names=["calc_time", "funding_interval_hours", "last_funding_rate"])
            parts.append(pd.DataFrame({"time": pd.to_datetime(df["calc_time"], unit="ms", utc=True), "rate": df["last_funding_rate"].astype(float)}))
        d = pd.concat(parts).drop_duplicates("time").sort_values("time").reset_index(drop=True)
        d.to_feather(OUT / f"{c}_funding.feather")
        print(f"{c}: {d.time.min()} -> {d.time.max()}  rows={len(d)}  mean 8h rate {d.rate.mean():.5%}  annualised {d.rate.mean()*3*365:.1%}")

if __name__ == "__main__":
    main()
