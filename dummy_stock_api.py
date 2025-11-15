#!/usr/bin/env python3
"""
Dummy Stock Price API Service
Simulates stock prices for top 10 companies with +/- $20 price variations
"""
from flask import Flask, jsonify
import random
import time
from datetime import datetime

app = Flask(__name__)

# Top 10 companies with base prices
STOCKS = {
    "AAPL": {"name": "Apple Inc.", "base_price": 175.0},
    "MSFT": {"name": "Microsoft Corporation", "base_price": 380.0},
    "GOOGL": {"name": "Alphabet Inc.", "base_price": 140.0},
    "AMZN": {"name": "Amazon.com Inc.", "base_price": 150.0},
    "TSLA": {"name": "Tesla Inc.", "base_price": 250.0},
    "NVDA": {"name": "NVIDIA Corporation", "base_price": 480.0},
    "META": {"name": "Meta Platforms Inc.", "base_price": 320.0},
    "NFLX": {"name": "Netflix Inc.", "base_price": 450.0},
    "JPM": {"name": "JPMorgan Chase & Co.", "base_price": 160.0},
    "V": {"name": "Visa Inc.", "base_price": 280.0},
}

# Market status (simulated)
MARKET_OPEN = True  # Set to False to simulate market closed

def get_market_status():
    """Check if market is open (simulated)"""
    # In real implementation, check actual market hours
    # For now, return the MARKET_OPEN flag
    return MARKET_OPEN

def generate_price(ticker):
    """Generate a price with +/- $20 variation"""
    if ticker not in STOCKS:
        return None
    
    base = STOCKS[ticker]["base_price"]
    # Generate price with +/- $20 variation
    variation = random.uniform(-20, 20)
    price = base + variation
    
    # Ensure price doesn't go negative
    return max(price, 1.0)

@app.route('/api/price/<ticker>', methods=['GET'])
def get_price(ticker):
    """Get current price for a ticker"""
    ticker_upper = ticker.upper()
    
    if not get_market_status():
        return jsonify({
            "success": False,
            "error": "Market is closed",
            "ticker": ticker_upper,
            "market_status": "closed"
        }), 200
    
    if ticker_upper not in STOCKS:
        return jsonify({
            "success": False,
            "error": f"Ticker {ticker_upper} not found",
            "ticker": ticker_upper
        }), 404
    
    price = generate_price(ticker_upper)
    
    return jsonify({
        "success": True,
        "ticker": ticker_upper,
        "name": STOCKS[ticker_upper]["name"],
        "price": round(price, 2),
        "base_price": STOCKS[ticker_upper]["base_price"],
        "variation": round(price - STOCKS[ticker_upper]["base_price"], 2),
        "timestamp": datetime.now().isoformat(),
        "market_status": "open"
    }), 200

@app.route('/api/prices', methods=['GET'])
def get_all_prices():
    """Get prices for all stocks"""
    if not get_market_status():
        return jsonify({
            "success": False,
            "error": "Market is closed",
            "market_status": "closed"
        }), 200
    
    prices = []
    for ticker in STOCKS:
        price = generate_price(ticker)
        prices.append({
            "ticker": ticker,
            "name": STOCKS[ticker]["name"],
            "price": round(price, 2),
            "base_price": STOCKS[ticker]["base_price"],
            "variation": round(price - STOCKS[ticker]["base_price"], 2)
        })
    
    return jsonify({
        "success": True,
        "prices": prices,
        "count": len(prices),
        "timestamp": datetime.now().isoformat(),
        "market_status": "open"
    }), 200

@app.route('/api/market-status', methods=['GET'])
def market_status():
    """Get market status"""
    is_open = get_market_status()
    return jsonify({
        "market_open": is_open,
        "status": "open" if is_open else "closed",
        "message": "Market is open" if is_open else "Market is closed (both IN and US markets)",
        "timestamp": datetime.now().isoformat()
    }), 200

@app.route('/api/stocks', methods=['GET'])
def list_stocks():
    """List all available stocks"""
    stocks_list = [{"ticker": k, "name": v["name"], "base_price": v["base_price"]} 
                   for k, v in STOCKS.items()]
    return jsonify({
        "success": True,
        "stocks": stocks_list,
        "count": len(stocks_list)
    }), 200

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "Dummy Stock API",
        "timestamp": datetime.now().isoformat()
    }), 200

@app.route('/', methods=['GET'])
def root():
    """Root endpoint with API information"""
    return jsonify({
        "service": "Dummy Stock API",
        "version": "1.0",
        "status": "running",
        "market_status": "open" if get_market_status() else "closed",
        "available_stocks": list(STOCKS.keys()),
        "endpoints": {
            "/api/price/<ticker>": "Get price for a specific ticker",
            "/api/prices": "Get prices for all stocks",
            "/api/market-status": "Get market status (open/closed)",
            "/api/stocks": "List all available stocks",
            "/health": "Health check endpoint"
        },
        "description": "Simulated stock price API with +/- $20 price variations for top 10 companies",
        "timestamp": datetime.now().isoformat()
    }), 200

if __name__ == '__main__':
    print("Starting Dummy Stock API Service...")
    print("Available endpoints:")
    print("  GET /api/price/<ticker> - Get price for a ticker")
    print("  GET /api/prices - Get all prices")
    print("  GET /api/market-status - Get market status")
    print("  GET /api/stocks - List all stocks")
    print("  GET /health - Health check")
    print("\nTop 10 stocks available:", ", ".join(STOCKS.keys()))
    print("\nStarting server on http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)


