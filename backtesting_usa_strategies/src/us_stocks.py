import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from indicators import *

def flatten_yf_dataframe(df, ticker=None):
    """
    Normalizes yfinance multi-index columns like ('Adj Close', 'AAPL')
    into flat columns ['Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume'].
    """
    if isinstance(df.columns, pd.MultiIndex):
        # Case: level 0 = Price, level 1 = Ticker
        if df.columns.names == ['Price', 'Ticker']:
            if ticker and ticker in df.columns.get_level_values('Ticker'):
                df = df.xs(ticker, level='Ticker', axis=1)
            else:
                # Flatten even if ticker not specified
                df.columns = df.columns.get_level_values('Price')
        else:
            # Generic flattening
            df.columns = [col[0] if len(col) > 1 else col for col in df.columns]
    else:
        # Already single level
        pass

    # Ensure column order (if all present)
    expected_cols = ['Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume']
    df = df[[col for col in expected_cols if col in df.columns]]
    return df


def fetch_data(ticker, start_date, end_date, interval):
    df = yf.download(
        ticker,
        start=start_date,
        end=end_date,
        interval=interval,
        auto_adjust=False,
        progress=False
    )
    return df

def fetch_us_stock_data(tickers=None):
    #tickers = ["AAPL", "MSFT", "GOOG"]   # list of tickers
    #tickers = ["META", "AMZN", "TSLA", "NVDA", "NFLX", "INTC", "AMD", "CSCO", "ADBE", "PYPL"] 
    end_date = datetime.today().date()
    start_date = end_date - timedelta(days=180)  # ~6 months
    interval = "1h"  # options: 1m, 2m, 5m, 15m, 1h, 1d, 1wk, 1mo

    for i in tickers:
        print(f"Fetching data for {i} from {start_date} to {end_date} with interval {interval}")
        df = fetch_data(i, start_date, end_date, interval)
        print(df.columns)
        df = flatten_yf_dataframe(df, ticker=i)
        print(df.columns)
        # df = candles_to_df(historical_data_response['candles'])
        df['50MDA'] = moving_average(df, 50*24)
        df['150MDA'] = moving_average(df, 150*24)
        df['50EMA'] = advanced_ema(df, 50)
        df['150EMA'] = advanced_ema(df, 150)
        df=calculate_rsi(df, window=14)
        df=calculate_macd(df, 12, 26, 9, 'macd')
        df=detect_crossovers(df, '50MDA', '150MDA')
        df=detect_crossovers(df, '50EMA', '150EMA')
        indicators = ['50EMA', '150EMA', 'RSI', 'MACD_LINE', 'MACD_SIGNAL']
        indicator_pairs = [('50EMA', '150EMA')]
        if is_crossover_recent(df, days=3   , indicator1='50EMA', indicator2='150EMA'):
            result = plot_indicators_with_crossovers(df, indicators, indicator_pairs, f'Candlestick Chart for {i}', save_path=f'../images/us_stock_plots/{i}.png')
        #result = plot_indicators_with_crossovers(df, indicators, indicator_pairs, f'Candlestick Chart for {i}', save_path=f'../images/us_stock_plots/{i}.png')

# if __name__ == "__main__":
#     fetch_us_stock_data()













































