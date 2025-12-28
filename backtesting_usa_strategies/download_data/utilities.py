from telegram import Bot, error
from telegram.request import HTTPXRequest
import pandas as pd
import asyncio
import os

def delete_all_files_in_directory(directory_path):
    if not os.path.isdir(directory_path):
        print(f"Error: Directory '{directory_path}' does not exist.")
        return

    for root, dirs, files in os.walk(directory_path):
        for file in files:
            file_path = os.path.join(root, file)
            try:
                os.remove(file_path)
                print(f"Deleted: {file_path}")
            except OSError as e:
                print(f"Error deleting {file_path}: {e}")


async def send_to_telegram(token, chat_id, message, image_path, max_retries: int = 5, timeout: int = 120):
    if isinstance(message, pd.DataFrame):
        message = message.to_string()
    request = HTTPXRequest(connect_timeout=timeout, read_timeout=timeout)
    bot = Bot(token=token, request=request)

    for attempt in range(1, max_retries + 1):
        try:
            print(f"Attempt {attempt} to send message...")

            await bot.send_message(chat_id=chat_id, text=str(message))
            with open(image_path, "rb") as img:
                await bot.send_photo(chat_id=chat_id, photo=img)

            print("Message + image successfully sent!")
            break

        except error.RetryAfter as exc:
            wait_time = int(exc.retry_after)
            print(f"Flood control triggered. Waiting {wait_time} seconds...")
            await asyncio.sleep(wait_time)

        except error.TimedOut:
            backoff = min(2 ** attempt, 60)
            print(f"Timed out. Retrying in {backoff} seconds...")
            await asyncio.sleep(backoff)

        except Exception as exc:
            print(f"Unexpected error: {exc}")
            break

    try:
        await bot.close()
    except:
        pass


async def notify_two_chats(token, chat_id_1, chat_id_2, message, image_path):
    await send_to_telegram(token, chat_id_1, message, image_path)
    await asyncio.sleep(5)
    await send_to_telegram(token, chat_id_2, message, image_path)



def candles_to_df(candles):
    if not candles:
        return pd.DataFrame(columns=['Open', 'High', 'Low', 'Close', 'Volume'])

    # If already a DataFrame-like, coerce
    if isinstance(candles, pd.DataFrame):
        df = candles.copy()
    else:
        # Build DataFrame depending on the inner structure
        first = None
        if isinstance(candles, (list, tuple)) and len(candles) > 0:
            first = candles[0]
        # case: list of lists/tuples
        if isinstance(first, (list, tuple)):
            # support rows with 6 or more items
            # expected positions: 0:timestamp, 1:Open, 2:High, 3:Low, 4:Close, 5:Volume, 6:OpenInterest (optional)
            max_len = max(len(row) if isinstance(row, (list, tuple)) else 0 for row in candles)
            cols = ['timestamp', 'Open', 'High', 'Low', 'Close', 'Volume']
            if max_len >= 7:
                cols.append('OpenInterest')
            # ensure each row is same length by truncating/padding with None
            normalized = []
            for row in candles:
                if not isinstance(row, (list, tuple)):
                    normalized.append(row)
                    continue
                r = list(row[:len(cols)])  # truncate if longer
                if len(r) < len(cols):
                    r += [None] * (len(cols) - len(r))
                normalized.append(r)
            df = pd.DataFrame(normalized, columns=cols)
        # case: list of dicts
        elif isinstance(first, dict):
            df = pd.DataFrame(candles)
        else:
            # fallback: try to coerce generically
            df = pd.DataFrame(candles)

    # Normalize common column names to consistent names
    col_map = {}
    for col in df.columns:
        lc = str(col).lower()
        if lc in ('ts', 'timestamp', 'time', 'date', 'datetime'):
            col_map[col] = 'timestamp'
        elif lc in ('open',):
            col_map[col] = 'Open'
        elif lc in ('high',):
            col_map[col] = 'High'
        elif lc in ('low',):
            col_map[col] = 'Low'
        elif lc in ('close', 'last'):
            col_map[col] = 'Close'
        elif lc in ('volume', 'vol'):
            col_map[col] = 'Volume'
        elif lc in ('openinterest', 'open_interest', 'oi'):
            col_map[col] = 'OpenInterest'
    if col_map:
        df = df.rename(columns=col_map)

    # Parse timestamp -> DatetimeIndex
    # Handle ISO strings first, then ms ints, then seconds
    if 'timestamp' in df.columns:
        ts = df['timestamp']
        # If values are strings like "2025-09-24T10:30:00"
        if ts.dtype == object or pd.api.types.is_string_dtype(ts):
            df['Date'] = pd.to_datetime(ts, errors='coerce', utc=False)
            # if parsing failed for all, try removing 'T' or alternate formats
            if df['Date'].isna().all():
                df['Date'] = pd.to_datetime(ts.str.replace('T', ' '), errors='coerce')
        else:
            # numeric: try milliseconds first, then seconds
            df['Date'] = pd.to_datetime(ts, unit='ms', errors='coerce')
            if df['Date'].isna().all():
                df['Date'] = pd.to_datetime(ts, unit='s', errors='coerce')

        # drop rows where timestamp failed to parse
        df = df[df['Date'].notna()].copy()
        df = df.set_index('Date')
        # drop original timestamp column to avoid confusion
        if 'timestamp' in df.columns:
            df = df.drop(columns=['timestamp'])
    else:
        # try a Date column or index coercion
        if 'Date' in df.columns:
            df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
            df = df[df['Date'].notna()].set_index('Date')
        else:
            # coerce existing index if possible
            try:
                idx = pd.to_datetime(df.index, errors='coerce')
                if not idx.isna().all():
                    df.index = idx
            except Exception:
                pass

    # Ensure OHLCV numeric where present
    for col in ['Open', 'High', 'Low', 'Close', 'Volume', 'OpenInterest']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    # Sort ascending by datetime
    if not df.index.empty:
        df = df.sort_index()

    # Keep only desired columns (Open,High,Low,Close,Volume,OpenInterest if present)
    keep = [c for c in ['Open', 'High', 'Low', 'Close', 'Volume', 'OpenInterest'] if c in df.columns]
    df = df[keep]

    return df

def get_all_trading_symbols(groww):
    instruments_df = groww.get_all_instruments()
    df = pd.DataFrame(instruments_df)
    equity_df = df.loc[df["segment"] == "CASH"].copy() 
    equity_df = equity_df[["trading_symbol", "segment", "exchange"]]
    equity_df.loc[:, "selected"] = "N"
    output_file = "symbols_list.csv"
    equity_df.to_csv(output_file, index=False)
    return equity_df

def get_seleted_trading_symbols(file_path="indian_symbols_list.csv"):
    df = pd.read_csv(file_path)
    selected_symbols = df.loc[df["selected"] == "Y", "trading_symbol"].tolist()
    return selected_symbols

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

def create_image_folder_structure(base_dir="images"):
    subfolders = ["indian_stock_plots", "us_stock_plots"]
    
    for sub in subfolders:
        folder_path = os.path.join(base_dir, sub)
        os.makedirs(folder_path, exist_ok=True)
        print(f"Ensured folder exists: {folder_path}")
        
def fetch_polygon_regular_session(rows):
    """
    Convert Polygon aggregates into a clean OHLCV dataframe
    and filter ONLY regular trading hours (09:30–16:00 ET).
    """
    # Use the shared helper to normalize various candle/list/dict shapes
    df = candles_to_df(rows)

    # If nothing parsed, return empty df with expected columns
    if df.empty:
        return df

    # Ensure timezone awareness: polygon aggs timestamps are in ms UTC
    # If index is naive, localize to UTC; if already tz-aware, convert to UTC first
    try:
        if df.index.tz is None:
            df = df.tz_localize("UTC")
        else:
            df = df.tz_convert("UTC")
    except Exception:
        # If localization fails, attempt a safer approach: cast index to UTC datetimes
        df.index = pd.to_datetime(df.index, utc=True, errors='coerce')
        df = df[df.index.notna()]

    # Convert UTC → US/Eastern market timezone
    df = df.tz_convert("America/New_York")

    # Filter: keep only REGULAR SESSION (09:30–16:00 ET)
    df = df.between_time("09:30", "16:00")

    return df