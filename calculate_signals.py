
import io
import requests
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

SOURCES = {
    "NIFTY": {
        "repo": "nifty50-historical-data",
        "prefix": "NIFTY50"
    },
    "BANKNIFTY": {
        "repo": "banknifty-historical-data",
        "prefix": "BANKNIFTY"
    },
    "SENSEX": {
        "repo": "sensex-historical-data",
        "prefix": "SENSEX"
    }
}

HEADERS = {
    "User-Agent": "EMA9-SMMA9-Signal-Dashboard"
}


def get_latest_csv(repo, prefix):
    base = f"https://api.github.com/repos/technovusin/{repo}/contents"

    year = datetime.now(IST).year

    # Current year monthly files
    url = f"{base}/1min/{year}"
    response = requests.get(url, headers=HEADERS, timeout=30)

    if response.status_code == 200:
        files = response.json()
        csv_files = [
            f for f in files
            if f["name"].endswith(".csv")
            and f["name"].startswith(prefix + "_1min_")
        ]

        if csv_files:
            latest = sorted(csv_files, key=lambda x: x["name"])[-1]
            csv_url = latest["download_url"]
            data = requests.get(csv_url, timeout=60)
            data.raise_for_status()
            return pd.read_csv(io.BytesIO(data.content))

    # Fallback to previous year file
    old_year = year - 1
    filename = f"{prefix}_1min_{old_year}.csv"
    csv_url = (
        f"https://raw.githubusercontent.com/technovusin/"
        f"{repo}/main/1min/{old_year}/{filename}"
    )

    data = requests.get(csv_url, timeout=60)
    data.raise_for_status()
    return pd.read_csv(io.BytesIO(data.content))


def calculate_smma(series, period=9):
    values = series.astype(float)
    result = pd.Series(index=values.index, dtype=float)

    if len(values) < period:
        return result

    result.iloc[period - 1] = values.iloc[:period].mean()

    for i in range(period, len(values)):
        result.iloc[i] = (
            result.iloc[i - 1] * (period - 1) + values.iloc[i]
        ) / period

    return result


def build_timeframe(df, minutes):
    df = df.copy()
    df["Timestamp"] = pd.to_datetime(df["Timestamp"])
    df = df.sort_values("Timestamp")
    df = df.drop_duplicates(subset=["Timestamp"])

    df = df.set_index("Timestamp")

    candles = df.resample(
        f"{minutes}min",
        origin="start_day",
        offset="9h15min",
        label="left",
        closed="left"
    ).agg({
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last",
        "Epoch": "first"
    })

    counts = df["Close"].resample(
        f"{minutes}min",
        origin="start_day",
        offset="9h15min",
        label="left",
        closed="left"
    ).count()

    candles = candles[counts == minutes].dropna()
    candles = candles.reset_index()

    if candles.empty:
        return None

    candles["EMA9"] = candles["Close"].ewm(
        span=9, adjust=False
    ).mean()

    candles["SMMA9"] = calculate_smma(candles["Close"], 9)

    candles["Previous_EMA9"] = candles["EMA9"].shift(1)
    candles["Previous_SMMA9"] = candles["SMMA9"].shift(1)

    candles["Signal"] = "WAIT"

    buy = (
        (candles["Previous_EMA9"] <= candles["Previous_SMMA9"])
        & (candles["EMA9"] > candles["SMMA9"])
    )

    sell = (
        (candles["Previous_EMA9"] >= candles["Previous_SMMA9"])
        & (candles["EMA9"] < candles["SMMA9"])
    )

    candles.loc[buy, "Signal"] = "BUY CE"
    candles.loc[sell, "Signal"] = "BUY PE"

    candles["Trend"] = "BEARISH"
    candles.loc[
        candles["EMA9"] > candles["SMMA9"], "Trend"
    ] = "BULLISH"

    return candles


def main():
    all_signals = []

    for instrument, source in SOURCES.items():
        print(f"Fetching {instrument}...")

        try:
            df = get_latest_csv(
                source["repo"],
                source["prefix"]
            )

            required = [
                "Epoch", "Timestamp", "Open",
                "High", "Low", "Close"
            ]

            if not all(col in df.columns for col in required):
                raise ValueError("Required CSV columns missing")

            for timeframe in [6, 12]:
                result = build_timeframe(df, timeframe)

                if result is None or len(result) < 10:
                    print(f"{instrument} {timeframe}m: Insufficient data")
                    continue

                latest = result.iloc[-1]

                all_signals.append({
                    "Instrument": instrument,
                    "Timeframe": f"{timeframe}M",
                    "Timestamp": latest["Timestamp"],
                    "Close": latest["Close"],
                    "EMA9": latest["EMA9"],
                    "SMMA9": latest["SMMA9"],
                    "Trend": latest["Trend"],
                    "Signal": latest["Signal"]
                })

        except Exception as error:
            print(f"{instrument} ERROR: {error}")

    if all_signals:
        output = pd.DataFrame(all_signals)
        output.to_csv("signals.csv", index=False)
        print("signals.csv created successfully")
    else:
        raise RuntimeError("No signals generated")


if __name__ == "__main__":
    main()
  
