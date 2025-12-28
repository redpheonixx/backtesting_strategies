import pandas as pd
import numpy as np
from typing import Dict, Tuple

def calculate_confidence_score(data: pd.DataFrame, 
                             symbol: str = None,
                             market_data: pd.DataFrame = None) -> Dict:
    """
    Calculate confidence score for trading signal based on multiple factors
    
    Parameters:
    -----------
    data : pd.DataFrame
        DataFrame with OHLCV data and calculated indicators
        Required columns: ['close', 'high', 'low', 'volume', 
                          'ema_50', 'ema_150', 'macd', 'macd_signal', 
                          'macd_hist', 'rsi', 'adx', 'atr']
    symbol : str
        Symbol being analyzed (for reference)
    market_data : pd.DataFrame
        Market index data (SPY) for regime detection
        
    Returns:
    --------
    Dict with confidence score and detailed breakdown
    """
    
    # Get the most recent data point
    current = data.iloc[-1]
    prev = data.iloc[-2]  # Previous period
    
    score_breakdown = {}
    total_score = 0
    max_possible = 0
    
    # 1. TREND STRENGTH (Max: 30 points)
    trend_score = 0
    max_possible += 30
    
    # EMA Alignment (stacked EMAs)
    if current['ema_20'] > current['ema_50'] > current['ema_150']:
        trend_score += 15  # Perfect stacked EMAs
        score_breakdown['ema_stacked'] = 15
    elif current['ema_50'] > current['ema_150']:
        trend_score += 10  # Basic trend condition
        score_breakdown['ema_basic'] = 10
    else:
        score_breakdown['ema_basic'] = 0
    
    # EMA Slope (recent momentum)
    ema_50_slope = (current['ema_50'] - data['ema_50'].iloc[-3]) / data['ema_50'].iloc[-3] * 100
    ema_150_slope = (current['ema_150'] - data['ema_150'].iloc[-3]) / data['ema_150'].iloc[-3] * 100
    
    if ema_50_slope > 0.2 and ema_150_slope > 0.1:
        trend_score += 10
        score_breakdown['ema_slope'] = 10
    elif ema_50_slope > 0:
        trend_score += 5
        score_breakdown['ema_slope'] = 5
    else:
        score_breakdown['ema_slope'] = 0
    
    # Distance from EMAs (support check)
    price_vs_ema50 = (current['close'] - current['ema_50']) / current['ema_50'] * 100
    if 0 <= price_vs_ema50 <= 3:  # Price within 3% above EMA50
        trend_score += 5
        score_breakdown['ema_distance'] = 5
    else:
        score_breakdown['ema_distance'] = 0
    
    total_score += trend_score
    score_breakdown['trend_total'] = trend_score
    
    # 2. MOMENTUM STRENGTH (Max: 25 points)
    momentum_score = 0
    max_possible += 25
    
    # MACD Conditions
    macd_above_signal = current['macd'] > current['macd_signal']
    macd_hist_positive = current['macd_hist'] > 0
    macd_turning = current['macd_hist'] > prev['macd_hist']  # Histogram improving
    
    if macd_above_signal and macd_hist_positive:
        momentum_score += 10
        score_breakdown['macd_basic'] = 10
        
        if macd_turning:
            momentum_score += 5
            score_breakdown['macd_momentum'] = 5
        else:
            score_breakdown['macd_momentum'] = 0
    else:
        score_breakdown['macd_basic'] = 0
        score_breakdown['macd_momentum'] = 0
    
    # MACD above zero line
    if current['macd'] > 0:
        momentum_score += 5
        score_breakdown['macd_above_zero'] = 5
    else:
        score_breakdown['macd_above_zero'] = 0
    
    # MACD cross recency
    if prev['macd'] <= prev['macd_signal'] and current['macd'] > current['macd_signal']:
        momentum_score += 5  # Fresh cross
        score_breakdown['macd_fresh_cross'] = 5
    else:
        score_breakdown['macd_fresh_cross'] = 0
    
    total_score += momentum_score
    score_breakdown['momentum_total'] = momentum_score
    
    # 3. RSI QUALITY (Max: 20 points)
    rsi_score = 0
    max_possible += 20
    
    rsi_current = current['rsi']
    rsi_prev = prev['rsi']
    
    # RSI in ideal zone
    if 45 <= rsi_current <= 60:
        rsi_score += 10
        score_breakdown['rsi_zone'] = 10
    elif 40 <= rsi_current <= 65:
        rsi_score += 5
        score_breakdown['rsi_zone'] = 5
    else:
        score_breakdown['rsi_zone'] = 0
    
    # RSI momentum (pulling back from overbought)
    if rsi_prev > 60 and rsi_current <= 60:
        rsi_score += 7
        score_breakdown['rsi_pullback'] = 7
    elif rsi_current > rsi_prev:  # RSI rising
        rsi_score += 3
        score_breakdown['rsi_pullback'] = 3
    else:
        score_breakdown['rsi_pullback'] = 0
    
    # RSI not overextended
    if rsi_current < 70:
        rsi_score += 3
        score_breakdown['rsi_not_overbought'] = 3
    else:
        score_breakdown['rsi_not_overbought'] = 0
    
    total_score += rsi_score
    score_breakdown['rsi_total'] = rsi_score
    
    # 4. TREND STRENGTH INDICATORS (Max: 15 points)
    strength_score = 0
    max_possible += 15
    
    # ADX Strength
    if current['adx'] > 25:
        strength_score += 8
        score_breakdown['adx_strength'] = 8
        
        if current['adx'] > 35:
            strength_score += 4
            score_breakdown['adx_strong'] = 4
        else:
            score_breakdown['adx_strong'] = 0
    else:
        score_breakdown['adx_strength'] = 0
        score_breakdown['adx_strong'] = 0
    
    # +DI > -DI (directional strength)
    if 'plus_di' in data.columns and 'minus_di' in data.columns:
        if current['plus_di'] > current['minus_di']:
            strength_score += 3
            score_breakdown['di_bullish'] = 3
        else:
            score_breakdown['di_bullish'] = 0
    else:
        score_breakdown['di_bullish'] = 0
    
    total_score += strength_score
    score_breakdown['strength_total'] = strength_score
    
    # 5. VOLUME CONFIRMATION (Max: 10 points)
    volume_score = 0
    max_possible += 10
    
    if 'volume_sma_20' in data.columns:
        volume_ratio = current['volume'] / current['volume_sma_20']
        if volume_ratio > 1.2:
            volume_score += 10
            score_breakdown['volume_strong'] = 10
        elif volume_ratio > 1.0:
            volume_score += 5
            score_breakdown['volume_strong'] = 5
        else:
            score_breakdown['volume_strong'] = 0
    else:
        score_breakdown['volume_strong'] = 0
    
    total_score += volume_score
    score_breakdown['volume_total'] = volume_score
    
    # 6. MARKET REGIME (Max: 10 points) - Optional but recommended
    market_score = 0
    max_possible += 10
    
    if market_data is not None:
        spy_current = market_data.iloc[-1]
        if spy_current['close'] > spy_current['ema_200']:
            market_score += 10
            score_breakdown['market_bullish'] = 10
        else:
            score_breakdown['market_bullish'] = 0
    else:
        score_breakdown['market_bullish'] = 0  # No market data available
    
    total_score += market_score
    score_breakdown['market_total'] = market_score
    
    # Calculate final confidence percentage
    confidence_pct = (total_score / max_possible) * 100
    
    # Determine confidence level
    if confidence_pct >= 80:
        confidence_level = "VERY HIGH"
        urgency = "Execute within 15 minutes"
    elif confidence_pct >= 70:
        confidence_level = "HIGH" 
        urgency = "Execute within 30 minutes"
    elif confidence_pct >= 60:
        confidence_level = "MEDIUM"
        urgency = "Execute within 2 hours"
    elif confidence_pct >= 50:
        confidence_level = "LOW"
        urgency = "Monitor for confirmation"
    else:
        confidence_level = "VERY LOW"
        urgency = "Skip trade"
    
    # Calculate dynamic ATR multipliers based on ADX
    stop_multiplier, profit_multiplier = calculate_dynamic_atr_multipliers(current['adx'])
    
    return {
        'symbol': symbol,
        'confidence_score': round(confidence_pct, 1),
        'confidence_level': confidence_level,
        'urgency': urgency,
        'total_points': total_score,
        'max_possible': max_possible,
        'score_breakdown': score_breakdown,
        'key_levels': {
            'current_price': current['close'],
            'atr': current['atr'],
            'stop_multiplier': stop_multiplier,
            'profit_multiplier': profit_multiplier,
            'suggested_stop': current['close'] - (stop_multiplier * current['atr']),
            'suggested_target': current['close'] + (profit_multiplier * current['atr']),
            'risk_reward_ratio': profit_multiplier / stop_multiplier
        },
        'conditions_met': {
            'ema_trend': current['ema_50'] > current['ema_150'],
            'macd_bullish': macd_above_signal and macd_hist_positive,
            'rsi_ideal': 45 <= rsi_current <= 60,
            'adx_strong': current['adx'] > 25
        }
    }

def calculate_dynamic_atr_multipliers(adx_value: float) -> Tuple[float, float]:
    """Calculate dynamic ATR multipliers based on ADX strength"""
    if adx_value > 35:  # Strong trend
        stop_loss_atr = 1.5
        take_profit_atr = 5.0
    elif adx_value < 20:  # Weak trend
        stop_loss_atr = 2.5  
        take_profit_atr = 3.0
    else:  # Moderate trend
        stop_loss_atr = 2.0
        take_profit_atr = 4.0
    
    return stop_loss_atr, take_profit_atr

# Example usage function
def generate_trading_alert(data: pd.DataFrame, symbol: str) -> str:
    """Generate a formatted trading alert message"""
    confidence_data = calculate_confidence_score(data, symbol)
    
    alert_message = f"""
🎯 TRADING ALERT: {symbol}
📊 Confidence: {confidence_data['confidence_score']}% ({confidence_data['confidence_level']})
⏰ Urgency: {confidence_data['urgency']}

📈 KEY LEVELS:
   • Current: ${confidence_data['key_levels']['current_price']:.2f}
   • Stop: ${confidence_data['key_levels']['suggested_stop']:.2f}
   • Target: ${confidence_data['key_levels']['suggested_target']:.2f}
   • R/R: 1:{confidence_data['key_levels']['risk_reward_ratio']:.1f}

✅ CONDITIONS MET:
   • EMA Trend: {confidence_data['conditions_met']['ema_trend']}
   • MACD Bullish: {confidence_data['conditions_met']['macd_bullish']}
   • RSI Ideal: {confidence_data['conditions_met']['rsi_ideal']}
   • ADX Strong: {confidence_data['conditions_met']['adx_strong']}

📋 SCORE BREAKDOWN:
   • Trend: {confidence_data['score_breakdown']['trend_total']}/30
   • Momentum: {confidence_data['score_breakdown']['momentum_total']}/25  
   • RSI: {confidence_data['score_breakdown']['rsi_total']}/20
   • Strength: {confidence_data['score_breakdown']['strength_total']}/15
   • Volume: {confidence_data['score_breakdown']['volume_total']}/10
   • Market: {confidence_data['score_breakdown']['market_total']}/10
"""
    return alert_message

# Helper function to prepare your data
def prepare_technical_data(ohlcv_data: pd.DataFrame) -> pd.DataFrame:
    """Calculate all required technical indicators"""
    df = ohlcv_data.copy()
    
    # EMAs
    df['ema_20'] = df['close'].ewm(span=20).mean()
    df['ema_50'] = df['close'].ewm(span=50).mean() 
    df['ema_150'] = df['close'].ewm(span=150).mean()
    
    # MACD
    exp1 = df['close'].ewm(span=12).mean()
    exp2 = df['close'].ewm(span=26).mean()
    df['macd'] = exp1 - exp2
    df['macd_signal'] = df['macd'].ewm(span=9).mean()
    df['macd_hist'] = df['macd'] - df['macd_signal']
    
    # RSI
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df['rsi'] = 100 - (100 / (1 + rs))
    
    # ATR
    high_low = df['high'] - df['low']
    high_close = np.abs(df['high'] - df['close'].shift())
    low_close = np.abs(df['low'] - df['close'].shift())
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = np.max(ranges, axis=1)
    df['atr'] = true_range.rolling(14).mean()
    
    # Volume SMA
    df['volume_sma_20'] = df['volume'].rolling(20).mean()
    
    return df