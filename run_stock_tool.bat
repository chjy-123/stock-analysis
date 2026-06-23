@echo off
cd /d D:\First cc\stock-analysis
set TUSHARE_TOKEN=e3c1c2610391444f4d85ab5f8f6fd242bccda36b13fe203925e26595
"D:\Program Files\Python311\python.exe" -m streamlit run stock_tool.py --server.port 8502 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
pause
