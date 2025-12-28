#!/usr/bin/env python3
"""
Complete end-to-end backtesting workflow example
This script demonstrates the full workflow from data loading to Excel export
"""

from backtesting import BacktestStrategy, append_indicators
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
import sys
import os

def main():
    """Main workflow"""
    
    print("\n" + "="*70)
    print("BACKTESTING STRATEGY - COMPLETE WORKFLOW")
    print("="*70 + "\n")
    
    # Step 1: Load Data (from Excel)
    print("STEP 1: Loading historical data from Excel...")
    print("-" * 70)

    excel_path = os.path.join(os.path.dirname(__file__), 'download_data', '1_year_data', 'all_data.xlsx')
    symbol = 'EXCEL_ALLDATA'

    try:
        df = pd.read_excel(excel_path, parse_dates=['Date'])
        # Some saved files include the datetime as a 'Date' column rather than the index
        if 'Date' in df.columns:
            df = df.set_index('Date')

        # Ensure OHLC columns exist
        required_cols = ['Open', 'High', 'Low', 'Close']
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            print(f"✗ Missing columns in Excel: {missing}")
            return False

        df = df[required_cols].copy()
        df.index = pd.to_datetime(df.index, errors='coerce')
        df = df[df.index.notna()]
        df = df.sort_index()

        # Remove duplicate timestamp indices that may arise from concatenated windows
        dupes = df.index.duplicated().sum()
        if dupes > 0:
            print(f"⚠ Found {dupes} duplicate timestamps in data — dropping duplicates (keeping last occurrence)")
            before = len(df)
            df = df[~df.index.duplicated(keep='last')]
            after = len(df)
            print(f"  rows before: {before}, after dedupe: {after}")

        print(f"✓ Loaded {len(df)} bars from {excel_path}")
        if len(df) > 0:
            print(f"  Date range: {df.index[0].strftime('%Y-%m-%d')} to {df.index[-1].strftime('%Y-%m-%d')}")
            latest_close = float(df['Close'].iloc[-1])
            print(f"  Latest close: ${latest_close:.2f}\n")
        else:
            print("✗ Excel file contained no usable rows")
            return False
    except FileNotFoundError:
        print(f"✗ Excel file not found: {excel_path}")
        return False
    except Exception as e:
        print(f"✗ Error loading Excel data: {e}")
        return False
    
    # Step 2: Calculate Indicators
    print("STEP 2: Calculating technical indicators...")
    print("-" * 70)
    
    try:
        df = append_indicators(df)
        required_cols = ['50EMA', '150EMA', 'RSI', 'macd_line', 'macd_signal', 'ATR', 'ADX']
        missing = [col for col in required_cols if col not in df.columns]
        
        if missing:
            print(f"✗ Missing indicators: {missing}")
            return False
        
        print(f"✓ All indicators calculated successfully")
        print(f"  Indicators: 50EMA, 150EMA, RSI, MACD, ATR, ADX\n")
        print(df.tail(3).to_string())
    except Exception as e:
        print(f"✗ Error calculating indicators: {e}")
        return False
    
    # Step 3: Initialize Backtest
    print("STEP 3: Initializing backtesting engine...")
    print("-" * 70)
    
    try:
        config = {
            'initial_capital': 100000,
            'risk_percent': 5.0,
            'atr_sl_multiplier': 2.0,
            'atr_tp_multiplier': 4.0,
            'ema_fast': 50,
            'ema_slow': 150,
            'rsi_lower': 45,
            'rsi_upper': 60,
            'adx_threshold': 40
        }
        
        backtest = BacktestStrategy(df=df, **config)
        
        print(f"✓ BacktestStrategy initialized")
        print(f"  Capital: ${config['initial_capital']:,}")
        print(f"  Risk per trade: {config['risk_percent']:.1f}%")
        print(f"  SL multiplier: {config['atr_sl_multiplier']}x ATR")
        print(f"  TP multiplier: {config['atr_tp_multiplier']}x ATR")
        print(f"  ADX threshold: {config['adx_threshold']}\n")
    except Exception as e:
        print(f"✗ Error initializing backtest: {e}")
        return False
    
    # Step 4: Run Backtest
    print("STEP 4: Running backtest...")
    print("-" * 70)
    
    try:
        backtest.run()
        print(f"✓ Backtest completed successfully\n")
    except Exception as e:
        print(f"✗ Error running backtest: {e}")
        return False
    
    # Step 5: Get Results
    print("STEP 5: Analyzing results...")
    print("-" * 70)
    
    try:
        results = backtest.get_results()
        
        if results['total_trades'] == 0:
            print(f"⚠ No trades generated during backtest period")
            print(f"  Consider loosening ADX threshold or RSI parameters\n")
            return True
        
        # Display results
        print(f"\n{'PERFORMANCE METRICS':<40} {'VALUE':<20}")
        print("-" * 60)
        print(f"{'Total Trades':<40} {str(results['total_trades']):<20}")
        print(f"{'Winning Trades':<40} {str(results['winning_trades']):<20}")
        print(f"{'Losing Trades':<40} {str(results['losing_trades']):<20}")
        print(f"{'Win Rate':<40} {results['win_rate']:.2f}%")
        print(f"{'Average P&L per Trade':<40} ${results['avg_pnl']:,.2f}")
        print(f"{'Total P&L':<40} ${results['total_pnl']:,.2f}")
        print(f"{'Total Return':<40} {results['total_pnl_percent']:.2f}%")
        print(f"{'Max Drawdown':<40} {results['max_drawdown']:.2f}%")
        print(f"{'Initial Capital':<40} ${config['initial_capital']:,.2f}")
        print(f"{'Final Capital':<40} ${results['final_capital']:,.2f}")
        print("-" * 60 + "\n")
        
    except Exception as e:
        print(f"✗ Error getting results: {e}")
        return False
    
    # Step 6: Export to Excel
    print("STEP 6: Exporting results to Excel...")
    print("-" * 70)
    
    try:
        filename = f"backtest_results_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        backtest.export_to_excel(filename)
        print(f"✓ Results exported to: {filename}\n")
    except Exception as e:
        print(f"✗ Error exporting to Excel: {e}\n")
        return False
    
    # Step 7: Trade Summary
    print("STEP 7: Trade Summary")
    print("-" * 70)
    
    try:
        if len(backtest.trades) > 0:
            print(f"\nShowing first 5 trades:\n")
            for idx, trade in enumerate(backtest.trades[:5], 1):
                print(f"Trade #{idx}:")
                print(f"  Entry:  {trade['entry_time'].strftime('%Y-%m-%d %H:%M')} @ ${trade['entry_price']:.2f}")
                print(f"  Exit:   {trade['exit_time'].strftime('%Y-%m-%d %H:%M')} @ ${trade['exit_price']:.2f} ({trade['exit_type']})")
                print(f"  P&L:    ${trade['pnl']:.2f} ({trade['pnl_percent']:.2f}%)")
                print(f"  SL/TP:  ${trade['stop_loss']:.2f} / ${trade['take_profit']:.2f}")
                print()
        
        if len(backtest.trades) > 5:
            print(f"... and {len(backtest.trades) - 5} more trades (see Excel file for details)\n")
    except Exception as e:
        print(f"Warning: Could not display trade summary: {e}\n")
    
    # Step 8: Summary
    print("="*70)
    print("WORKFLOW COMPLETED SUCCESSFULLY")
    print("="*70)
    print(f"\n✓ Backtesting complete for {symbol}")
    print(f"✓ Excel file generated with detailed trade information")
    print(f"✓ Ready for further analysis or parameter optimization\n")
    
    return True


def run_comparison():
    """Run parameter comparison example"""
    
    print("\n" + "="*70)
    print("PARAMETER COMPARISON WORKFLOW")
    print("="*70 + "\n")
    
    # Load and prepare data once
    print("Loading data...")
    end_date = datetime.now()
    start_date = end_date - timedelta(days=120)
    
    try:
        df = yf.download("SPY", start=start_date, end=end_date, progress=False)
        df = df[['Open', 'High', 'Low', 'Close']]
        df = append_indicators(df)
        print(f"✓ Data loaded: {len(df)} bars\n")
    except Exception as e:
        print(f"✗ Error: {e}")
        return False
    
    # Test different parameter sets
    parameter_sets = [
        {
            'name': 'Conservative',
            'risk_percent': 0.5,
            'atr_sl_multiplier': 3.0,
            'atr_tp_multiplier': 3.0,
            'adx_threshold': 30
        },
        {
            'name': 'Balanced',
            'risk_percent': 1.0,
            'atr_sl_multiplier': 2.0,
            'atr_tp_multiplier': 4.0,
            'adx_threshold': 25
        },
        {
            'name': 'Aggressive',
            'risk_percent': 2.0,
            'atr_sl_multiplier': 1.5,
            'atr_tp_multiplier': 5.0,
            'adx_threshold': 20
        }
    ]
    
    print(f"{'Parameter Set':<15} {'Trades':<10} {'Win Rate':<12} {'Return %':<12} {'Max DD %':<12}")
    print("-" * 70)
    
    for params in parameter_sets:
        name = params.pop('name')
        
        try:
            backtest = BacktestStrategy(df=df, initial_capital=100000, **params)
            backtest.run()
            results = backtest.get_results()
            
            print(f"{name:<15} {results['total_trades']:<10} "
                  f"{results['win_rate']:<12.1f} "
                  f"{results['total_pnl_percent']:<12.2f} "
                  f"{results['max_drawdown']:<12.2f}")
        except Exception as e:
            print(f"{name:<15} Error: {str(e)[:40]}")
    
    print("-" * 70 + "\n")
    return True


if __name__ == "__main__":
    # Run main workflow
    success = main()
    
    if success and len(sys.argv) > 1 and sys.argv[1] == '--compare':
        # Optionally run comparison
        run_comparison()
    elif not success:
        sys.exit(1)
