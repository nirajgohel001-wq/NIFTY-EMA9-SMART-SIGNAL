
import os
import re
import requests
import pandas as pd
from datetime import datetime

# Latest 7 trading sessions only
KEEP_SESSIONS = 7

SOURCES = {
    "nifty": {
        "repo": "technovusin/nifty50-historical-data",
        "prefix": "NIFTY50_1min_"
    },
    "banknifty": {
        "repo": "technovusin/banknifty-historical-data",
        "prefix": "BANKNIFTY_1min_"
    },
    "sensex": {
        "repo": "technovusin/sensex-historical-data",
        "prefix": "SENSEX_1min_"
    }
}

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

def get_recent_csv_urls(repo, prefix):
    current_year = datetime.now().year
    years = [current_year, current_year - 1]
    files = []

    for year in years:
        url = (
            f"https://api.github.com/repos/{repo}"
            f"/contents/1min/{year}"
        )

        response = requests.get(
            url, headers=HEADERS, timeout=30
        )
        response.raise_for_status()

        for item in response.json():
            name = item.get("name", "")
            if name.startswith(prefix) and name.endswith(".csv"):
                files.append(item["download_url"])

    # Download only the latest two monthly CSV files
    return sorted(files)[-2:]


def fetch_instrument(name, config):
    urls = get_recent_csv_urls(
        config["repo"], config["prefix"]
    )

    if not urls:
        raise RuntimeError(f"No CSV files found for {name}")

    frames = []

    for url in urls:
        response = requests.get(
            url, headers=HEADERS, timeout=60
        )
        response.raise_for_status()

        from io import StringIO
        df = pd.read_csv(StringIO(response.text))

        required = [
            "Timestamp", "Open", "High",
            "Low", "Close", "Volume"
        ]

        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(
                f"{name}: Missing columns: {missing}"
            )

        frames.append(df[required])

    data = pd.concat(frames, ignore_index=True)

    data["Timestamp"] = pd.to_datetime(
        data["Timestamp"], errors="coerce"
    )

    for col in ["Open", "High", "Low", "Close", "Volume"]:
        data[col] = pd.to_numeric(
            data[col], errors="coerce"
        )

    data = data.dropna(
        subset=["Timestamp", "Open", "High", "Low", "Close"]
    )

    data = data.drop_duplicates(
        subset=["Timestamp"], keep="last"
    ).sort_values("Timestamp")

    # Keep latest 7 trading dates, not 7 calendar days
    trading_dates = sorted(
        data["Timestamp"].dt.date.unique()
    )[-KEEP_SESSIONS:]

    data = data[
        data["Timestamp"].dt.date.isin(trading_dates)
    ]

    os.makedirs("data", exist_ok=True)

    output = f"data/{name}_1min.csv"
    data.to_csv(output, index=False)

    print(
        f"{name.upper()}: {len(data)} candles saved "
        f"to {output}"
    )


def main():
    for name, config in SOURCES.items():
        fetch_instrument(name, config)

    print("All 1-minute CSV files updated successfully.")


if __name__ == "__main__":
    main()
  
