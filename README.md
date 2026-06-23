# A Stock Analysis

A local A-share screening and diagnosis workspace. It combines Tushare historical data, AkShare realtime data, optional iFinD MCP data, and DeepSeek-powered analysis.

## Setup

Install dependencies:

```bash
pip install -r requirements.txt
```

Set required environment variables before running live data or AI calls:

```powershell
$env:TUSHARE_TOKEN="your_tushare_token"
$env:DEEPSEEK_API_KEY="your_deepseek_key"
$env:IFIND_MCP_KEY="your_ifind_key"
```

`STOCK_ANALYSIS_DATA_DIR` is optional. By default, data is read from and written to the repository's `data` directory.

## Run

Streamlit dashboard:

```bash
streamlit run app.py
```

Command-line diagnosis:

```bash
python analyst.py diag 000725
```

MCP server:

```bash
python mcp_server.py
```

## Notes

This project is for research and review only. Generated analysis is not investment advice.
