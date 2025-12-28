import matplotlib.pyplot as plt
import pandas as pd
from datetime import timedelta
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.lines import Line2D
import pandas as pd
from mplfinance.original_flavor import candlestick_ohlc
import mplfinance as mpf


def _periods_per_day_from_index(index):
    if len(index) < 2:
        return 1.0
    # use median delta to be robust to occasional gaps
    deltas = pd.Series(index.to_series().diff().dt.total_seconds().dropna())
    if deltas.empty:
        return 1.0
    median_sec = deltas.median()
    if median_sec <= 0:
        return 1.0
    return 86400.0 / median_sec

def moving_average(df, window):
    return df['Close'].rolling(window=window).mean()

def exponential_moving_average(df, window):
    return df['Close'].ewm(span=window, adjust=False).mean()

def advanced_ema(df, length=150, source='Close', smoothing_line='SMA', smoothing_length=9, offset=0):
    
    # Step 1: Calculate the standard EMA on the source price
    ema_series = df[source].ewm(span=length, adjust=False).mean()
    
    # Step 2: Apply the second smoothing pass on the EMA line itself
    if smoothing_line.upper() == 'SMA':
        # Apply a Simple Moving Average to the EMA series
        smoothed_ema = ema_series.rolling(window=smoothing_length).mean()
    else:
        # Default to no extra smoothing if type is not recognized
        smoothed_ema = ema_series
        
    # Step 3: Apply the offset (shift the data along the time axis)
    # An offset of 0 means no shift is applied
    offset_ema = smoothed_ema.shift(offset)
    
    return offset_ema

def calculate_rsi(df, window=14, window_is_days=False):
    df = df.copy()
    if window_is_days:
        ppf = _periods_per_day_from_index(df.index)
        window = max(1, int(round(window * ppf)))
    delta = df['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    df['RSI'] = rsi
    return df

def calculate_macd(df, fast=12, slow=26, signal=9, prefix='MACD', windows_are_days=False):
    df = df.copy()
    if windows_are_days:
        ppf = _periods_per_day_from_index(df.index)
        fast = max(1, int(round(fast * ppf)))
        slow = max(1, int(round(slow * ppf)))
        signal = max(1, int(round(signal * ppf)))

    df['Close'] = pd.to_numeric(df['Close'], errors='coerce')
    ema_fast = df['Close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    macd_signal = macd_line.ewm(span=signal, adjust=False).mean()
    macd_hist = macd_line - macd_signal

    df[f'{prefix}_line'] = macd_line
    df[f'{prefix}_signal'] = macd_signal
    df[f'{prefix}_hist'] = macd_hist
    return df

def calculate_atr(df, window=14):
    """
    Calculate Average True Range (ATR)
    ATR is a volatility indicator commonly used for stop loss and take profit
    """
    df = df.copy()
    
    # Calculate True Range
    df['H-L'] = df['High'] - df['Low']
    df['H-PC'] = abs(df['High'] - df['Close'].shift())
    df['L-PC'] = abs(df['Low'] - df['Close'].shift())
    df['TR'] = df[['H-L', 'H-PC', 'L-PC']].max(axis=1)
    
    # Calculate ATR (using exponential moving average)
    df['ATR'] = df['TR'].ewm(span=window, adjust=False).mean()
    
    # Drop intermediate columns
    df.drop(['H-L', 'H-PC', 'L-PC', 'TR'], axis=1, inplace=True)
    
    return df

def calculate_adx(df, window=14):
    """
    Calculate Average Directional Index (ADX)
    ADX measures trend strength (0-100 scale)
    """
    df = df.copy()
    
    # Calculate Plus and Minus Directional Movement
    df['Up'] = df['High'].diff()
    df['Down'] = -df['Low'].diff()
    
    # Apply conditions for positive directional movement
    df['Plus_DM'] = 0.0
    df.loc[(df['Up'] > df['Down']) & (df['Up'] > 0), 'Plus_DM'] = df['Up']
    
    # Apply conditions for negative directional movement
    df['Minus_DM'] = 0.0
    df.loc[(df['Down'] > df['Up']) & (df['Down'] > 0), 'Minus_DM'] = df['Down']
    
    # Calculate True Range
    df['H-L'] = df['High'] - df['Low']
    df['H-PC'] = abs(df['High'] - df['Close'].shift())
    df['L-PC'] = abs(df['Low'] - df['Close'].shift())
    df['TR'] = df[['H-L', 'H-PC', 'L-PC']].max(axis=1)
    
    # Calculate smoothed directional movements and true range
    df['Plus_DM_smooth'] = df['Plus_DM'].ewm(span=window, adjust=False).mean()
    df['Minus_DM_smooth'] = df['Minus_DM'].ewm(span=window, adjust=False).mean()
    df['TR_smooth'] = df['TR'].ewm(span=window, adjust=False).mean()
    
    # Calculate Directional Indicators
    df['Plus_DI'] = 100 * (df['Plus_DM_smooth'] / df['TR_smooth'].replace(0, 1))
    df['Minus_DI'] = 100 * (df['Minus_DM_smooth'] / df['TR_smooth'].replace(0, 1))
    
    # Calculate DX
    df['DX'] = 100 * abs(df['Plus_DI'] - df['Minus_DI']) / (df['Plus_DI'] + df['Minus_DI']).replace(0, 1)
    
    # Calculate ADX (smoothed DX)
    df['ADX'] = df['DX'].ewm(span=window, adjust=False).mean()
    
    # Drop intermediate columns
    df.drop(['Up', 'Down', 'Plus_DM', 'Minus_DM', 'H-L', 'H-PC', 'L-PC', 'TR',
             'Plus_DM_smooth', 'Minus_DM_smooth', 'TR_smooth', 'Plus_DI', 'Minus_DI', 'DX'], 
            axis=1, inplace=True)
    
    return df

def detect_crossovers(df, indicator1='50MDA', indicator2='150MDA'):
    df['diff'] = df[indicator1] - df[indicator2]
    df['sign'] = df['diff'].apply(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
    column_name = f'{indicator1}_vs_{indicator2}_crossover'
    df[column_name] = df['sign'].diff()
    return df

def get_last_crossover(df, selected_symbol, indicator1='50MDA', indicator2='150MDA'):
    last_crossover = df[df[f'{indicator1}_vs_{indicator2}_crossover'] != 0].tail(1)
    if not last_crossover.empty:
        date = last_crossover.index[0].strftime("%Y-%m-%d")
        if last_crossover[f'{indicator1}_vs_{indicator2}_crossover'].iloc[0] == 2:   # went from -1 to +1
            return f"Golden Cross on {date}: {indicator1} crossed ABOVE {indicator2} for {selected_symbol}"
        elif last_crossover[f'{indicator1}_vs_{indicator2}_crossover'].iloc[0] == -2:  # went from +1 to -1
            return f"Death Cross on {date}: {indicator1} crossed BELOW {indicator2} for {selected_symbol}"
    return f"No crossover found in the given period for {selected_symbol}."

def is_crossover_recent(df, days=1, indicator1='50MDA', indicator2='150MDA'):
    cutoff_date = df.index.max() - timedelta(days=days)
    recent_crossovers = df[(df.index >= cutoff_date) & (df[f'{indicator1}_vs_{indicator2}_crossover'] != 0)]
    return not recent_crossovers.empty


def plot_indicators_with_crossovers(
    df,
    indicators=None,
    indicator_pairs=None,
    title="Candlestick Chart with Indicators",
    save_path="foo.png"
):
    import numpy as np

    if indicators is None:
        indicators = []
    if indicator_pairs is None:
        indicator_pairs = []

    # defensive copy and ensure datetime index
    df = df.copy()
    if not pd.api.types.is_datetime64_any_dtype(df.index):
        try:
            df.index = pd.to_datetime(df.index, unit='s')
        except Exception:
            df.index = pd.to_datetime(df.index, errors='coerce')
    df = df[df.index.notna()]

    # Use only last 180 rows
    # plot_df = df.tail(90).copy()
    if df.index.empty:
        print("No data to plot (empty index).")
        return None
    end_date = df.index.max()
    start_date = end_date - pd.DateOffset(months=3)
    plot_df = df.loc[(df.index >= start_date) & (df.index <= end_date)].copy()
    if plot_df.empty:
        print("No data to plot (last 3 months empty).")
        return None


    if plot_df.empty:
        print("No data to plot (last 180 rows empty).")
        return None

    # Required OHLC present in the subset
    required_cols = ['Open', 'High', 'Low', 'Close']
    for col in required_cols:
        if col not in plot_df.columns:
            raise ValueError(f"DataFrame must contain '{col}' column")

    # prepare case-insensitive column lookup
    cols_lc = {c.lower(): c for c in plot_df.columns}

    # detect RSI presence
    rsi_col = cols_lc.get('rsi')

    # detect MACD presence (support both lowercase and prefixed variants)
    macd_line_col = cols_lc.get('macd_line') or cols_lc.get('macdline') or cols_lc.get('macd')
    macd_signal_col = cols_lc.get('macd_signal') or cols_lc.get('macdsignal')
    macd_hist_col = cols_lc.get('macd_hist') or cols_lc.get('macdhist') or cols_lc.get('macd_histogram')

    macd_present = bool(macd_line_col or macd_signal_col or macd_hist_col)

    # Filter indicators that exist on the subset (preserve requested order)
    valid_indicators = [ind for ind in indicators if ind in plot_df.columns]
    add_plots = []

    # color assignment
    default_colors = ['blue', 'red', 'green', 'magenta', 'cyan', 'orange', 'brown']
    color_map = {}
    for ind in valid_indicators:
        u = ind.upper()
        if u == '50MDA':
            color_map[ind] = 'blue'
        elif u == '150MDA':
            color_map[ind] = 'red'
        elif u == '50EMA':
            color_map[ind] = 'green'
        elif u == '150EMA':
            color_map[ind] = 'red'
        elif u == 'RSI':
            color_map[ind] = 'orange'
        elif u == 'MACD_LINE':
            color_map[ind] = 'red'
        elif u == 'MACD_SIGNAL':
            color_map[ind] = 'green'
        else:
            for c in default_colors:
                if c not in color_map.values():
                    color_map[ind] = c
                    break
            else:
                color_map[ind] = 'black'

    # Plot moving average indicators (main panel)
    for ind in valid_indicators:
        if ind.upper() == 'RSI' or ind.upper() in ['MACD_LINE', 'MACD_SIGNAL', 'MACD_HIST']:
            continue
        add_plots.append(mpf.make_addplot(plot_df[ind], panel=0, ylabel='', color=color_map.get(ind, None)))
    # RSI panel addplot
    if rsi_col and (rsi_col in plot_df.columns):
        if pd.api.types.is_numeric_dtype(plot_df[rsi_col]):
            rsi_present = True
            color_map.setdefault('RSI', 'orange')
            rsi_series = plot_df[rsi_col].astype(float)
            add_plots.append(
                mpf.make_addplot(rsi_series, panel=1, color=color_map.get('RSI', 'orange'), ylabel='RSI'),
            )
            # horizontal lines
            line70 = pd.Series(70, index=plot_df.index)
            line30 = pd.Series(30, index=plot_df.index)
            add_plots.append(mpf.make_addplot(line70, panel=1, type='line', linestyle='--', color='red'))
            add_plots.append(mpf.make_addplot(line30, panel=1, type='line', linestyle='--', color='green'))
    # MACD panel addplots (panel index depends on RSI presence)
    macd_panel_index = 1 if not rsi_present else 2
    if macd_present:
        # pick actual column names from lookup
        macd_line_col_real = cols_lc.get('macd_line') or cols_lc.get('macdline') or cols_lc.get('macd')
        macd_signal_col_real = cols_lc.get('macd_signal') or cols_lc.get('macdsignal')
        macd_hist_col_real = cols_lc.get('macd_hist') or cols_lc.get('macdhist') or cols_lc.get('macd_histogram')
        macd_lines=[macd_line_col_real, macd_signal_col_real]
        # plot MACD line & signal if available
        if macd_line_col_real and macd_line_col_real in plot_df.columns:
            add_plots.append(mpf.make_addplot(plot_df[macd_line_col_real].astype(float), panel=macd_panel_index, color='red', ylabel='MACD'))
            color_map.setdefault(macd_line_col_real, 'red')
        if macd_signal_col_real and macd_signal_col_real in plot_df.columns:
            add_plots.append(mpf.make_addplot(plot_df[macd_signal_col_real].astype(float), panel=macd_panel_index, color='green'))
            color_map.setdefault(macd_signal_col_real, 'green')
        # histogram as bar
        if macd_hist_col_real and macd_hist_col_real in plot_df.columns:
            add_plots.append(mpf.make_addplot(plot_df[macd_hist_col_real].astype(float), panel=macd_panel_index, type='bar', color='gray', alpha=0.8))

    # Define marker shapes for crossovers
    marker_shapes = ['^', 'v', 'o', 's', 'D', 'P', '*', 'X']
    marker_index = 0

    # Add crossover markers for each pair on main panel
    for ind1, ind2 in indicator_pairs:
        crossover_col = f"{ind1}_vs_{ind2}_crossover"
        if crossover_col not in plot_df.columns:
            print(f"Warning: Crossover column '{crossover_col}' not found. Skipping this pair.")
            marker_index += 2
            continue

        golden = plot_df[plot_df[crossover_col] == 2]
        death = plot_df[plot_df[crossover_col] == -2]

        up_marker = marker_shapes[marker_index % len(marker_shapes)]
        down_marker = marker_shapes[(marker_index + 1) % len(marker_shapes)]

        golden_color = 'purple'
        death_color = 'black'
        color_map[f'{ind1}_vs_{ind2}_golden'] = golden_color
        color_map[f'{ind1}_vs_{ind2}_death'] = death_color

        if not golden.empty:
            ev = pd.Series(data=np.nan, index=plot_df.index)
            ev.loc[golden.index] = golden['Close'].values
            add_plots.append(
                mpf.make_addplot(ev, panel=0, type='scatter', marker=up_marker, markersize=50,
                                 color=golden_color,
                                #label=f"{ind1} ABOVE {ind2} (Golden)"
                                 )
            )
        if not death.empty:
            ev = pd.Series(data=np.nan, index=plot_df.index)
            ev.loc[death.index] = death['Close'].values
            add_plots.append(
                mpf.make_addplot(ev, panel=0, type='scatter', marker=down_marker, markersize=50,
                                 color=death_color, 
                                 #label=f"{ind1} BELOW {ind2} (Death)"
                                 )
            )

        marker_index += 2

    # determine panel ratios
    if rsi_present and macd_present:
        panel_ratios = (3, 1, 1)
    elif rsi_present or macd_present:
        panel_ratios = (3, 1)
    else:
        panel_ratios = (1,)

    
    # Plot with mplfinance and return figure to save
    fig, axlist = mpf.plot(
        plot_df,
        type='candle',
        style='yahoo',
        title=title,
        addplot=add_plots if add_plots else None,
        volume=False,
        figsize=(12, 8 if (rsi_present or macd_present) else 6),
        tight_layout=True,
        show_nontrading=False,
        ylabel='Price',
        panel_ratios=panel_ratios,
        returnfig=True,
        warn_too_much_data=len(plot_df)
    )

    # small info box showing which color represents which indicator
    # info_lines = []
    # for k, v in color_map.items():
    #     info_lines.append(f"{k}: {v}")
    # info_text = "\n".join(info_lines)
    # fig.text(0.1, 0.9, info_text, fontsize=8, bbox=dict(facecolor='white', alpha=0.8, edgecolor='gray'))


    ax_main = axlist[0] if isinstance(axlist, (list, tuple)) else axlist
    # build legend handles / labels from color_map, skip internal crossover keys
    legend_handles = []
    legend_labels = []
    for k, v in color_map.items():
        if isinstance(k, str) and ('_vs_' in k):
            continue
        # small line handle
        legend_handles.append(Line2D([0], [0], color=v, lw=3))
        legend_labels.append(k)
    if legend_handles:
        ax_main.legend(legend_handles, legend_labels,
                       loc='upper left', bbox_to_anchor=(0.01, 0.99),
                       fontsize=8, framealpha=0.85, handlelength=1.5, handletextpad=0.6)

    
    fig.savefig(save_path, bbox_inches='tight')
    plt.close(fig)

    print(f"Plotted indicators: {valid_indicators}")
    print(f"Plotted crossovers for pairs: {indicator_pairs}")
    print(f"Saved chart to {save_path}")
    return title



