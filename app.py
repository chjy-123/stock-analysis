"""Streamlit dashboard for A-share screening and diagnosis."""
import json
import os
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from analyst import AStockAnalyst, _code_to_ts

st.set_page_config(page_title="A股量化选股诊断", page_icon="📊", layout="wide")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RESULT_CACHE = DATA_DIR / "screen_result.json"
JOURNAL_PATH = DATA_DIR / "journal.json"

SECTOR_KEYWORDS = {
    "光通信/光模块": ["中际旭创", "新易盛", "天孚通信", "亨通光电", "光迅科技", "长飞光纤", "烽火通信"],
    "半导体/芯片": ["兆易创新", "澜起科技", "长电科技", "寒武纪", "中芯国际", "海光信息", "韦尔股份"],
    "消费电子/元器件": ["京东方", "TCL科技", "蓝思科技", "立讯精密", "东山精密", "三环集团"],
    "PCB/电路板": ["沪电股份", "深南电路", "兴森科技", "胜宏科技", "生益科技"],
    "电力/能源": ["大唐发电", "华电能源", "华能电力", "国电电力", "三峡能源"],
    "新能源车": ["宁德时代", "阳光电源", "三花智控", "麦格米特"],
    "有色金属/稀土": ["紫金矿业", "洛阳钼业", "中国铝业", "北方稀土", "厦门钨业"],
    "银行": ["工商银行", "中国银行", "农业银行", "招商银行", "建设银行", "交通银行"],
    "通信/设备": ["中兴通讯", "中天科技"],
    "软件/互联网": ["东方财富", "蓝色光标", "达实智能"],
}


def classify_sector(name: str) -> str:
    for sector, keywords in SECTOR_KEYWORDS.items():
        if any(kw in str(name) for kw in keywords):
            return sector
    return "其他"


@st.cache_resource
def get_analyst():
    return AStockAnalyst()


def load_journal():
    if JOURNAL_PATH.exists():
        return json.loads(JOURNAL_PATH.read_text(encoding="utf-8"))
    return []


def save_journal_entry(date, content):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    entries = load_journal()
    for entry in entries:
        if entry["date"] == date:
            entry["content"] = content
            entry["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            break
    else:
        entries.append({"date": date, "content": content, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    entries.sort(key=lambda x: x["date"], reverse=True)
    JOURNAL_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")


ANA = get_analyst()

st.sidebar.title("📊 选股参数")
top_n = st.sidebar.slider("成交额排名前 N 只", 30, 200, 100, 10)
lookback = st.sidebar.slider("连续达标天数", 2, 5, 3)
sort_by = st.sidebar.radio("排名依据", ["成交额(amount)", "成交量(vol)"], index=0)
by = "amount" if "amount" in sort_by else "vol"
price_filter = st.sidebar.radio("涨跌过滤", ["全部", "仅上涨", "仅下跌", "涨超5%", "跌超5%"], index=0)
sector_filter = st.sidebar.multiselect("板块过滤", options=list(SECTOR_KEYWORDS.keys()), default=[])
use_cache = st.sidebar.checkbox("使用缓存", value=True)
run_btn = st.sidebar.button("🔄 运行筛选", type="primary", use_container_width=True)

st.sidebar.markdown("---")
st.sidebar.caption("数据源: Tushare + AkShare；AI: DeepSeek（可选）")


def load_cached_result():
    if not RESULT_CACHE.exists():
        return None
    cached = json.loads(RESULT_CACHE.read_text(encoding="utf-8"))
    if cached.get("by") != by or cached.get("lookback") != lookback:
        return None
    # Only fetch names if any cached stock is missing its name
    need_names = any(not (s.get("name") or "").strip() for s in cached.get("stocks", []))
    names = ANA._get_names() if need_names else {}
    stocks = []
    for s in cached.get("stocks", []):
        code = s["code"]
        stocks.append({
            "ts_code": _code_to_ts(code),
            "code": code,
            "name": (s.get("name") or "").strip() or names.get(code, ""),
            "ranks": s.get("ranks", []),
            "pct_chgs": s.get("pct_chgs", []),
            "avg_rank": s.get("avg_rank", 999),
            "price": s.get("price", 0),
            "pct_chg": s.get("pct_chg", 0),
            "amount_yi": s.get("amount_yi", 0),
            "volume_wan": s.get("volume_wan", 0),
            "vol_ratio": s.get("vol_ratio", 1.0),
        })
    return {**cached, "stocks": stocks, "total": len(stocks)}


def run_screening():
    if use_cache:
        cached = load_cached_result()
        if cached and cached.get("stocks"):
            return cached
    return ANA.screen_volume(top_n=top_n, lookback=lookback, by=by, save=True)


st.title("📊 A股量化选股诊断")
st.caption("筛选连续多日成交额/成交量靠前个股，辅助观察资金关注度、板块分布和市场情绪。仅供研究，不构成投资建议。")

if run_btn or ("screen_result" not in st.session_state and use_cache and RESULT_CACHE.exists()):
    with st.spinner("正在获取或读取筛选数据..."):
        result = run_screening()
    if result and result.get("stocks"):
        st.session_state.screen_result = result
    else:
        st.error("筛选结果为空，请检查数据源、缓存或参数。")

result = st.session_state.get("screen_result")
if not result:
    st.info("左侧调整参数后点击运行筛选。")
    st.stop()

stocks = result.get("stocks", [])
dates = result.get("dates", [])
df = pd.DataFrame(stocks)
if df.empty:
    st.warning("当前没有可展示的股票。")
    st.stop()

df["sector"] = df["name"].apply(classify_sector)
df["trend"] = df["ranks"].apply(lambda r: "提升" if len(r) >= 2 and r[0] < r[-1] else "下降" if len(r) >= 2 and r[0] > r[-1] else "稳定")
df["rank_str"] = df["ranks"].apply(lambda r: " → ".join(str(x) for x in r))

if price_filter == "仅上涨":
    df = df[df["pct_chg"] > 0]
elif price_filter == "仅下跌":
    df = df[df["pct_chg"] < 0]
elif price_filter == "涨超5%":
    df = df[df["pct_chg"] >= 5]
elif price_filter == "跌超5%":
    df = df[df["pct_chg"] <= -5]
if sector_filter:
    df = df[df["sector"].isin(sector_filter)]

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("入选股票", f"{len(df)} / {result.get('total', len(stocks))}")
m2.metric("上涨/下跌", f"{int((df['pct_chg'] > 0).sum())}/{int((df['pct_chg'] < 0).sum())}")
m3.metric("平均涨跌", f"{df['pct_chg'].mean():+.2f}%")
m4.metric("总成交额", f"{df['amount_yi'].sum():.0f} 亿")
m5.metric("数据天数", f"{len(dates)} 天")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["🏭 板块分析", "📋 个股列表", "📊 市场情绪", "🧠 AI 分析", "📝 每日复盘"])

with tab1:
    st.subheader("板块资金全景")
    sector_stats = df.groupby("sector").agg(
        入选数量=("code", "count"),
        总成交额=("amount_yi", "sum"),
        平均涨跌=("pct_chg", "mean"),
        上涨家数=("pct_chg", lambda x: int((x > 0).sum())),
        下跌家数=("pct_chg", lambda x: int((x < 0).sum())),
    ).reset_index().sort_values("总成交额", ascending=False)
    fig = px.bar(sector_stats, x="sector", y="总成交额", color="平均涨跌", text="入选数量", height=420)
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(sector_stats, use_container_width=True, height=360)

with tab2:
    st.subheader("个股列表")
    search = st.text_input("搜索股票", placeholder="代码或名称")
    show = df.copy()
    if search:
        show = show[show["code"].astype(str).str.contains(search) | show["name"].astype(str).str.contains(search)]
    table = show[["code", "name", "rank_str", "avg_rank", "price", "pct_chg", "amount_yi", "vol_ratio", "sector", "trend"]].rename(columns={
        "code": "代码", "name": "名称", "rank_str": "逐日排名", "avg_rank": "均排名", "price": "收盘价",
        "pct_chg": "最新涨跌%", "amount_yi": "成交额(亿)", "vol_ratio": "量比", "sector": "板块", "trend": "趋势",
    })
    st.dataframe(table, use_container_width=True, height=600)

with tab3:
    st.subheader("实时市场情绪")
    if st.button("刷新情绪数据"):
        st.cache_data.clear()

    @st.cache_data(ttl=120)
    def get_sentiment():
        return ANA.market_sentiment()

    sentiment = get_sentiment()
    ad = sentiment.get("advance_decline") if sentiment else None
    if ad:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("情绪评分", f"{sentiment['composite_score']}/100", sentiment.get("sentiment_label", ""))
        c2.metric("上涨/下跌/平盘", f"{ad['up']}/{ad['down']}/{ad['flat']}")
        c3.metric("涨停/跌停", f"{sentiment.get('limit_up')} / {sentiment.get('limit_down')}")
        c4.metric("样本数", ad["total"])
        dist = sentiment.get("distribution") or {}
        st.plotly_chart(px.bar(pd.DataFrame({"区间": list(dist.keys()), "家数": list(dist.values())}), x="区间", y="家数", height=360), use_container_width=True)
    else:
        st.info("市场情绪数据暂不可用。")

with tab4:
    st.subheader("AI 智能分析")
    stock_options = [f"{r['code']} {r['name']}" for _, r in df.iterrows()]
    ai_stock = st.selectbox("选择股票", stock_options)
    question = st.text_input("分析问题", value="请从资金面、技术面、风险点和操作边界做简洁分析。")
    run_ai = st.button("开始分析", type="primary")
    if run_ai:
        code = ai_stock.split()[0]
        sr = df[df["code"] == code].iloc[0]
        # Convert numpy types to Python native types for safe JSON serialization
        stock_row = {k: (float(v) if isinstance(v, (np.integer, np.floating)) else int(v) if isinstance(v, np.bool_) else v) for k, v in sr.to_dict().items()}
        with st.spinner("正在分析..."):
            try:
                diag = ANA.diagnose(code)
                sentiment = ANA.market_sentiment()
                answer = ANA.ai_analyze(code=code, stock_row=stock_row, diag=diag, sentiment=sentiment, question=question)
                st.markdown(answer["content"])
            except Exception as exc:
                st.error(f"AI 分析出错: {exc}")

with tab5:
    st.subheader("每日复盘笔记")
    today = datetime.now().strftime("%Y-%m-%d")
    entries = load_journal()
    current = next((x.get("content", "") for x in entries if x.get("date") == today), "")
    notes = st.text_area("今日笔记", value=current, height=220)
    if st.button("保存笔记", type="primary"):
        if notes.strip():
            save_journal_entry(today, notes.strip())
            st.success("已保存")
        else:
            st.warning("内容不能为空")
    st.markdown("---")
    for entry in entries:
        with st.expander(entry.get("date", "")):
            st.markdown(entry.get("content", ""))
            st.caption(entry.get("updated_at") or entry.get("created_at", ""))
