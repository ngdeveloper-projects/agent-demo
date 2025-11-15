# 📈 Stock Agent - AI-Powered Paper Trading System

An intelligent stock trading agent built with Streamlit and Ollama that demonstrates the difference between a chatbot and an AI agent. Features autonomous stock trading with price triggers and news sentiment analysis.

## 🎯 Features

- **🤖 Chatbot vs Agent Comparison**: Side-by-side demonstration of chatbot responses vs agent actions
- **📈 Paper Trading System**: Simulated stock trading with automatic order execution
- **📰 News Sentiment Analysis**: Autonomous buying based on positive news sentiment
- **💰 Buy & Sell Orders**: Create buy orders (price drops) and sell orders (price rises)
- **📊 Real-time Portfolio Tracking**: Live portfolio value, P&L, and position management
- **🔄 Auto-refresh**: Automatic price updates every 3 seconds
- **💾 Persistent Storage**: All data stored in JSON files

## 🛠️ Prerequisites

### For Mac:
- Python 3.8 or higher
- pip (Python package manager)
- Ollama installed and running
- Git (for cloning)

### For Windows:
- Python 3.8 or higher
- pip (Python package manager)
- Ollama installed and running
- Git (for cloning)

## 📦 Installation

### Mac Installation

1. **Install Python** (if not already installed):
   ```bash
   # Check if Python is installed
   python3 --version
   
   # If not installed, install via Homebrew:
   brew install python3
   ```

2. **Install Ollama**:
   ```bash
   # Download and install from https://ollama.ai
   # Or use Homebrew:
   brew install ollama
   
   # Start Ollama service
   ollama serve
   ```

3. **Pull Required Model**:
   ```bash
   ollama pull qwen2.5:0.5b
   ```

4. **Clone the Repository**:
   ```bash
   git clone https://github.com/ngdeveloper-projects/agent-demo.git
   cd agent-demo
   ```

5. **Create Virtual Environment**:
   ```bash
   python3 -m venv ai-agent
   source ai-agent/bin/activate
   ```

6. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

### Windows Installation

1. **Install Python**:
   - Download from https://www.python.org/downloads/
   - During installation, check "Add Python to PATH"
   - Verify installation:
     ```cmd
     python --version
     ```

2. **Install Ollama**:
   - Download from https://ollama.ai/download
   - Run the installer
   - Ollama will start automatically

3. **Pull Required Model**:
   ```cmd
   ollama pull qwen2.5:0.5b
   ```

4. **Clone the Repository**:
   ```cmd
   git clone https://github.com/ngdeveloper-projects/agent-demo.git
   cd agent-demo
   ```

5. **Create Virtual Environment**:
   ```cmd
   python -m venv ai-agent
   ai-agent\Scripts\activate
   ```

6. **Install Dependencies**:
   ```cmd
   pip install -r requirements.txt
   ```

## 🚀 Running the Application

### Mac

1. **Start the Dummy Stock API** (Terminal 1):
   ```bash
   cd /path/to/agent-demo
   source ai-agent/bin/activate
   python dummy_stock_api.py
   ```
   The API will run on `http://localhost:5000`

2. **Start the Streamlit App** (Terminal 2):
   ```bash
   cd /path/to/agent-demo
   source ai-agent/bin/activate
   streamlit run streamlit_ollama_agent.py
   ```
   The app will open at `http://localhost:8501`

### Windows

1. **Start the Dummy Stock API** (Command Prompt 1):
   ```cmd
   cd C:\path\to\agent-demo
   ai-agent\Scripts\activate
   python dummy_stock_api.py
   ```
   The API will run on `http://localhost:5000`

2. **Start the Streamlit App** (Command Prompt 2):
   ```cmd
   cd C:\path\to\agent-demo
   ai-agent\Scripts\activate
   streamlit run streamlit_ollama_agent.py
   ```
   The app will open at `http://localhost:8501`

### Using the Startup Script (Mac/Linux only)

Alternatively, you can use the provided startup script:

```bash
chmod +x start_services.sh
./start_services.sh
```

## 📋 Dependencies

All dependencies are listed in `requirements.txt`:

- `streamlit>=1.39.0` - Web application framework
- `requests>=2.31.0` - HTTP library for API calls
- `rich>=13.7.0` - Terminal formatting
- `typer>=0.12.3` - CLI framework
- `yfinance>=0.2.0` - Stock market data (optional)
- `flask>=3.0.0` - Web framework for dummy stock API

## 🎮 Usage

### 1. Chatbot vs Agent Tab

- Enter queries like:
  - "What are today's top stocks?"
  - "Buy AAPL if price drops below $150"
  - "Show me stock market data"
- Compare how chatbot (text-only) vs agent (with API access) responds

### 2. Paper Trading Tab

#### Creating Buy Orders:
1. Go to "📥 Buy Order" tab
2. Enter stock ticker (e.g., AAPL)
3. Set trigger price (order executes when price ≤ trigger)
4. Set number of shares
5. Optionally check "Require positive news sentiment"
6. Click "Create Buy Order"

#### Creating Sell Orders:
1. Go to "📤 Sell Order" tab
2. Select a stock you own from dropdown
3. Set trigger price (order executes when price ≥ trigger)
4. Set number of shares to sell
5. Click "Create Sell Order"

#### Selling Positions Immediately:
1. In "Current Positions" section
2. Click "💰 Sell" button next to any position
3. Sells all shares at current market price

## 📊 Available Stocks

The dummy API provides simulated prices for these 10 stocks:

- **AAPL** - Apple Inc.
- **MSFT** - Microsoft Corporation
- **GOOGL** - Alphabet Inc.
- **AMZN** - Amazon.com Inc.
- **TSLA** - Tesla Inc.
- **NVDA** - NVIDIA Corporation
- **META** - Meta Platforms Inc.
- **NFLX** - Netflix Inc.
- **JPM** - JPMorgan Chase & Co.
- **V** - Visa Inc.

Prices vary by +/- $20 from base price and update every 3 seconds.

## 🔧 Configuration

### Ollama Settings

Default settings (can be changed in sidebar):
- **Ollama URL**: `http://localhost:11434`
- **Model**: `qwen2.5:0.5b`

### Paper Trading Settings

- **Initial Capital**: $10,000 (default)
- **Data Storage**: `~/.simple_agent/` directory
- **Auto-refresh**: Every 3 seconds (can be disabled)

## 📁 Project Structure

```
agent-demo/
├── streamlit_ollama_agent.py    # Main Streamlit application
├── dummy_stock_api.py            # Dummy stock price API
├── requirements.txt              # Python dependencies
├── start_services.sh            # Startup script (Mac/Linux)
├── paper_trading_config_example.json  # Example config
└── README.md                     # This file
```

## 🐛 Troubleshooting

### Ollama Connection Error

**Problem**: `404 Client Error: Not Found for url: http://localhost:11434/api/chat`

**Solution**:
1. Ensure Ollama is running: `ollama serve`
2. Pull the model: `ollama pull qwen2.5:0.5b`
3. Check Ollama URL in sidebar settings

### Dummy Stock API Not Running

**Problem**: "Dummy Stock API not running" error

**Solution**:
1. Start the API in a separate terminal: `python dummy_stock_api.py`
2. Verify it's running: `curl http://localhost:5000/health`
3. Check if port 5000 is available

### Port Already in Use

**Problem**: Port 8501 or 5000 already in use

**Solution**:
- **Mac/Linux**: `lsof -ti:8501 | xargs kill -9`
- **Windows**: `netstat -ano | findstr :8501` then `taskkill /PID <PID> /F`

### Module Not Found

**Problem**: `ModuleNotFoundError: No module named 'streamlit'`

**Solution**:
1. Activate virtual environment
2. Install dependencies: `pip install -r requirements.txt`

## 🎓 Assignment Details

This project demonstrates:

1. **Chatbot vs Agent**: Shows how chatbots only use training data while agents use tools/APIs
2. **Autonomous Trading**: Agent makes decisions based on price and news sentiment
3. **Real-time Data**: Fetches live stock prices from API
4. **Action Execution**: Automatically executes trades when conditions are met

## 📝 License

This project is for educational purposes.

## 🤝 Contributing

Feel free to fork and submit pull requests!

## 📧 Support

For issues or questions, please open an issue on GitHub.

---

**Built with ❤️ using Streamlit, Ollama, and Python**

