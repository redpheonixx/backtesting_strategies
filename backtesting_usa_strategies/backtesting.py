import pandas as pd
import datetime as dt
import pytz
from yaml import safe_load
from src.indicators import *
from src.utilities import *
import asyncio
from growwapi import GrowwAPI
import time
import pyotp
from dotenv import load_dotenv
import os
import sys 
from datetime import datetime, timedelta
import yfinance as yf
from flask import Flask, request # Import Flask
from massive import RESTClient
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side



def load_environment():
    load_dotenv(dotenv_path="cred.env")
    required_vars = ["telegram_token", "chat_id_1", "chat_id_2", "grow_api_key", "grow_secret", "poligon_api_key"]
    missing = [var for var in required_vars if not os.getenv(var)]
    if missing:
        print(f"Missing environment variables: {', '.join(missing)}")
        sys.exit(1)  
    else:
        print("Environment variables loaded successfully.")

def get_data(client, csv_file):
    result=""
    cst_timezone = pytz.timezone('America/Chicago')
    now_utc = datetime.now(pytz.utc)
    now_cst = now_utc.astimezone(cst_timezone)
    current_date_cst = now_cst.date()
    date_90_days_ago_cst = current_date_cst - timedelta(days=90)
    formatted_current_date = current_date_cst.strftime('%Y-%m-%d')
    formatted_date_90_days_ago = date_90_days_ago_cst.strftime('%Y-%m-%d')
    aggs = []
    for a in client.list_aggs(
        'AAPL',
        30,
        "minute",
        formatted_date_90_days_ago,
        formatted_current_date,
        limit=50000,
    ):
        aggs.append(a)
    df = fetch_polygon_regular_session(aggs)
    return df

def append_indicators(df):
    df['50MDA'] = moving_average(df, 50)
    df['150MDA'] = moving_average(df, 150)
    df['50EMA'] = advanced_ema(df, 50)
    df['150EMA'] = advanced_ema(df, 150)
    df=calculate_rsi(df, window=14)
    df=calculate_macd(df, 12, 26, 9, 'macd')
    df=calculate_atr(df, window=14)
    df=calculate_adx(df, window=14)
    df=detect_crossovers(df, '50EMA', '150EMA')
    df=detect_crossovers(df, 'macd_line', 'macd_signal')
    return df


class BacktestStrategy:
    """
    Backtesting strategy class with configurable parameters
    
    Entry Conditions:
    1. EMA 50 crosses above EMA 150
    2. MACD line crosses above signal line
    3. RSI between 45-60
    4. ADX > 25
    
    Exit Conditions:
    1. EMA 50 crosses below EMA 150
    2. MACD line crosses below signal line
    3. RSI above 70 and starts dropping
    
    Position Management:
    - Stop loss = entry - (2 * ATR)
    - Take profit = entry + (4 * ATR)
    - Risk per trade = 1% of account
    """
    
    def __init__(self, df, initial_capital=100000, risk_percent=1.0, atr_sl_multiplier=2.0, atr_tp_multiplier=4.0,
                 ema_fast=50, ema_slow=150, rsi_lower=45, rsi_upper=60, adx_threshold=25,
                 macd_fast=12, macd_slow=26, macd_signal=9):
        """
        Initialize backtesting strategy with configurable parameters
        
        Parameters:
        -----------
        df : pd.DataFrame
            DataFrame with OHLC data and indicators
        initial_capital : float
            Initial account capital
        risk_percent : float
            Risk percentage per trade (default 1%)
        atr_sl_multiplier : float
            ATR multiplier for stop loss (default 2)
        atr_tp_multiplier : float
            ATR multiplier for take profit (default 4)
        ema_fast : int
            Fast EMA period (default 50)
        ema_slow : int
            Slow EMA period (default 150)
        rsi_lower : float
            RSI lower threshold for entry (default 45)
        rsi_upper : float
            RSI upper threshold for exit (default 70)
        adx_threshold : float
            ADX threshold for strong trend (default 25)
        macd_fast : int
            MACD fast period
        macd_slow : int
            MACD slow period
        macd_signal : int
            MACD signal period
        """
        self.df = df.copy()
        self.initial_capital = initial_capital
        self.current_capital = initial_capital
        self.risk_percent = risk_percent
        self.atr_sl_multiplier = atr_sl_multiplier
        self.atr_tp_multiplier = atr_tp_multiplier
        
        # Indicator parameters
        self.ema_fast_col = f'{ema_fast}EMA'
        self.ema_slow_col = f'{ema_slow}EMA'
        self.rsi_lower = rsi_lower
        self.rsi_upper = rsi_upper
        self.adx_threshold = adx_threshold
        
        # Trade tracking
        self.trades = []
        self.in_position = False
        self.entry_index = None
        self.entry_price = None
        self.entry_time = None
        self.stop_loss = None
        self.take_profit = None
        self.position_size = None
        
        # Validate required columns
        self._validate_columns()
    
    def _validate_columns(self):
        """Validate that all required columns exist in DataFrame"""
        required = [self.ema_fast_col, self.ema_slow_col, 'RSI', 'macd_line', 'macd_signal', 'ATR', 'ADX', 'Close', 'High', 'Low']
        missing = [col for col in required if col not in self.df.columns]
        if missing:
            raise ValueError(f"Missing required columns: {missing}")
    
    def _check_entry_signal(self, current_idx):
        """
        Check if entry conditions are met
        
        Primary Entry Logic: EMA crossover + RSI filter (more flexible)
        
        Returns:
        --------
        bool : True if entry conditions are met
        """
        if current_idx < 2:  # Need at least 2 prior bars for crossover detection
            return False
        
        current = self.df.iloc[current_idx]
        prev = self.df.iloc[current_idx - 1]
        
        # Condition 1: EMA 50 crosses above EMA 150 (PRIMARY SIGNAL)
        ema_crossover = (prev[self.ema_fast_col] <= prev[self.ema_slow_col] and 
                        current[self.ema_fast_col] > current[self.ema_slow_col])
        
        # Condition 2: MACD line crosses above signal line (OPTIONAL CONFIRMATION)
        macd_crossover = (prev['macd_line'] <= prev['macd_signal'] and 
                         current['macd_line'] > current['macd_signal'])
        
        # Condition 3: RSI not in extreme conditions (FILTER)
        rsi_condition = self.rsi_lower <= current['RSI'] <= self.rsi_upper
        
        # Condition 4: ADX shows some trend (WEAK CONFIRMATION)
        adx_condition = current['ADX'] > self.adx_threshold
        
        # RELAXED ENTRY: EMA crossover + RSI filter is enough for entry signal
        # ADX and MACD are optional confirmations but not required
        return ema_crossover and rsi_condition
    
    def _check_exit_signal(self, current_idx):
        """
        Check if any exit conditions are met
        
        Returns:
        --------
        bool : True if any exit condition is met
        """
        if current_idx < 2:
            return False
        
        current = self.df.iloc[current_idx]
        prev = self.df.iloc[current_idx - 1]
        prev_prev = self.df.iloc[current_idx - 2]
        
        # Condition 1: EMA 50 crosses below EMA 150
        ema_exit = (prev[self.ema_fast_col] >= prev[self.ema_slow_col] and 
                   current[self.ema_fast_col] < current[self.ema_slow_col])
        
        # Condition 2: MACD line crosses below signal line
        macd_exit = (prev['macd_line'] >= prev['macd_signal'] and 
                    current['macd_line'] < current['macd_signal'])
        
        # Condition 3: RSI above 70 and starts dropping
        rsi_exit = (prev['RSI'] >= self.rsi_upper and current['RSI'] < prev['RSI'])
        
        return ema_exit or macd_exit or rsi_exit
    
    def _check_stop_loss(self, current_idx):
        """Check if stop loss has been hit"""
        current = self.df.iloc[current_idx]
        return current['Low'] <= self.stop_loss
    
    def _check_take_profit(self, current_idx):
        """Check if take profit has been hit"""
        current = self.df.iloc[current_idx]
        return current['High'] >= self.take_profit
    
    def _open_position(self, current_idx):
        """Open a long position"""
        current = self.df.iloc[current_idx]
        
        # Calculate position size based on risk
        risk_amount = self.current_capital * (self.risk_percent / 100)
        atr_value = current['ATR']
        
        if atr_value > 0:
            sl_distance = self.atr_sl_multiplier * atr_value
            self.position_size = risk_amount / sl_distance
        else:
            self.position_size = self.current_capital * 0.01  # Default 1% of capital
        
        self.entry_price = current['Close']
        self.entry_index = current_idx
        self.entry_time = current.name
        self.stop_loss = self.entry_price - (self.atr_sl_multiplier * current['ATR'])
        self.take_profit = self.entry_price + (self.atr_tp_multiplier * current['ATR'])
        self.in_position = True
    
    def _close_position(self, current_idx, exit_type='signal'):
        """Close the position and record the trade"""
        current = self.df.iloc[current_idx]
        exit_price = current['Close']
        exit_time = current.name
        
        # Determine actual exit price based on exit type
        if exit_type == 'stop_loss':
            exit_price = self.stop_loss
        elif exit_type == 'take_profit':
            exit_price = self.take_profit
        
        # Calculate P&L
        pnl = (exit_price - self.entry_price) * self.position_size
        pnl_percent = ((exit_price - self.entry_price) / self.entry_price) * 100
        
        # Update capital
        self.current_capital += pnl
        
        # Record trade
        trade = {
            'entry_time': self.entry_time,
            'entry_price': self.entry_price,
            'exit_time': exit_time,
            'exit_price': exit_price,
            'stop_loss': self.stop_loss,
            'take_profit': self.take_profit,
            'position_size': self.position_size,
            'pnl': pnl,
            'pnl_percent': pnl_percent,
            'exit_type': exit_type,
            'capital_after': self.current_capital
        }
        self.trades.append(trade)
        
        # Reset position
        self.in_position = False
        self.entry_index = None
        self.entry_price = None
        self.entry_time = None
        self.stop_loss = None
        self.take_profit = None
        self.position_size = None
    
    def run(self):
        """Run the backtest"""
        for idx in range(len(self.df)):
            if not self.in_position:
                # Check for entry signal
                if self._check_entry_signal(idx):
                    self._open_position(idx)
            else:
                # Check for exit conditions
                if self._check_stop_loss(idx):
                    self._close_position(idx, exit_type='stop_loss')
                elif self._check_take_profit(idx):
                    self._close_position(idx, exit_type='take_profit')
                elif self._check_exit_signal(idx):
                    self._close_position(idx, exit_type='signal')
    
    def get_results(self):
        """Get backtest results"""
        trades_df = pd.DataFrame(self.trades)
        
        if len(trades_df) == 0:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'win_rate': 0,
                'total_pnl': 0,
                'total_pnl_percent': 0,
                'avg_pnl': 0,
                'max_drawdown': 0,
                'final_capital': self.current_capital
            }
        
        winning_trades = len(trades_df[trades_df['pnl'] > 0])
        losing_trades = len(trades_df[trades_df['pnl'] <= 0])
        total_pnl = trades_df['pnl'].sum()
        total_pnl_percent = ((self.current_capital - self.initial_capital) / self.initial_capital) * 100
        
        # Calculate max drawdown
        cumulative_returns = (1 + trades_df['pnl_percent'] / 100).cumprod()
        running_max = cumulative_returns.expanding().max()
        drawdown = (cumulative_returns - running_max) / running_max * 100
        max_drawdown = drawdown.min()
        
        return {
            'total_trades': len(trades_df),
            'winning_trades': winning_trades,
            'losing_trades': losing_trades,
            'win_rate': (winning_trades / len(trades_df) * 100) if len(trades_df) > 0 else 0,
            'total_pnl': total_pnl,
            'total_pnl_percent': total_pnl_percent,
            'avg_pnl': trades_df['pnl'].mean(),
            'max_drawdown': max_drawdown,
            'final_capital': self.current_capital
        }
    
    def export_to_excel(self, filename='backtest_results.xlsx'):
        """Export trade results to Excel with formatting"""
        if len(self.trades) == 0:
            print("No trades to export!")
            return
        
        trades_df = pd.DataFrame(self.trades)
        
        # Create workbook
        wb = Workbook()
        
        # Summary sheet
        ws_summary = wb.active
        ws_summary.title = "Summary"
        
        results = self.get_results()
        
        # Define styles
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        title_font = Font(bold=True, size=12)
        center_alignment = Alignment(horizontal="center", vertical="center")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Summary data
        summary_data = [
            ["Strategy Backtest Results", ""],
            ["", ""],
            ["Total Trades", results['total_trades']],
            ["Winning Trades", results['winning_trades']],
            ["Losing Trades", results['losing_trades']],
            ["Win Rate (%)", f"{results['win_rate']:.2f}"],
            ["Total P&L ($)", f"{results['total_pnl']:.2f}"],
            ["Total P&L (%)", f"{results['total_pnl_percent']:.2f}"],
            ["Average P&L ($)", f"{results['avg_pnl']:.2f}"],
            ["Max Drawdown (%)", f"{results['max_drawdown']:.2f}"],
            ["Initial Capital ($)", f"{self.initial_capital:.2f}"],
            ["Final Capital ($)", f"{results['final_capital']:.2f}"],
        ]
        
        for row_idx, row_data in enumerate(summary_data, 1):
            for col_idx, value in enumerate(row_data, 1):
                cell = ws_summary.cell(row=row_idx, column=col_idx, value=value)
                if row_idx == 1:
                    cell.font = title_font
                cell.border = border
        
        # Adjust column widths
        ws_summary.column_dimensions['A'].width = 30
        ws_summary.column_dimensions['B'].width = 25
        
        # Trades sheet
        ws_trades = wb.create_sheet("Trades")
        
        # Headers
        headers = ['Entry Time', 'Entry Price', 'Exit Time', 'Exit Price', 'Stop Loss', 
                   'Take Profit', 'Position Size', 'P&L ($)', 'P&L (%)', 'Exit Type', 'Capital After']
        
        for col_idx, header in enumerate(headers, 1):
            cell = ws_trades.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center_alignment
            cell.border = border
        
        # Data rows
        for row_idx, trade in enumerate(trades_df.itertuples(index=False), 2):
            ws_trades.cell(row=row_idx, column=1, value=trade.entry_time).border = border
            ws_trades.cell(row=row_idx, column=2, value=trade.entry_price).border = border
            ws_trades.cell(row=row_idx, column=3, value=trade.exit_time).border = border
            ws_trades.cell(row=row_idx, column=4, value=trade.exit_price).border = border
            ws_trades.cell(row=row_idx, column=5, value=trade.stop_loss).border = border
            ws_trades.cell(row=row_idx, column=6, value=trade.take_profit).border = border
            ws_trades.cell(row=row_idx, column=7, value=trade.position_size).border = border
            
            pnl_cell = ws_trades.cell(row=row_idx, column=8, value=trade.pnl)
            pnl_cell.number_format = '$#,##0.00'
            pnl_cell.border = border
            
            pnl_pct_cell = ws_trades.cell(row=row_idx, column=9, value=trade.pnl_percent)
            pnl_pct_cell.number_format = '0.00"%"'
            pnl_pct_cell.border = border
            
            ws_trades.cell(row=row_idx, column=10, value=trade.exit_type).border = border
            
            capital_cell = ws_trades.cell(row=row_idx, column=11, value=trade.capital_after)
            capital_cell.number_format = '$#,##0.00'
            capital_cell.border = border
            
            # Color code P&L
            if trade.pnl > 0:
                pnl_cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
                pnl_pct_cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            else:
                pnl_cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
                pnl_pct_cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
        
        # Adjust column widths for trades sheet
        for col_idx in range(1, len(headers) + 1):
            ws_trades.column_dimensions[chr(64 + col_idx)].width = 18
        
        # Save workbook
        wb.save(filename)
        print(f"Backtest results exported to {filename}")


