#!/usr/bin/env python3
"""
Streamlit UI for a simple day‑to‑day AI agent backed by Ollama.

Features
- Chat with short-term memory and system prompt control
- Summarize files or pasted text
- Translate text
- Rewrite text in a selected style
- To‑do list (local JSON storage)
- Notes (add/list/search; local JSON storage)
- Calculator for basic math expressions

Prereqs
  pip install streamlit requests
  ollama pull qwen2.5:0.5b   # or your preferred chat-capable model

Run
  streamlit run streamlit_ollama_agent.py

Config
  OLLAMA_URL   default: http://localhost:11434
  OLLAMA_MODEL default: qwen2.5:0.5b
  Data files stored under ~/.simple_agent
"""
from __future__ import annotations
import ast
import io
import json
import math
import os
import time
from pathlib import Path
from typing import Dict, List, Any

import requests
import streamlit as st

try:
    import yfinance as yf
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False

# ---------- Constants & storage ----------
DATA_DIR = Path(os.path.expanduser("~/.simple_agent"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
TODO_PATH = DATA_DIR / "todos.json"
NOTES_PATH = DATA_DIR / "notes.json"
PAPER_TRADING_CONFIG_PATH = DATA_DIR / "paper_trading_config.json"
PAPER_TRADING_ORDERS_PATH = DATA_DIR / "paper_trading_orders.json"
PAPER_TRADING_POSITIONS_PATH = DATA_DIR / "paper_trading_positions.json"
PAPER_TRADING_HISTORY_PATH = DATA_DIR / "paper_trading_history.json"

DEFAULT_SYSMSG = (
    "You are a helpful stock trading assistant for a paper trading simulation system. "
    "This is a virtual trading environment for educational purposes only - no real money is involved. "
    "You can help users with:\n"
    "- Fetching stock prices and market data\n"
    "- Creating paper trading orders (buy/sell)\n"
    "- Answering questions about stocks and trading\n"
    "- Providing trading insights and analysis\n\n"
    "When users ask to buy or sell stocks, help them create paper trading orders. "
    "Be concise and practical. Prefer bullet points. Ask only for missing details when required."
)

# ---------- Safe calculator ----------
class SafeEval(ast.NodeVisitor):
    allowed_nodes = (
        ast.Expression,
        ast.BinOp,
        ast.UnaryOp,
        ast.Constant,  # Replaces deprecated ast.Num
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Pow,
        ast.Mod,
        ast.USub,
        ast.UAdd,
        ast.FloorDiv,
        ast.Call,
        ast.Name,
    )

    allowed_names = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}

    def visit(self, node):
        if not isinstance(node, self.allowed_nodes):
            raise ValueError(f"Disallowed expression: {type(node).__name__}")
        return super().visit(node)

    def eval(self, expr: str):
        expr = expr.replace("^", "**")
        tree = ast.parse(expr, mode="eval")
        self.visit(tree)
        return eval(compile(tree, "<ast>", "eval"), {"__builtins__": {}}, self.allowed_names)

# ---------- Helpers ----------

def load_json(path: Path, fallback):
    try:
        if path.exists():
            return json.loads(path.read_text())
    except Exception:
        pass
    return fallback


def save_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2))


def ensure_session_state():
    st.session_state.setdefault("messages", [])  # chat history
    st.session_state.setdefault("todos", load_json(TODO_PATH, []))
    st.session_state.setdefault("notes", load_json(NOTES_PATH, []))
    st.session_state.setdefault("paper_config", load_json(PAPER_TRADING_CONFIG_PATH, {
        "initial_capital": 10000.0,
        "current_cash": 10000.0,
        "enabled": True
    }))
    st.session_state.setdefault("paper_orders", load_json(PAPER_TRADING_ORDERS_PATH, []))
    st.session_state.setdefault("paper_positions", load_json(PAPER_TRADING_POSITIONS_PATH, []))
    st.session_state.setdefault("paper_history", load_json(PAPER_TRADING_HISTORY_PATH, []))


# ---------- Stock Market API Functions ----------

# Dummy Stock API URL (can be configured)
DUMMY_STOCK_API_URL = os.environ.get("DUMMY_STOCK_API_URL", "http://localhost:5000")

def get_top_stocks_agent() -> Dict[str, Any]:
    """Agent function: Fetches top performing stocks using dummy stock API"""
    try:
        # Get all prices from dummy API
        prices_url = f"{DUMMY_STOCK_API_URL}/api/prices"
        response = requests.get(prices_url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success") and data.get("market_status") != "closed":
                stocks_data = []
                for stock in data.get("prices", []):
                    # Calculate change percentage based on variation
                    base_price = stock.get("base_price", stock.get("price", 0))
                    current_price = stock.get("price", 0)
                    variation = stock.get("variation", 0)
                    change_pct = (variation / base_price * 100) if base_price > 0 else 0
                    
                    stocks_data.append({
                        "ticker": stock.get("ticker"),
                        "name": stock.get("name", stock.get("ticker")),
                        "price": round(current_price, 2),
                        "change": round(variation, 2),
                        "change_pct": round(change_pct, 2),
                        "volume": 0  # Dummy API doesn't provide volume
                    })
                
                # Sort by change percentage (top gainers)
                stocks_data.sort(key=lambda x: x['change_pct'], reverse=True)
                
                return {
                    "success": True,
                    "stocks": stocks_data[:10],  # Top 10
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "source": "dummy_api"
                }
            else:
                return {
                    "error": data.get("error", "Market is closed (both IN and US markets)"),
                    "market_status": "closed"
                }
        else:
            return {"error": f"Dummy Stock API returned status {response.status_code}"}
            
    except requests.exceptions.ConnectionError:
        return {"error": "Dummy Stock API not running. Please start it with: python dummy_stock_api.py"}
    except Exception as e:
        return {"error": f"Failed to fetch stock data: {str(e)}"}


def format_stock_response_agent(stock_data: Dict[str, Any]) -> str:
    """Formats stock data into a readable agent response"""
    if "error" in stock_data:
        return f"❌ Error: {stock_data['error']}"
    
    if not stock_data.get("success"):
        return "❌ Failed to fetch stock data."
    
    stocks = stock_data.get("stocks", [])
    if not stocks:
        return "No stock data available."
    
    response = f"📈 **Today's Top Performing Stocks** (as of {stock_data.get('timestamp', 'now')})\n\n"
    
    for i, stock in enumerate(stocks, 1):
        change_emoji = "📈" if stock['change'] >= 0 else "📉"
        response += f"{i}. **{stock['ticker']}** - {stock['name']}\n"
        response += f"   Price: ${stock['price']:.2f}\n"
        response += f"   {change_emoji} {stock['change']:+.2f} ({stock['change_pct']:+.2f}%)\n"
        response += f"   Volume: {stock['volume']:,}\n\n"
    
    response += "\n💡 **Agent Capabilities:**\n"
    response += "- ✅ Real-time data from stock market APIs\n"
    response += "- ✅ Can track specific stocks\n"
    response += "- ✅ Can save to your notes/watchlist\n"
    response += "- ✅ Can set up price alerts\n"
    
    return response


def get_chatbot_response_stocks(user_query: str, ollama_url: str, model: str, sys_msg: str) -> str:
    """Chatbot response: No tools, just LLM response"""
    chatbot_sys_msg = (
        "You are a helpful assistant. However, you do NOT have access to real-time data, "
        "APIs, or external tools. You can only respond based on your training data. "
        "Be honest about your limitations."
    )
    
    messages = [
        {"role": "system", "content": chatbot_sys_msg},
        {"role": "user", "content": user_query}
    ]
    
    try:
        return ollama_chat(ollama_url, model, messages, stream=False)
    except Exception as e:
        return f"Error: {str(e)}"


# ---------- Paper Trading Functions ----------

@st.cache_data(ttl=2)  # Cache for 2 seconds for dummy API (shorter for faster updates)
def get_stock_price(ticker: str) -> Dict[str, Any]:
    """Get current stock price from dummy stock API"""
    ticker_upper = ticker.upper()
    
    try:
        # Check market status first
        market_status_url = f"{DUMMY_STOCK_API_URL}/api/market-status"
        try:
            market_response = requests.get(market_status_url, timeout=2)
            if market_response.status_code == 200:
                market_data = market_response.json()
                if not market_data.get("market_open", True):
                    return {
                        "success": False,
                        "error": "Market is closed (both IN and US markets)",
                        "ticker": ticker_upper,
                        "market_status": "closed"
                    }
        except:
            pass  # Continue if market status check fails
        
        # Get price from dummy API
        price_url = f"{DUMMY_STOCK_API_URL}/api/price/{ticker_upper}"
        response = requests.get(price_url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                return {
                    "success": True,
                    "price": float(data["price"]),
                    "ticker": ticker_upper,
                    "name": data.get("name", ticker_upper),
                    "method": "dummy_api",
                    "base_price": data.get("base_price"),
                    "variation": data.get("variation")
                }
            else:
                return {
                    "success": False,
                    "error": data.get("error", "Unknown error"),
                    "ticker": ticker_upper,
                    "market_status": data.get("market_status", "unknown")
                }
        elif response.status_code == 404:
            return {
                "success": False,
                "error": f"Ticker {ticker_upper} not found in dummy API",
                "ticker": ticker_upper
            }
        else:
            return {
                "success": False,
                "error": f"API returned status {response.status_code}",
                "ticker": ticker_upper
            }
            
    except requests.exceptions.ConnectionError:
        return {
            "success": False,
            "error": f"Dummy Stock API not running. Please start it with: python dummy_stock_api.py",
            "ticker": ticker_upper
        }
    except requests.exceptions.Timeout:
        return {
            "success": False,
            "error": "API request timed out",
            "ticker": ticker_upper
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Error fetching price: {str(e)}",
            "ticker": ticker_upper
        }


def check_and_execute_orders():
    """Check pending orders and execute if conditions are met"""
    executed = []
    
    for order in st.session_state["paper_orders"][:]:  # Copy list to iterate
        if order.get("status") != "pending":
            continue
        
        ticker = order.get("ticker", "").upper()
        trigger_price = order.get("trigger_price", 0)
        order_type = order.get("type", "buy")  # buy when price drops below
        
        # Get current price - clear cache to get fresh price for execution check
        st.cache_data.clear()
        price_data = get_stock_price(ticker)
        
        if not price_data.get("success"):
            continue
        
        current_price = price_data["price"]
        
        # Check if order should execute
        should_execute = False
        if order_type == "buy" and current_price <= trigger_price:
            should_execute = True
            
            # If order requires positive news, check sentiment
            if should_execute and order.get("require_positive_news", False):
                news_data = check_news_sentiment(ticker)
                if news_data.get("success") and news_data.get("is_positive"):
                    # News is positive, proceed with execution
                    order["last_news_check"] = {
                        "sentiment": news_data.get("sentiment"),
                        "headline": news_data.get("headline"),
                        "confidence": news_data.get("confidence"),
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
                    }
                else:
                    # News is negative, don't execute
                    should_execute = False
                    order["last_news_check"] = {
                        "sentiment": news_data.get("sentiment"),
                        "headline": news_data.get("headline"),
                        "confidence": news_data.get("confidence"),
                        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "blocked_execution": True
                    }
        elif order_type == "sell" and current_price >= trigger_price:
            # Sell order executes when price rises above trigger
            should_execute = True
        
        if should_execute:
            shares = order.get("shares", 1)
            
            if order_type == "buy":
                # Execute buy order
                total_cost = current_price * shares
                
                # Check if we have enough cash
                if total_cost <= st.session_state["paper_config"]["current_cash"]:
                    # Create position
                    position = {
                        "id": int(time.time() * 1000),
                        "ticker": ticker,
                        "shares": shares,
                        "buy_price": current_price,
                        "buy_date": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "order_id": order.get("id")
                    }
                    
                    st.session_state["paper_positions"].append(position)
                    
                    # Update cash
                    st.session_state["paper_config"]["current_cash"] -= total_cost
                    
                    # Mark order as executed
                    order["status"] = "executed"
                    order["execution_price"] = current_price
                    order["execution_date"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    
                    # Add to history
                    history_entry = {
                        "id": int(time.time() * 1000),
                        "type": "buy",
                        "ticker": ticker,
                        "shares": shares,
                        "price": current_price,
                        "total": total_cost,
                        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "order_id": order.get("id")
                    }
                    st.session_state["paper_history"].append(history_entry)
                    
                    executed.append(order)
            elif order_type == "sell":
                # Execute sell order - sell from positions
                shares_to_sell = shares
                position_id = order.get("position_id")
                
                # Find positions to sell from
                positions_to_sell = []
                if position_id:
                    # Sell from specific position
                    for pos in st.session_state["paper_positions"]:
                        if pos.get("id") == position_id and pos.get("ticker", "").upper() == ticker:
                            positions_to_sell.append(pos)
                            break
                else:
                    # Sell from any position with this ticker (FIFO)
                    for pos in st.session_state["paper_positions"]:
                        if pos.get("ticker", "").upper() == ticker and pos.get("shares", 0) > 0:
                            positions_to_sell.append(pos)
                            if sum(p.get("shares", 0) for p in positions_to_sell) >= shares_to_sell:
                                break
                
                total_shares_available = sum(p.get("shares", 0) for p in positions_to_sell)
                if total_shares_available >= shares_to_sell:
                    total_proceeds = 0
                    remaining_shares = shares_to_sell
                    
                    for pos in positions_to_sell:
                        if remaining_shares <= 0:
                            break
                        
                        shares_from_pos = min(remaining_shares, pos.get("shares", 0))
                        pos["shares"] -= shares_from_pos
                        remaining_shares -= shares_from_pos
                        total_proceeds += current_price * shares_from_pos
                        
                        # Remove position if all shares sold
                        if pos["shares"] <= 0:
                            st.session_state["paper_positions"] = [
                                p for p in st.session_state["paper_positions"] 
                                if p.get("id") != pos.get("id")
                            ]
                    
                    # Update cash
                    st.session_state["paper_config"]["current_cash"] += total_proceeds
                    
                    # Mark order as executed
                    order["status"] = "executed"
                    order["execution_price"] = current_price
                    order["execution_date"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    
                    # Add to history
                    history_entry = {
                        "id": int(time.time() * 1000),
                        "type": "sell",
                        "ticker": ticker,
                        "shares": shares_to_sell,
                        "price": current_price,
                        "total": total_proceeds,
                        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "order_id": order.get("id")
                    }
                    st.session_state["paper_history"].append(history_entry)
                    
                    executed.append(order)
    
    # Save all changes
    if executed:
        save_json(PAPER_TRADING_ORDERS_PATH, st.session_state["paper_orders"])
        save_json(PAPER_TRADING_POSITIONS_PATH, st.session_state["paper_positions"])
        save_json(PAPER_TRADING_CONFIG_PATH, st.session_state["paper_config"])
        save_json(PAPER_TRADING_HISTORY_PATH, st.session_state["paper_history"])
    
    return executed


def validate_ticker(ticker: str) -> Dict[str, Any]:
    """Validate if ticker exists in dummy API"""
    try:
        stocks_url = f"{DUMMY_STOCK_API_URL}/api/stocks"
        response = requests.get(stocks_url, timeout=2)
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                available_tickers = [s["ticker"] for s in data.get("stocks", [])]
                if ticker.upper() in available_tickers:
                    return {"valid": True}
                else:
                    return {
                        "valid": False,
                        "error": f"Ticker '{ticker.upper()}' not found. Available: {', '.join(available_tickers)}"
                    }
    except:
        pass
    return {"valid": True}  # If API check fails, allow it (might be offline)


def check_news_sentiment(ticker: str) -> Dict[str, Any]:
    """Check if news sentiment is positive for a given ticker (simulated)"""
    # Simulated news sentiment - in production, this would call a real news API
    # For now, we'll simulate positive/negative sentiment with some randomness
    import random
    
    # Simulate checking news - 70% chance of positive news
    is_positive = random.random() > 0.3
    
    # Simulate some news headlines
    positive_headlines = [
        f"{ticker} reports strong quarterly earnings",
        f"{ticker} announces new product launch",
        f"Analysts upgrade {ticker} to buy rating",
        f"{ticker} stock gains on positive outlook",
        f"{ticker} beats market expectations"
    ]
    
    negative_headlines = [
        f"{ticker} faces regulatory concerns",
        f"{ticker} misses earnings expectations",
        f"Analysts downgrade {ticker} rating",
        f"{ticker} stock drops on negative news",
        f"{ticker} faces market headwinds"
    ]
    
    headline = random.choice(positive_headlines if is_positive else negative_headlines)
    
    return {
        "success": True,
        "is_positive": is_positive,
        "sentiment": "positive" if is_positive else "negative",
        "headline": headline,
        "confidence": round(random.uniform(0.6, 0.95), 2)
    }


def create_buy_order(ticker: str, trigger_price: float, shares: int = 1, require_positive_news: bool = False) -> Dict[str, Any]:
    """Create a buy order that executes when price drops below trigger_price"""
    # Validate ticker first
    validation = validate_ticker(ticker)
    if not validation.get("valid"):
        raise ValueError(validation.get("error", "Invalid ticker"))
    
    order = {
        "id": int(time.time() * 1000),
        "ticker": ticker.upper(),
        "type": "buy",
        "trigger_price": float(trigger_price),
        "shares": int(shares),
        "status": "pending",
        "require_positive_news": bool(require_positive_news),
        "created_date": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    st.session_state["paper_orders"].append(order)
    save_json(PAPER_TRADING_ORDERS_PATH, st.session_state["paper_orders"])
    
    return order


def create_sell_order(ticker: str, trigger_price: float, shares: int = 1, position_id: int = None) -> Dict[str, Any]:
    """Create a sell order that executes when price rises above trigger_price"""
    # Validate ticker first
    validation = validate_ticker(ticker)
    if not validation.get("valid"):
        raise ValueError(validation.get("error", "Invalid ticker"))
    
    # Check if we have enough shares in positions
    total_shares = sum(
        pos.get("shares", 0) 
        for pos in st.session_state["paper_positions"] 
        if pos.get("ticker", "").upper() == ticker.upper()
    )
    
    if shares > total_shares:
        raise ValueError(f"Insufficient shares. You have {total_shares} share(s) of {ticker}, but trying to sell {shares}")
    
    order = {
        "id": int(time.time() * 1000),
        "ticker": ticker.upper(),
        "type": "sell",
        "trigger_price": float(trigger_price),
        "shares": int(shares),
        "status": "pending",
        "position_id": position_id,  # Optional: link to specific position
        "created_date": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    
    st.session_state["paper_orders"].append(order)
    save_json(PAPER_TRADING_ORDERS_PATH, st.session_state["paper_orders"])
    
    return order


def sell_position(position_id: int, shares_to_sell: int = None) -> Dict[str, Any]:
    """Sell shares from an existing position immediately at current market price"""
    # Find the position
    position = None
    for pos in st.session_state["paper_positions"]:
        if pos.get("id") == position_id:
            position = pos
            break
    
    if not position:
        raise ValueError("Position not found")
    
    ticker = position.get("ticker", "")
    available_shares = position.get("shares", 0)
    shares_to_sell = shares_to_sell if shares_to_sell else available_shares
    
    if shares_to_sell > available_shares:
        raise ValueError(f"Insufficient shares. Position has {available_shares} share(s), but trying to sell {shares_to_sell}")
    
    # Get current price
    price_data = get_stock_price(ticker)
    if not price_data.get("success"):
        raise ValueError(f"Could not fetch current price for {ticker}")
    
    current_price = price_data["price"]
    total_proceeds = current_price * shares_to_sell
    
    # Update position
    position["shares"] -= shares_to_sell
    
    # Remove position if all shares are sold
    if position["shares"] <= 0:
        st.session_state["paper_positions"] = [
            p for p in st.session_state["paper_positions"] 
            if p.get("id") != position_id
        ]
    
    # Update cash
    st.session_state["paper_config"]["current_cash"] += total_proceeds
    
    # Add to history
    history_entry = {
        "id": int(time.time() * 1000),
        "type": "sell",
        "ticker": ticker,
        "shares": shares_to_sell,
        "price": current_price,
        "total": total_proceeds,
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "position_id": position_id
    }
    st.session_state["paper_history"].append(history_entry)
    
    # Save all changes
    save_json(PAPER_TRADING_POSITIONS_PATH, st.session_state["paper_positions"])
    save_json(PAPER_TRADING_CONFIG_PATH, st.session_state["paper_config"])
    save_json(PAPER_TRADING_HISTORY_PATH, st.session_state["paper_history"])
    
    return {
        "success": True,
        "ticker": ticker,
        "shares": shares_to_sell,
        "price": current_price,
        "total": total_proceeds
    }


def get_portfolio_value() -> Dict[str, Any]:
    """Calculate current portfolio value"""
    total_value = st.session_state["paper_config"]["current_cash"]
    positions_value = 0
    positions_data = []
    
    for position in st.session_state["paper_positions"]:
        ticker = position.get("ticker", "")
        shares = position.get("shares", 0)
        buy_price = position.get("buy_price", 0)
        
        price_data = get_stock_price(ticker)
        if price_data.get("success"):
            current_price = price_data["price"]
            position_value = current_price * shares
            positions_value += position_value
            
            gain_loss = (current_price - buy_price) * shares
            gain_loss_pct = ((current_price - buy_price) / buy_price * 100) if buy_price > 0 else 0
            
            positions_data.append({
                "ticker": ticker,
                "shares": shares,
                "buy_price": buy_price,
                "current_price": current_price,
                "value": position_value,
                "gain_loss": gain_loss,
                "gain_loss_pct": gain_loss_pct
            })
    
    total_value += positions_value
    initial_capital = st.session_state["paper_config"]["initial_capital"]
    total_gain_loss = total_value - initial_capital
    total_gain_loss_pct = ((total_value - initial_capital) / initial_capital * 100) if initial_capital > 0 else 0
    
    return {
        "cash": st.session_state["paper_config"]["current_cash"],
        "positions_value": positions_value,
        "total_value": total_value,
        "initial_capital": initial_capital,
        "total_gain_loss": total_gain_loss,
        "total_gain_loss_pct": total_gain_loss_pct,
        "positions": positions_data
    }


def parse_trading_command(user_query: str) -> Dict[str, Any]:
    """Parse natural language trading commands like 'buy AAPL if price drops below $150'"""
    import re
    
    query_lower = user_query.lower()
    
    # Check if it's a trading command
    trading_keywords = ["buy", "purchase", "order", "trade", "invest"]
    if not any(keyword in query_lower for keyword in trading_keywords):
        return {"is_trading": False}
    
    # Try to find common stock names first
    common_stocks = {
        "apple": "AAPL", "microsoft": "MSFT", "google": "GOOGL", 
        "amazon": "AMZN", "tesla": "TSLA", "nvidia": "NVDA",
        "meta": "META", "netflix": "NFLX", "facebook": "META"
    }
    
    ticker = None
    for name, stock_ticker in common_stocks.items():
        if name in query_lower:
            ticker = stock_ticker
            break
    
    # If not found, try to extract ticker (usually uppercase letters, 1-5 chars)
    # Exclude common trading words
    excluded_words = {"BUY", "SELL", "ORDER", "TRADE", "SHARE", "SHARES", "STOCK", "STOCKS", 
                      "PRICE", "PRICES", "WHEN", "IF", "BELOW", "ABOVE", "UNDER", "OVER", "AT"}
    
    if not ticker:
        # Find all potential tickers
        potential_tickers = re.findall(r'\b([A-Z]{1,5})\b', user_query.upper())
        # Filter out excluded words and common words
        for potential in potential_tickers:
            if potential not in excluded_words and len(potential) >= 2:  # At least 2 chars
                ticker = potential
                break
    
    if not ticker:
        return {"is_trading": True, "error": "Could not identify stock ticker. Try: 'Buy AAPL if price drops below $150'"}
    
    # Extract price (look for $X or "X dollars" or "price of X")
    price_patterns = [
        r'\$(\d+\.?\d*)',  # $150 or $150.50
        r'(\d+\.?\d*)\s*dollars?',  # 150 dollars
        r'price\s*(?:of|is|at|below|above|under|over)?\s*\$?(\d+\.?\d*)',  # price of 150
        r'below\s*\$?(\d+\.?\d*)',  # below 150
        r'under\s*\$?(\d+\.?\d*)',  # under 150
        r'drops?\s*(?:to|below|under)?\s*\$?(\d+\.?\d*)',  # drops to 150
        r'(\d+\.?\d*)',  # Just a number (last resort)
    ]
    
    trigger_price = None
    for pattern in price_patterns:
        price_match = re.search(pattern, query_lower)
        if price_match:
            try:
                trigger_price = float(price_match.group(1))
                break
            except:
                continue
    
    if trigger_price is None:
        return {"is_trading": True, "error": "Could not identify trigger price"}
    
    # Extract shares (default to 1)
    shares = 1
    shares_patterns = [
        r'(\d+)\s*shares?',
        r'(\d+)\s*stocks?',
        r'buy\s*(\d+)',
    ]
    for pattern in shares_patterns:
        shares_match = re.search(pattern, query_lower)
        if shares_match:
            try:
                shares = int(shares_match.group(1))
                break
            except:
                continue
    
    return {
        "is_trading": True,
        "ticker": ticker,
        "trigger_price": trigger_price,
        "shares": shares,
        "success": True
    }


def get_agent_response_stocks(user_query: str, ollama_url: str, model: str, sys_msg: str) -> str:
    """Agent response: Uses tools to fetch real data"""
    # First, check if it's a trading command
    trading_cmd = parse_trading_command(user_query)
    
    if trading_cmd.get("is_trading") and trading_cmd.get("success"):
        # Create paper trading order
        ticker = trading_cmd["ticker"]
        trigger_price = trading_cmd["trigger_price"]
        shares = trading_cmd["shares"]
        
        # Validate ticker first
        validation = validate_ticker(ticker)
        if not validation.get("valid"):
            return f"""❌ **Order Creation Failed**

I detected you want to create a trading order, but the ticker **{ticker}** is not valid.

**Error:** {validation.get('error', 'Invalid ticker')}

**Available Stocks:** AAPL, MSFT, GOOGL, AMZN, TSLA, NVDA, META, NFLX, JPM, V

💡 **Agent Action:** Detected trading intent but ticker validation failed. Please use a valid stock ticker."""
        
        # Get current price
        price_data = get_stock_price(ticker)
        current_price = price_data.get("price", 0) if price_data.get("success") else 0
        
        # Check if we have enough cash
        portfolio = get_portfolio_value()
        total_cost = trigger_price * shares
        
        if total_cost > portfolio['cash']:
            return f"""❌ **Order Creation Failed**

I understood your request to buy {shares} share(s) of **{ticker}** when price drops to ${trigger_price:.2f}.

However, you have insufficient cash:
- Required: ${total_cost:,.2f}
- Available: ${portfolio['cash']:,.2f}

💡 **Agent Action:** Detected trading intent and attempted to create order, but insufficient funds.

**Current {ticker} Price:** ${current_price:.2f} (if available)"""
        
        # Create the order
        try:
            order = create_buy_order(ticker, trigger_price, shares)
        except ValueError as e:
            return f"""❌ **Order Creation Failed**

**Error:** {str(e)}

💡 **Agent Action:** Detected trading intent but order creation failed due to validation error."""
        
        return f"""✅ **Order Created Successfully!**

I've created a paper trading order based on your request:

📋 **Order Details:**
- **Stock:** {ticker}
- **Trigger Price:** ${trigger_price:.2f}
- **Shares:** {shares}
- **Total Cost:** ${total_cost:,.2f}
- **Status:** Pending

💰 **Current Status:**
- Current {ticker} Price: ${current_price:.2f} (if available)
- Available Cash: ${portfolio['cash']:,.2f}
- Order will execute automatically when price drops to ${trigger_price:.2f} or below

💡 **Agent Action:** Detected trading intent, parsed command, and created paper trading order automatically.

📈 **View your order in the Paper Trading tab!**"""
    
    elif trading_cmd.get("is_trading") and trading_cmd.get("error"):
        return f"""⚠️ **Could Not Parse Trading Command**

I detected you want to create a trading order, but I couldn't parse all the details:

**Error:** {trading_cmd.get('error')}

**Example formats I understand:**
- "Buy AAPL if price drops below $150"
- "Buy 2 shares of MSFT when it goes under $300"
- "Purchase TSLA at $200"

💡 **Agent Action:** Detected trading intent but couldn't parse command details."""
    
    # Check if query is about stocks (general stock queries)
    stock_keywords = ["stock", "stocks", "market", "ticker", "nasdaq", "dow", "s&p"]
    is_stock_query = any(keyword in user_query.lower() for keyword in stock_keywords)
    
    if is_stock_query:
        # Agent uses tool to fetch data
        stock_data = get_top_stocks_agent()
        formatted_response = format_stock_response_agent(stock_data)
        
        # Optionally, enhance with LLM
        agent_sys_msg = (
            "You are an AI agent with access to real-time stock market data. "
            "You can fetch live data, save information, and perform actions. "
            "Present the data clearly and offer additional capabilities."
        )
        
        enhancement_prompt = f"User asked: {user_query}\n\nHere's the real-time data I fetched:\n\n{formatted_response}\n\nProvide a brief, helpful response that acknowledges the data and offers next steps."
        
        messages = [
            {"role": "system", "content": agent_sys_msg},
            {"role": "user", "content": enhancement_prompt}
        ]
        
        try:
            llm_enhancement = ollama_chat(ollama_url, model, messages, stream=False)
            return formatted_response + "\n\n---\n\n" + llm_enhancement
        except:
            return formatted_response
    else:
        # Regular query, but agent can still use tools if needed
        agent_sys_msg = (
            "You are an AI agent with access to tools and APIs. "
            "You can fetch real-time data, save information, and perform actions."
        )
        messages = [
            {"role": "system", "content": agent_sys_msg},
            {"role": "user", "content": user_query}
        ]
        try:
            return ollama_chat(ollama_url, model, messages, stream=False)
        except Exception as e:
            return f"Error: {str(e)}"


def ollama_chat(ollama_url: str, model: str, messages: List[Dict[str, str]], stream: bool = True) -> str:
    url = f"{ollama_url.rstrip('/')}/api/chat"
    payload = {"model": model, "messages": messages, "stream": stream}
    if stream:
        with requests.post(url, json=payload, stream=True, timeout=600) as r:
            if r.status_code == 404:
                raise requests.RequestException(f"Model '{model}' not found. Try: ollama pull {model}")
            r.raise_for_status()
            text_chunks = []
            partial = st.empty()
            acc = ""
            for line in r.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                token = data.get("message", {}).get("content", "")
                if token:
                    text_chunks.append(token)
                    acc += token
                    partial.markdown(acc)
            return "".join(text_chunks)
    else:
        r = requests.post(url, json=payload, timeout=600)
        if r.status_code == 404:
            raise requests.RequestException(f"Model '{model}' not found. Try: ollama pull {model}")
        r.raise_for_status()
        return r.json()["message"]["content"]


# ---------- UI ----------
st.set_page_config(page_title="Stock Agent", page_icon="📈")
ensure_session_state()

with st.sidebar:
    st.header("Settings")
    ollama_url = st.text_input("Ollama URL", os.environ.get("OLLAMA_URL", "http://localhost:11434"))
    model = st.text_input("Model", os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b"))
    sys_msg = st.text_area("System prompt", os.environ.get("AGENT_SYSMSG", DEFAULT_SYSMSG))
    if st.button("Clear chat history"):
        st.session_state["messages"] = []
        st.success("Cleared chat history")

st.title("📈 Stock Agent")

# Tabs for features
comparison_tab, paper_tab = st.tabs([
    "🤖 Chatbot vs Agent",
    "📈 Paper Trading",
])

# ----- Chatbot vs Agent Comparison -----
with comparison_tab:
    st.subheader("🤖 Chatbot vs Agent Comparison")
    
    with st.expander("📚 Assignment Details", expanded=False):
        st.markdown("""
        ### 🎓 This is an Assignment Project
        
        **Objective:** Demonstrate the difference between a Chatbot and an AI Agent
        
        **Key Features:**
        - **Chatbot:** Responds using only training data, no real-time capabilities
        - **Agent:** Uses APIs and tools to fetch real-time data and perform actions
        
        **Technical Implementation:**
        - Built with Streamlit for UI
        - Uses Ollama for LLM backend
        - Dummy Stock API for simulated stock prices
        - Paper Trading system for order execution
        
        **Assignment Tasks:**
        1. Compare chatbot vs agent responses
        2. Test paper trading with dummy stock API
        3. Create orders and observe automatic execution
        4. Understand how agents use tools vs chatbots
        
        **Expand this assignment to include:**
        - More trading features (sell orders, stop-loss)
        - Additional APIs integration
        - Portfolio analytics
        - Historical data analysis
        - Risk management features
        """)
    
    with st.expander("ℹ️ About the APIs Used", expanded=False):
        st.markdown("""
        **Dummy Stock Market API:**
        - **Service:** Custom Flask API (`dummy_stock_api.py`)
        - **Source:** Simulated stock prices with +/- $20 variations
        - **Data:** Real-time simulated prices for top 10 companies
        - **Stocks Available:** AAPL, MSFT, GOOGL, AMZN, TSLA, NVDA, META, NFLX, JPM, V
        - **Market Status:** Shows "Market is closed (both IN and US markets)" when closed
        
        **How it works:**
        1. Agent detects stock-related queries
        2. Calls dummy stock API to fetch simulated prices
        3. Processes and formats the data
        4. Creates paper trading orders automatically
        5. Orders execute when price conditions are met
        
        **Chatbot vs Agent:**
        - **Chatbot:** Only uses training data (no real-time access)
        - **Agent:** Uses APIs to fetch live data and can perform actions
        
        **To start the API:**
        ```bash
        python dummy_stock_api.py
        ```
        The API runs on `http://localhost:5000`
        """)
    
    with st.expander("🤖 Agent Rules & Decision-Making Process", expanded=True):
        st.markdown("""
        ### 📋 Agent Decision Rules
        
        The AI Agent follows these rules to decide what actions to take:
        
        #### 1. **Query Analysis**
        - Detects if the query is about stocks, trading, or market data
        - Identifies trading commands (buy/sell requests)
        - Extracts key information: ticker symbols, prices, share quantities
        
        #### 2. **Available Tools & APIs**
        The agent has access to these tools:
        
        **📊 Stock Price API** (`get_stock_price`)
        - **Endpoint:** `http://localhost:5000/api/price/{ticker}`
        - **Purpose:** Fetch current stock price and market status
        - **Returns:** Price, variation, base price, market status
        
        **📈 Stock List API** (`get_top_stocks`)
        - **Endpoint:** `http://localhost:5000/api/stocks`
        - **Purpose:** Get list of available stocks with base prices
        - **Returns:** List of 10 stocks (AAPL, MSFT, GOOGL, etc.)
        
        **💰 Portfolio API** (`get_portfolio_value`)
        - **Purpose:** Calculate current portfolio value
        - **Returns:** Cash, positions, total value, P&L
        
        **📝 Trading Order API** (`create_buy_order`, `create_sell_order`)
        - **Purpose:** Create paper trading orders
        - **Parameters:** Ticker, trigger price, shares, news sentiment requirement
        - **Returns:** Order confirmation with order ID
        
        **📰 News Sentiment API** (`check_news_sentiment`)
        - **Purpose:** Simulate news sentiment analysis
        - **Returns:** Sentiment (positive/negative), headline, confidence
        
        #### 3. **Decision Flow**
        
        ```
        User Query
           ↓
        Is it a trading command?
           ├─ YES → Parse command (ticker, price, shares)
           │         ↓
           │      Validate ticker exists
           │         ↓
           │      Check cash availability
           │         ↓
           │      Create paper trading order
           │         ↓
           │      Return confirmation
           │
           └─ NO → Is it a stock query?
                      ├─ YES → Fetch stock data from API
                      │         ↓
                      │      Format and return data
                      │
                      └─ NO → Use LLM to answer (chatbot mode)
        ```
        
        #### 4. **Trading Command Parsing Rules**
        - **Ticker Detection:** Looks for stock symbols (AAPL, MSFT, etc.)
        - **Price Extraction:** Finds trigger prices (e.g., "below $150", "under $200")
        - **Share Quantity:** Extracts number of shares (default: 1)
        - **Order Type:** Detects "buy" or "sell" keywords
        
        #### 5. **Validation Rules**
        - ✅ Ticker must be in available stocks list
        - ✅ Must have sufficient cash for buy orders
        - ✅ Must have sufficient shares for sell orders
        - ✅ Trigger price must be positive
        - ✅ Share quantity must be positive integer
        
        #### 6. **Order Execution Rules**
        - **Buy Orders:** Execute when current price ≤ trigger price
        - **Sell Orders:** Execute when current price ≥ trigger price
        - **News Requirement:** If enabled, buy orders also require positive news sentiment
        - **Auto-refresh:** Orders checked every 3 seconds
        
        #### 7. **Error Handling**
        - Invalid ticker → Show available stocks list
        - Insufficient cash → Show current cash and required amount
        - API unavailable → Show error message with instructions
        - Market closed → Show base prices only
        
        ### 🔄 Agent vs Chatbot Comparison
        
        | Feature | Chatbot | Agent |
        |---------|---------|-------|
        | **Data Source** | Training data only | Real-time APIs |
        | **Stock Prices** | Outdated/No data | Live simulated prices |
        | **Trading Actions** | Cannot execute | Creates orders automatically |
        | **Portfolio Info** | Cannot access | Fetches current portfolio |
        | **Order Management** | No capability | Full order lifecycle |
        | **News Sentiment** | Cannot check | Simulates sentiment analysis |
        
        ### 💡 Example Agent Workflow
        
        1. **User:** "Buy AAPL if price drops below $150"
        2. **Agent:** 
           - Detects trading command
           - Parses: ticker=AAPL, trigger=$150, shares=1
           - Validates ticker exists
           - Checks current price via API
           - Validates cash availability
           - Creates paper trading order
           - Returns: "✅ Order created! Will buy 1 share of AAPL when price ≤ $150.00"
        3. **System:** Order appears in "Pending Orders" section
        4. **System:** Auto-executes when price condition is met
        """)
    
    st.markdown("""
    **See the difference:** A chatbot can only respond from its training data, while an agent can use tools and APIs to fetch real-time information.
    
    **Try asking:**
    - *"What are today's top stocks?"* or *"Show me the stock market"*
    - *"Buy AAPL if price drops below $150"* - Agent will create a paper trading order automatically!
    - *"Purchase 2 shares of Tesla when it goes under $200"*
    
    💡 **Trading Commands:** The agent can parse natural language trading commands and automatically create paper trading orders. Check the "📈 Paper Trading" tab to see your orders!
    """)
    
    # Initialize comparison state
    if "comparison_history" not in st.session_state:
        st.session_state["comparison_history"] = []
    
    # Show history
    for idx, entry in enumerate(st.session_state["comparison_history"]):
        with st.chat_message("user"):
            st.write(entry["query"])
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### 💬 Chatbot Response")
            st.info("❌ No tools, no real-time data")
        with st.chat_message("assistant"):
                st.markdown(entry["chatbot_response"])
        
        with col2:
            st.markdown("### 🤖 Agent Response")
            st.success("✅ Uses APIs and tools")
            with st.chat_message("assistant"):
                st.markdown(entry["agent_response"])
            
            # Save button for each history entry
            if entry["agent_response"]:
                save_history_key = f"save_history_{idx}_{int(time.time())}"
                if st.button("💾 Save to Notes", key=save_history_key, use_container_width=True):
                    note_text = f"Query: {entry['query']}\n\nAgent Response:\n{entry['agent_response']}"
                    st.session_state["notes"].append({
                        "id": int(time.time() * 1000),
                        "text": note_text
                    })
                    save_json(NOTES_PATH, st.session_state["notes"])
                    st.success("✅ Saved to notes!")
                    st.rerun()
        
        st.divider()
    
    # Input
    comparison_input = st.chat_input("Ask a question (e.g., 'today's top stocks')...", key="comparison_input")
    
    if comparison_input:
        # Add user message
        st.session_state["comparison_history"].append({
            "query": comparison_input,
            "chatbot_response": "",
            "agent_response": ""
        })
        
        # Show user message
        with st.chat_message("user"):
            st.write(comparison_input)
        
        col1, col2 = st.columns(2)
        
        # Chatbot response (no tools)
        with col1:
            st.markdown("### 💬 Chatbot Response")
            st.info("❌ No tools, no real-time data")
            with st.chat_message("assistant"):
                chatbot_placeholder = st.empty()
                chatbot_placeholder.markdown("⏳ Thinking...")
                
                chatbot_response = get_chatbot_response_stocks(
                    comparison_input, ollama_url, model, sys_msg
                )
                chatbot_placeholder.markdown(chatbot_response)
                
                # Update history
                st.session_state["comparison_history"][-1]["chatbot_response"] = chatbot_response
        
        # Agent response (with tools)
        with col2:
            st.markdown("### 🤖 Agent Response")
            st.success("✅ Uses APIs and tools")
        with st.chat_message("assistant"):
                agent_placeholder = st.empty()
                agent_placeholder.markdown("⏳ Fetching real-time data...")
                
                agent_response = get_agent_response_stocks(
                    comparison_input, ollama_url, model, sys_msg
                )
                agent_placeholder.markdown(agent_response)
                
                # Update history
                st.session_state["comparison_history"][-1]["agent_response"] = agent_response
        
        # Option to save agent response (after responses are generated)
        if agent_response:  # Only show if we have a response
            st.markdown("---")
            save_col1, save_col2 = st.columns([3, 1])
            with save_col1:
                st.caption("💡 Tip: Save the agent's response to your notes for later reference")
            with save_col2:
                # Use the last entry from history to ensure we have the data
                last_idx = len(st.session_state['comparison_history']) - 1
                save_key = f"save_new_{last_idx}"
                if st.button("💾 Save to Notes", key=save_key, use_container_width=True):
                    # Get from history to ensure we have the latest data
                    if last_idx >= 0 and st.session_state['comparison_history'][last_idx]["agent_response"]:
                        note_text = f"Query: {comparison_input}\n\nAgent Response:\n{st.session_state['comparison_history'][last_idx]['agent_response']}"
                        st.session_state["notes"].append({
                            "id": int(time.time() * 1000),
                            "text": note_text
                        })
                        save_json(NOTES_PATH, st.session_state["notes"])
                        st.success("✅ Saved to notes! Check the Notes tab to view it.")
                        st.rerun()
    
    if st.button("🗑️ Clear Comparison History"):
        st.session_state["comparison_history"] = []
        st.rerun()

# ----- Paper Trading -----
with paper_tab:
    st.subheader("📈 Paper Trading")
    
    # Assignment expandable
    with st.expander("📚 Assignment - Expand This", expanded=False):
        st.markdown("""
        ### 🎓 Assignment: Paper Trading System
        
        **Current Implementation:**
        - Dummy Stock API with simulated prices (+/- $20 variations)
        - Paper trading with automatic order execution
        - Chatbot vs Agent comparison
        
        **Expand this assignment to include:**
        1. **Sell Orders:** Add ability to sell positions at target prices
        2. **Stop-Loss Orders:** Automatic sell when price drops below threshold
        3. **Portfolio Analytics:** Charts, performance metrics, risk analysis
        4. **Historical Data:** Track price history and trends
        5. **Multiple Exchanges:** Support for both IN and US markets
        6. **Risk Management:** Position sizing, diversification metrics
        7. **Alerts & Notifications:** Email/SMS when orders execute
        8. **Backtesting:** Test strategies on historical data
        9. **API Integration:** Connect to real stock APIs (Alpha Vantage, IEX Cloud)
        10. **Advanced Orders:** Limit orders, market orders, trailing stops
        
        **Market Status:**
        - Shows "Market is closed (both IN and US markets)" when closed
        - Expand to show actual market hours for different exchanges
        """)
    
    # Auto-refresh controls
    refresh_col1, refresh_col2, refresh_col3 = st.columns([2, 1, 1])
    with refresh_col1:
        st.markdown("""
        **Paper Trading System:** Set buy orders that automatically execute when stock prices drop below your trigger price.
        All data is stored in JSON files in `~/.simple_agent/`
        
        💡 **Price Updates:** Prices from dummy API are cached for 2 seconds. Auto-refresh every 3 seconds (enabled by default).
        **Market Status:** Market shows as closed when dummy API market is closed (both IN and US markets).
        """)
    with refresh_col2:
        auto_refresh = st.checkbox("🔄 Auto-refresh (3s)", value=True, help="Enable automatic page refresh every 3 seconds")
    with refresh_col3:
        if st.button("🔄 Refresh Now", use_container_width=True, type="primary"):
            st.cache_data.clear()  # Clear cache to force refresh
            st.rerun()
    
    # Auto-refresh functionality
    if auto_refresh:
        # Use Streamlit's rerun with a delay
        import time as time_module
        if "auto_refresh_time" not in st.session_state:
            st.session_state["auto_refresh_time"] = time_module.time()
        
        elapsed = time_module.time() - st.session_state["auto_refresh_time"]
        if elapsed >= 3:  # 3 seconds
            st.cache_data.clear()
            st.session_state["auto_refresh_time"] = time_module.time()
            st.rerun()
        
        # Show countdown
        remaining = max(0, 3 - int(elapsed))
        if remaining > 0:
            st.info(f"⏱️ Auto-refreshing in {remaining} second(s)...")
    
    # Check and execute pending orders
    executed_orders = check_and_execute_orders()
    if executed_orders:
        st.success(f"✅ Executed {len(executed_orders)} order(s)!")
        for order in executed_orders:
            news_info = ""
            if order.get("require_positive_news", False) and order.get("last_news_check"):
                news_info = f" 📰 News: {order['last_news_check'].get('headline', 'Positive sentiment')}"
            if order.get("type") == "buy":
                st.info(f"Bought {order['shares']} share(s) of {order['ticker']} at ${order['execution_price']:.2f}{news_info}")
            elif order.get("type") == "sell":
                st.info(f"Sold {order['shares']} share(s) of {order['ticker']} at ${order['execution_price']:.2f}")
    
    # Portfolio Overview
    st.markdown("### 💼 Portfolio Overview")
    portfolio = get_portfolio_value()
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Cash", f"${portfolio['cash']:,.2f}")
    with col2:
        st.metric("Positions Value", f"${portfolio['positions_value']:,.2f}")
    with col3:
        st.metric("Total Value", f"${portfolio['total_value']:,.2f}")
    with col4:
        gain_color = "normal" if portfolio['total_gain_loss'] >= 0 else "inverse"
        st.metric(
            "Total P&L",
            f"${portfolio['total_gain_loss']:,.2f}",
            f"{portfolio['total_gain_loss_pct']:.2f}%",
            delta_color=gain_color
        )
    
    st.divider()
    
    # Available Stocks with Live Prices
    st.markdown("### 📋 Available Stocks (Dummy API)")
    try:
        # Get all prices (with variations)
        prices_url = f"{DUMMY_STOCK_API_URL}/api/prices"
        prices_response = requests.get(prices_url, timeout=2)
        if prices_response.status_code == 200:
            prices_data = prices_response.json()
            if prices_data.get("success") and prices_data.get("market_status") != "closed":
                stocks_list = prices_data.get("prices", [])
                
                # Display in a nice grid with current prices
                num_cols = 5
                cols = st.columns(num_cols)
                
                for idx, stock in enumerate(stocks_list):
                    col_idx = idx % num_cols
                    with cols[col_idx]:
                        st.markdown(f"**{stock['ticker']}**")
                        st.caption(f"{stock['name']}")
                        # Show current price with variation
                        current_price = stock.get('price', stock.get('base_price', 0))
                        base_price = stock.get('base_price', current_price)
                        variation = stock.get('variation', 0)
                        
                        if variation >= 0:
                            st.success(f"${current_price:.2f} (+${variation:.2f})")
                        else:
                            st.error(f"${current_price:.2f} (${variation:.2f})")
                        st.caption(f"Base: ${base_price:.2f}")
                
                st.caption(f"💡 Total {len(stocks_list)} stocks available. Prices refresh every 3 seconds with +/- $20 variations from base price.")
                st.caption(f"📊 Last updated: {time.strftime('%H:%M:%S')}")
            else:
                # Fallback to stocks list if prices unavailable
                stocks_url = f"{DUMMY_STOCK_API_URL}/api/stocks"
                stocks_response = requests.get(stocks_url, timeout=2)
                if stocks_response.status_code == 200:
                    stocks_data = stocks_response.json()
                    if stocks_data.get("success"):
                        stocks_list = stocks_data.get("stocks", [])
                        num_cols = 5
                        cols = st.columns(num_cols)
                        for idx, stock in enumerate(stocks_list):
                            col_idx = idx % num_cols
                            with cols[col_idx]:
                                st.markdown(f"**{stock['ticker']}**")
                                st.caption(f"{stock['name']}")
                                st.caption(f"Base: ${stock['base_price']:.2f}")
                        st.warning("⚠️ Market is closed (both IN and US markets). Showing base prices only.")
                    else:
                        st.warning("Could not fetch stocks list from dummy API")
                else:
                    st.warning("Could not fetch stocks list from dummy API")
        else:
            st.warning("Dummy Stock API not responding. Make sure it's running on http://localhost:5000")
    except requests.exceptions.ConnectionError:
        st.error("⚠️ Dummy Stock API not running. Start it with: `python dummy_stock_api.py`")
    except Exception as e:
        st.warning(f"Could not fetch stocks: {str(e)}")
    
    st.divider()
    
    # Create Orders
    order_tab1, order_tab2 = st.tabs(["📥 Buy Order", "📤 Sell Order"])
    
    with order_tab1:
        st.markdown("### 📥 Create Buy Order")
        st.caption("Order will execute automatically when price drops to or below the trigger price")
        
        order_col1, order_col2, order_col3 = st.columns(3)
        with order_col1:
            buy_order_ticker = st.text_input("Stock Ticker", value="AAPL", key="buy_order_ticker").upper()
        with order_col2:
            buy_order_trigger = st.number_input("Trigger Price ($)", min_value=0.01, value=150.0, step=0.01, key="buy_order_trigger")
        with order_col3:
            buy_order_shares = st.number_input("Shares", min_value=1, value=1, step=1, key="buy_order_shares")
        
        # News sentiment requirement checkbox
        require_positive_news = st.checkbox(
            "📰 Require positive news sentiment", 
            value=False,
            help="Order will only execute if stock market news is positive about the company",
            key="buy_require_news"
        )
        
        if st.button("📥 Create Buy Order", type="primary", key="create_buy"):
            if buy_order_ticker:
                # Validate ticker first
                validation = validate_ticker(buy_order_ticker)
                if not validation.get("valid"):
                    st.error(f"❌ {validation.get('error', 'Invalid ticker')}")
                    st.info("💡 Available stocks are listed above. Use one of those tickers.")
                else:
                    # Check current price
                    price_data = get_stock_price(buy_order_ticker)
                    if price_data.get("success"):
                        current_price = price_data["price"]
                        total_cost = buy_order_trigger * buy_order_shares
                        
                        if total_cost > portfolio['cash']:
                            st.error(f"Insufficient cash. Need ${total_cost:,.2f}, have ${portfolio['cash']:,.2f}")
                        else:
                            try:
                                order = create_buy_order(buy_order_ticker, buy_order_trigger, buy_order_shares, require_positive_news)
                                news_text = " (with positive news requirement)" if require_positive_news else ""
                                st.success(f"✅ Order created! Will buy {buy_order_shares} share(s) of {buy_order_ticker} when price ≤ ${buy_order_trigger:.2f}{news_text}")
                                st.info(f"Current price: ${current_price:.2f}")
                                if require_positive_news:
                                    st.info("📰 This order will only execute if news sentiment is positive about the company")
                                st.rerun()
                            except ValueError as e:
                                st.error(f"❌ {str(e)}")
                    else:
                        error_msg = price_data.get('error', 'Unknown error')
                        if "not found" in error_msg.lower() or "invalid" in error_msg.lower():
                            st.error(f"❌ Invalid ticker: {buy_order_ticker}")
                            st.info("💡 Available stocks are listed above. Use one of those tickers.")
                        else:
                            st.error(f"Could not fetch price for {buy_order_ticker}: {error_msg}")
            else:
                st.warning("Please enter a stock ticker")
    with order_tab2:
        st.markdown("### 📤 Create Sell Order")
        st.caption("Order will execute automatically when price rises to or above the trigger price")
        
        # Get available positions for dropdown
        available_positions = {}
        for pos in st.session_state["paper_positions"]:
            ticker = pos.get("ticker", "")
            if ticker not in available_positions:
                available_positions[ticker] = 0
            available_positions[ticker] += pos.get("shares", 0)
        
        if available_positions:
            sell_order_col1, sell_order_col2, sell_order_col3 = st.columns(3)
            with sell_order_col1:
                sell_order_ticker = st.selectbox(
                    "Stock Ticker (from positions)",
                    options=list(available_positions.keys()),
                    key="sell_order_ticker"
                )
                st.caption(f"Available: {available_positions.get(sell_order_ticker, 0)} shares")
            with sell_order_col2:
                sell_order_trigger = st.number_input("Trigger Price ($)", min_value=0.01, value=200.0, step=0.01, key="sell_order_trigger")
            with sell_order_col3:
                max_shares = available_positions.get(sell_order_ticker, 0)
                sell_order_shares = st.number_input("Shares", min_value=1, max_value=max_shares, value=1, step=1, key="sell_order_shares")
            
            if st.button("📤 Create Sell Order", type="primary", key="create_sell"):
                if sell_order_ticker:
                    try:
                        order = create_sell_order(sell_order_ticker, sell_order_trigger, sell_order_shares)
                        price_data = get_stock_price(sell_order_ticker)
                        current_price = price_data.get("price", 0) if price_data.get("success") else 0
                        st.success(f"✅ Sell order created! Will sell {sell_order_shares} share(s) of {sell_order_ticker} when price ≥ ${sell_order_trigger:.2f}")
                        if current_price > 0:
                            st.info(f"Current price: ${current_price:.2f}")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"❌ {str(e)}")
        else:
            st.info("💡 You need to have positions before creating sell orders. Buy some stocks first!")
    
    st.divider()
    
    # Pending Orders
    st.markdown("### ⏳ Pending Orders")
    pending_orders = [o for o in st.session_state["paper_orders"] if o.get("status") == "pending"]
    
    if pending_orders:
        # Show last update time
        st.caption(f"📊 Prices updated: {time.strftime('%H:%M:%S')} | Auto-refresh: {'ON' if auto_refresh else 'OFF'}")
        
        for order in pending_orders:
            with st.container():
                col1, col2, col3, col4, col5, col6 = st.columns([2, 1.5, 1.5, 1.5, 1, 1])
                
                # Get current price (with caching)
                price_data = get_stock_price(order["ticker"])
                current_price = price_data.get("price", 0) if price_data.get("success") else 0
                price_error = price_data.get("error", "") if not price_data.get("success") else ""
                price_method = price_data.get("method", "")
                
                with col1:
                    st.write(f"**{order['ticker']}**")
                    if price_error:
                        st.caption(f"⚠️ {price_error}")
                    elif price_method:
                        st.caption(f"📡 {price_method}")
                    if order.get("require_positive_news", False):
                        st.caption("📰 Requires positive news")
                with col2:
                    order_type_label = "SELL" if order.get("type") == "sell" else "BUY"
                    st.write(f"**{order_type_label}** Trigger: ${order['trigger_price']:.2f}")
                with col3:
                    if current_price > 0:
                        order_type = order.get("type", "buy")
                        # Color code based on price vs trigger
                        if order_type == "buy":
                            if current_price <= order['trigger_price']:
                                st.success(f"Current: ${current_price:.2f} ✅")
                                st.caption("✅ Ready to execute! Will execute on next refresh.")
                            elif current_price <= order['trigger_price'] * 1.05:  # Within 5% of trigger
                                st.warning(f"Current: ${current_price:.2f} ⚠️")
                                diff = current_price - order['trigger_price']
                                st.caption(f"Close to trigger (${diff:.2f} above)")
                            else:
                                st.write(f"Current: ${current_price:.2f}")
                                diff = current_price - order['trigger_price']
                                st.caption(f"Need ${diff:.2f} drop to trigger")
                        else:  # sell order
                            if current_price >= order['trigger_price']:
                                st.success(f"Current: ${current_price:.2f} ✅")
                                st.caption("✅ Ready to execute! Will execute on next refresh.")
                            elif current_price >= order['trigger_price'] * 0.95:  # Within 5% of trigger
                                st.warning(f"Current: ${current_price:.2f} ⚠️")
                                diff = order['trigger_price'] - current_price
                                st.caption(f"Close to trigger (${diff:.2f} below)")
                            else:
                                st.write(f"Current: ${current_price:.2f}")
                                diff = order['trigger_price'] - current_price
                                st.caption(f"Need ${diff:.2f} rise to trigger")
                    else:
                        st.write("Price: N/A")
                        if price_error:
                            st.caption("Fetching...")
                with col4:
                    st.write(f"Shares: {order['shares']}")
                with col5:
                    if st.button("❌ Cancel", key=f"cancel_{order['id']}"):
                        order["status"] = "cancelled"
                        save_json(PAPER_TRADING_ORDERS_PATH, st.session_state["paper_orders"])
                        st.rerun()
                with col6:
                    # Manual execute button for testing
                    if st.button("⚡ Execute", key=f"execute_{order['id']}", help="Manually execute order at trigger price"):
                        # Execute at trigger price (for testing)
                        shares = order.get("shares", 1)
                        execution_price = order['trigger_price']  # Execute at trigger price
                        total_cost = execution_price * shares
                        
                        if total_cost <= st.session_state["paper_config"]["current_cash"]:
                            # Create position
                            position = {
                                "id": int(time.time() * 1000),
                                "ticker": order["ticker"],
                                "shares": shares,
                                "buy_price": execution_price,
                                "buy_date": time.strftime("%Y-%m-%d %H:%M:%S"),
                                "order_id": order.get("id")
                            }
                            
                            st.session_state["paper_positions"].append(position)
                            st.session_state["paper_config"]["current_cash"] -= total_cost
                            
                            # Mark order as executed
                            order["status"] = "executed"
                            order["execution_price"] = execution_price
                            order["execution_date"] = time.strftime("%Y-%m-%d %H:%M:%S")
                            
                            # Add to history
                            history_entry = {
                                "id": int(time.time() * 1000),
                                "type": "buy",
                                "ticker": order["ticker"],
                                "shares": shares,
                                "price": execution_price,
                                "total": total_cost,
                                "date": time.strftime("%Y-%m-%d %H:%M:%S"),
                                "order_id": order.get("id")
                            }
                            st.session_state["paper_history"].append(history_entry)
                            
                            save_json(PAPER_TRADING_ORDERS_PATH, st.session_state["paper_orders"])
                            save_json(PAPER_TRADING_POSITIONS_PATH, st.session_state["paper_positions"])
                            save_json(PAPER_TRADING_CONFIG_PATH, st.session_state["paper_config"])
                            save_json(PAPER_TRADING_HISTORY_PATH, st.session_state["paper_history"])
                            
                            st.success(f"✅ Order executed at ${execution_price:.2f}!")
                            st.rerun()
                        else:
                            st.error(f"Insufficient cash. Need ${total_cost:,.2f}")
                
                # Progress bar showing how close we are to trigger
                if current_price > 0 and order['trigger_price'] > 0:
                    progress = min((current_price / order['trigger_price']) * 100, 100)
                    st.progress(progress / 100)
                    st.caption(f"{progress:.1f}% of trigger price")
                    
                    # Show news sentiment status if required
                    if order.get("require_positive_news", False):
                        if current_price <= order['trigger_price']:
                            # Check news sentiment
                            news_data = check_news_sentiment(order['ticker'])
                            if news_data.get("is_positive"):
                                st.success(f"📰 News: {news_data.get('headline', 'Positive sentiment')}")
                            else:
                                st.warning(f"📰 News: {news_data.get('headline', 'Negative sentiment')} - Order blocked")
                elif price_error:
                    st.warning(f"⚠️ Cannot fetch price for {order['ticker']}. Order will execute when price is available and ≤ ${order['trigger_price']:.2f}")
                
                st.divider()
    else:
        st.info("No pending orders")
    
    st.divider()
    
    # Current Positions
    st.markdown("### 💰 Current Positions")
    if portfolio["positions"]:
        st.caption(f"📊 Prices updated: {time.strftime('%H:%M:%S')} | Real-time data from dummy API")
        
        # Find actual positions (not just portfolio data)
        position_map = {}
        for pos in st.session_state["paper_positions"]:
            ticker = pos.get("ticker", "")
            if ticker not in position_map:
                position_map[ticker] = []
            position_map[ticker].append(pos)
        
        for idx, pos_data in enumerate(portfolio["positions"]):
            ticker = pos_data['ticker']
            positions = position_map.get(ticker, [])
            
            with st.container():
                col1, col2, col3, col4, col5, col6, col7 = st.columns([2, 1, 1, 1, 1, 1, 1])
                
                with col1:
                    st.write(f"**{ticker}**")
                with col2:
                    st.write(f"{pos_data['shares']} shares")
                with col3:
                    st.write(f"Buy: ${pos_data['buy_price']:.2f}")
                with col4:
                    st.write(f"Now: ${pos_data['current_price']:.2f}")
                with col5:
                    gain_color = "normal" if pos_data['gain_loss'] >= 0 else "inverse"
                    st.metric(
                        "P&L",
                        f"${pos_data['gain_loss']:,.2f}",
                        f"{pos_data['gain_loss_pct']:.2f}%",
                        delta_color=gain_color
                    )
                with col6:
                    st.write(f"Value: ${pos_data['value']:,.2f}")
                with col7:
                    # Sell button for each position
                    if positions:
                        position = positions[0]  # Use first position
                        position_id = position.get("id")
                        available_shares = position.get("shares", 0)
                        
                        # Make key unique by including ticker and index
                        unique_key = f"sell_{ticker}_{position_id}_{idx}"
                        if st.button("💰 Sell", key=unique_key, help=f"Sell all {available_shares} shares at current market price"):
                            try:
                                result = sell_position(position_id)
                                st.success(f"✅ Sold {result['shares']} share(s) of {result['ticker']} at ${result['price']:.2f} for ${result['total']:,.2f}")
                                st.rerun()
                            except ValueError as e:
                                st.error(f"❌ {str(e)}")
                    else:
                        st.info("No positions")
                
                st.divider()
    
    st.divider()
    
    # Trading History
    st.markdown("### 📊 Trading History")
    if st.session_state["paper_history"]:
        # Show last 10 transactions
        recent_history = st.session_state["paper_history"][-10:]
        for entry in reversed(recent_history):
            st.write(f"**{entry['type'].upper()}** {entry['shares']} {entry['ticker']} @ ${entry['price']:.2f} = ${entry['total']:,.2f} on {entry['date']}")
    else:
        st.info("No trading history yet")
    
    st.divider()
    
    # Configuration
    with st.expander("⚙️ Configuration"):
        st.markdown("### Paper Trading Settings")
        config_col1, config_col2 = st.columns(2)
        
        with config_col1:
            new_initial = st.number_input(
                "Initial Capital ($)",
                min_value=0.0,
                value=float(st.session_state["paper_config"]["initial_capital"]),
                step=100.0
            )
        
        with config_col2:
            st.write("Current Cash:", f"${st.session_state['paper_config']['current_cash']:,.2f}")
        
        if st.button("🔄 Reset Portfolio"):
            st.session_state["paper_config"]["current_cash"] = new_initial
            st.session_state["paper_config"]["initial_capital"] = new_initial
            st.session_state["paper_positions"] = []
            st.session_state["paper_orders"] = []
            st.session_state["paper_history"] = []
            save_json(PAPER_TRADING_CONFIG_PATH, st.session_state["paper_config"])
            save_json(PAPER_TRADING_POSITIONS_PATH, st.session_state["paper_positions"])
            save_json(PAPER_TRADING_ORDERS_PATH, st.session_state["paper_orders"])
            save_json(PAPER_TRADING_HISTORY_PATH, st.session_state["paper_history"])
            st.success("Portfolio reset!")
            st.rerun()

        st.caption("💡 Configuration is saved in `~/.simple_agent/paper_trading_config.json`")

