from dotenv import load_dotenv
import os
import sys
from datetime import datetime, timedelta
import pytz
import time
from utilities import fetch_polygon_regular_session
from massive import RESTClient
import pandas as pd

def load_environment():
    load_dotenv(dotenv_path="cred.env")
    required_vars = ["poligon_api_key"]
    missing = [var for var in required_vars if not os.getenv(var)]
    if missing:
        print(f"Missing environment variables: {', '.join(missing)}")
        sys.exit(1)  
    else:
        print("Environment variables loaded successfully.")

def download_data(client, ticker= 'SPX'):
    # client = RESTClient(api_key=poligon_api_key)
    # US stocks alerts
    # for csv_file in us_stock_list_csv:
    result=""
    cst_timezone = pytz.timezone('America/Chicago')
    now_utc = datetime.now(pytz.utc)
    now_cst = now_utc.astimezone(cst_timezone)
    current_date_cst = now_cst.date()
    date_90_days_ago_cst = current_date_cst - timedelta(days=90)
    formatted_current_date = current_date_cst.strftime('%Y-%m-%d')
    formatted_date_90_days_ago = date_90_days_ago_cst.strftime('%Y-%m-%d')
    time.sleep(30) 
    print(f"Starting processing for {ticker}")
    aggs = []
    for a in client.list_aggs(ticker,
                30,
                "minute",
                formatted_date_90_days_ago,
                formatted_current_date,
                limit=50000,
            ):
        aggs.append(a)
    df = fetch_polygon_regular_session(aggs)


    ''' 1 yrs Data Download Code'''
    days_per_window = 45
    total_years = 1
    total_days_needed = total_years * 365
    # end_time starts as NOW
    end_dt = datetime.now(pytz.utc)

    # Loop until 5 years are covered
    all_data = []  # to accumulate in memory (optional)

    while total_days_needed > 0:
        start_dt = end_dt - timedelta(days=days_per_window)
        # Compare with timezone-aware now() to avoid mixing naive and aware datetimes
        utc_now = datetime.now(pytz.utc)
        if start_dt < utc_now - timedelta(days=total_years * 365):
            start_dt = utc_now - timedelta(days=total_years * 365)

        print(f"Fetching data from {start_dt.date()} to {end_dt.date()}")

        aggs = []
        for a in client.list_aggs(ticker,
                    30,
                    "minute",
                    start_dt.strftime('%Y-%m-%d'),
                    end_dt.strftime('%Y-%m-%d'),
                    limit=50000,
                ):
            aggs.append(a)
        window_df = fetch_polygon_regular_session(aggs)
        print(f"Fetched window {start_dt.date()} -> {end_dt.date()} -> rows: {len(window_df)}")
        if not window_df.empty:
            print(window_df.head(3))
        all_data.append(window_df)

        # Update for next iteration
        end_dt = start_dt
        total_days_needed -= days_per_window
        time.sleep(30) 
    # Concatenate windows and persist as Excel
    if all_data:
        all_df = pd.concat(all_data)
        # Ensure output directory exists
        os.makedirs('1_year_data', exist_ok=True)

        # Excel does not support timezone-aware datetimes — convert index to UTC and drop tz
        try:
            if isinstance(all_df.index, pd.DatetimeIndex):
                if all_df.index.tz is not None:
                    all_df.index = all_df.index.tz_convert('UTC').tz_localize(None)
                else:
                    all_df.index = pd.to_datetime(all_df.index)
        except Exception as e:
            print(f"Warning: failed to normalize datetimes: {e}")

        print(f"Saving {len(all_df)} rows to Excel (datetime tz info removed if present)")
        all_df.to_excel('1_year_data/all_data.xlsx')
    else:
        print("No data collected for 1 year window")
 

def main():
    load_environment()

    poligon_api_key = os.getenv("poligon_api_key")
    client = RESTClient(api_key=poligon_api_key)
    # Download data
    download_data(client, ticker='NVDA')

if __name__ == "__main__":
    main()
    print("Script completed successfully.")