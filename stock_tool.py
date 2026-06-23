"""Clean stock selection and analysis dashboard.

Run with:
    streamlit run stock_tool.py
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DAILY_DIR = DATA_DIR / "daily"
SCREEN_CACHE = DATA_DIR / "screen_result.json"
JOURNAL_PATH = DATA_DIR / "journal.json"

SECTORS = {
    "光通信": ["中际旭创", "新易盛", "天孚通信", "光迅科技", "亨通光电", "长飞光纤", "烽火通信"],
    "半导体": ["兆易创新", "澜起科技", "长电科技", "寒武纪", "中芯国际", "海光信息", "韦尔股份", "江波龙"],
    "消费电子": ["京东方", "TCL", "蓝思科技", "立讯精密", "东山精密", "胜利精密"],
    "PCB": ["沪电股份", "深南电路", "胜宏科技", "兴森科技", "生益科技"],
    "电力能源": ["大唐发电", "华电", "华能", "国电", "三峡能源", "节能风电"],
    "新能源车": ["宁德时代", "阳光电源", "三花智控", "麦格米特", "比亚迪"],
    "有色稀土": ["紫金矿业", "洛阳钼业", "中国铝业", "北方稀土", "厦门钨业"],
    "金融": ["工商银行", "中国银行", "建设银行", "招商银行", "东方财富", "中信证券"],
}


@dataclass
class ScoreBreakdown:
    total: float
    rank_score: float
    momentum_score: float
    volume_score: float
    stability_score: float
    notes: list[str]


def classify_sector(name: str) -> str:
    text = str(name)
    for sector, words in SECTORS.items():
        if any(w in text for w in words):
            return sector
    return "其他"


def code_to_ts(code: str) -> str:
    c = str(code).strip().lower().replace(".sz", "").replace(".sh", "").replace("sz", "").replace("sh", "").zfill(6)
    if c.startswith(("6", "9")):
        return f"{c}.SH"
    if c.startswith(("0", "2", "3")):
        return f"{c}.SZ"
    return f"{c}.BJ"


def ts_to_code(ts_code: str) -> str:
    return str(ts_code).split(".")[0].zfill(6)


@st.cache_data(show_spinner=False)
def _get_stock_names() -> dict[str, str]:
    """Return dict mapping 6-digit code -> stock name, cached in Streamlit session."""
    try:
        import akshare as ak
        df = ak.stock_info_a_code_name()
        return {str(r["code"]).zfill(6): r["name"] for _, r in df.iterrows()}
    except Exception:
        return {}


def available_daily_files() -> list[Path]:
    return sorted(DAILY_DIR.glob("all_*.csv"), reverse=True)


def read_daily_file(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    required = {"ts_code", "trade_date", "close", "pct_chg", "vol", "amount"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path.name} missing columns: {sorted(missing)}")
    df["code"] = df["ts_code"].map(ts_to_code)
    return df


@st.cache_data(show_spinner=False)
def load_cache_result() -> dict | None:
    if not SCREEN_CACHE.exists():
        return None
    return json.loads(SCREEN_CACHE.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_local_daily(limit: int = 5) -> dict[str, pd.DataFrame]:
    data = {}
    for path in available_daily_files()[:limit]:
        date = path.stem.replace("all_", "")
        data[date] = read_daily_file(path)
    return data


def build_from_cache(cache: dict) -> pd.DataFrame:
    rows = []
    name_map = _get_stock_names()
    for item in cache.get("stocks", []):
        code = item.get("code", "")
        rows.append({
            "code": code,
            "name": (item.get("name") or "").strip() or name_map.get(code, ""),
            "ranks": item.get("ranks", []),
            "pct_chgs": item.get("pct_chgs", []),
            "avg_rank": float(item.get("avg_rank", 999)),
            "pct_chg": float(item.get("pct_chg", 0)),
            "amount_yi": float(item.get("amount_yi", 0)),
            "vol_ratio": float(item.get("vol_ratio", 1.0) or 1.0),
        })
    return pd.DataFrame(rows)


def screen_from_daily(daily: dict[str, pd.DataFrame], top_n: int, lookback: int, by: str) -> tuple[pd.DataFrame, list[str]]:
    dates = list(daily.keys())[:lookback]
    per_day = {}
    for date in dates:
        df = daily[date].copy()
        sort_col = "amount" if by == "amount" else "vol"
        df = df.sort_values(sort_col, ascending=False).reset_index(drop=True)
        df["rank"] = np.arange(1, len(df) + 1)
        per_day[date] = df.head(top_n)

    if not dates:
        return pd.DataFrame(), []

    common = None
    for df in per_day.values():
        codes = set(df["ts_code"])
        common = codes if common is None else common & codes
    common = common or set()

    name_map = _get_stock_names()
    rows = []
    latest = per_day[dates[0]]
    for ts_code in common:
        ranks = []
        pct_chgs = []
        amount_yis = []
        vols = []
        for date in dates:
            day_df = per_day[date]
            match = day_df[day_df["ts_code"] == ts_code]
            if match.empty:
                break
            row = match.iloc[0]
            ranks.append(int(row["rank"]))
            pct_chgs.append(float(row["pct_chg"]))
            amount_yis.append(round(float(row["amount"]) / 1e5, 1))
            vols.append(float(row["vol"]))
        if len(ranks) != len(dates):
            continue
        row0 = latest[latest["ts_code"] == ts_code].iloc[0]
        avg_vol = float(np.mean(vols)) if vols else 0
        vol_ratio = round(row0["vol"] / avg_vol, 2) if avg_vol > 0 else 1.0
        code_short = ts_to_code(ts_code)
        rows.append({
            "code": code_short,
            "name": name_map.get(code_short, ""),
            "ranks": ranks,
            "pct_chgs": pct_chgs,
            "avg_rank": round(float(np.mean(ranks)), 1),
            "pct_chg": float(row0["pct_chg"]),
            "amount_yi": round(float(row0["amount"]) / 1e5, 1),
            "vol_ratio": vol_ratio,
        })
    return pd.DataFrame(rows).sort_values(["avg_rank", "amount_yi"], ascending=[True, False]), dates


def score_stock(row: pd.Series) -> ScoreBreakdown:
    notes = []
    avg_rank = float(row.get("avg_rank", 999))
    pct = float(row.get("pct_chg", 0))
    vol_ratio = float(row.get("vol_ratio", 1.0) or 1.0)
    amount = float(row.get("amount_yi", 0))
    pcts = row.get("pct_chgs", []) or []

    rank_score = max(0, min(40, 42 - avg_rank * 0.45))
    if avg_rank <= 15:
        notes.append("成交排名极靠前")
    elif avg_rank <= 40:
        notes.append("成交排名持续靠前")

    momentum_score = 15 + max(-12, min(18, pct * 2.2))
    if pcts:
        positive_days = sum(1 for x in pcts if x > 0)
        momentum_score += positive_days * 2
        if positive_days >= max(2, len(pcts) - 1):
            notes.append("多日涨跌表现偏强")
    if pct < -5:
        notes.append("最新日跌幅较大，需防回撤")

    volume_score = 10 + max(-6, min(12, (vol_ratio - 1) * 8))
    if vol_ratio >= 1.6:
        notes.append("近期明显放量")
    elif vol_ratio < 0.75:
        notes.append("量能收缩")

    stability_score = 15
    if pcts and len(pcts) >= 2:
        volatility = float(np.std(pcts))
        stability_score -= min(10, volatility * 0.8)
        if volatility > 5:
            notes.append("波动偏高")
    stability_score += min(8, amount / 120)

    total = round(max(0, min(100, rank_score + momentum_score + volume_score + stability_score)), 1)
    return ScoreBreakdown(total, round(rank_score, 1), round(momentum_score, 1), round(volume_score, 1), round(stability_score, 1), notes)


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    out["sector"] = out["name"].apply(classify_sector)
    out["rank_path"] = out["ranks"].apply(lambda x: " → ".join(map(str, x)))
    out["pct_path"] = out["pct_chgs"].apply(lambda xs: " / ".join(f"{x:+.1f}%" for x in xs))
    out["trend"] = out["ranks"].apply(lambda r: "提升" if len(r) >= 2 and r[0] < r[-1] else "下降" if len(r) >= 2 and r[0] > r[-1] else "稳定")
    scores = out.apply(score_stock, axis=1)
    out["score"] = [s.total for s in scores]
    out["score_notes"] = ["；".join(s.notes) for s in scores]
    out["rank_score"] = [s.rank_score for s in scores]
    out["momentum_score"] = [s.momentum_score for s in scores]
    out["volume_score"] = [s.volume_score for s in scores]
    out["stability_score"] = [s.stability_score for s in scores]
    return out.sort_values("score", ascending=False)


def load_journal() -> list[dict]:
    if JOURNAL_PATH.exists():
        return json.loads(JOURNAL_PATH.read_text(encoding="utf-8"))
    return []


def save_journal(date: str, content: str):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    items = load_journal()
    for item in items:
        if item.get("date") == date:
            item["content"] = content
            item["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            break
    else:
        items.append({"date": date, "content": content, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    items.sort(key=lambda x: x.get("date", ""), reverse=True)
    JOURNAL_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


st.set_page_config(page_title="股票分析选择工具", page_icon="📈", layout="wide")
st.title("📈 股票分析选择工具")
st.caption("从成交活跃度、涨跌动量、量能变化和波动风险四个维度筛选股票。仅用于研究记录，不构成投资建议。")

with st.sidebar:
    st.header("筛选参数")
    source = st.radio("数据来源", ["已有筛选缓存", "本地日线CSV"], index=0)
    top_n = st.slider("每日成交排名 Top N", 30, 300, 100, 10)
    lookback = st.slider("连续入选天数", 2, 5, 3)
    by = st.radio("排序指标", ["amount", "vol"], format_func=lambda x: "成交额" if x == "amount" else "成交量")
    min_score = st.slider("最低综合分", 0, 100, 55, 5)
    only_up = st.checkbox("只看最新上涨", value=False)
    st.divider()
    st.caption(f"数据目录: {DATA_DIR}")

if source == "已有筛选缓存":
    cache = load_cache_result()
    if not cache:
        st.error("没有找到 data/screen_result.json。")
        st.stop()
    base_df = build_from_cache(cache)
    dates = cache.get("dates", [])
    data_time = cache.get("time", "")
else:
    daily = load_local_daily(limit=max(lookback, 5))
    if len(daily) < lookback:
        st.error("本地日线 CSV 不足。请放入 data/daily/all_YYYYMMDD.csv。")
        st.stop()
    base_df, dates = screen_from_daily(daily, top_n=top_n, lookback=lookback, by=by)
    data_time = f"本地CSV: {', '.join(dates)}"

if base_df.empty:
    st.warning("没有筛选结果。")
    st.stop()

df = enrich(base_df)
if only_up:
    df = df[df["pct_chg"] > 0]
df = df[df["score"] >= min_score]

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("候选数量", len(df))
m2.metric("平均分", f"{df['score'].mean():.1f}" if len(df) else "-")
m3.metric("平均涨跌", f"{df['pct_chg'].mean():+.2f}%" if len(df) else "-")
m4.metric("总成交额", f"{df['amount_yi'].sum():.0f} 亿" if len(df) else "-")
m5.metric("数据时间", data_time or "-")

tab_pick, tab_sector, tab_detail, tab_notes = st.tabs(["候选股票", "板块观察", "个股诊断", "复盘笔记"])

with tab_pick:
    st.subheader("候选股票池")
    search = st.text_input("搜索代码或名称")
    show = df.copy()
    if search:
        show = show[show["code"].astype(str).str.contains(search) | show["name"].astype(str).str.contains(search)]
    cols = ["code", "name", "score", "avg_rank", "rank_path", "pct_chg", "pct_path", "amount_yi", "vol_ratio", "trend", "sector", "score_notes"]
    st.dataframe(
        show[cols].rename(columns={
            "code": "代码", "name": "名称", "score": "综合分", "avg_rank": "均排名", "rank_path": "排名路径",
            "pct_chg": "最新涨跌%", "pct_path": "涨跌路径", "amount_yi": "成交额(亿)", "vol_ratio": "量比",
            "trend": "排名趋势", "sector": "板块", "score_notes": "提示",
        }),
        use_container_width=True,
        height=620,
    )

with tab_sector:
    st.subheader("板块观察")
    sector = df.groupby("sector", as_index=False).agg(
        数量=("code", "count"),
        平均分=("score", "mean"),
        平均涨跌=("pct_chg", "mean"),
        成交额=("amount_yi", "sum"),
    ).sort_values("成交额", ascending=False)
    c1, c2 = st.columns([2, 1])
    with c1:
        st.plotly_chart(px.bar(sector, x="sector", y="成交额", color="平均涨跌", text="数量", height=430), use_container_width=True)
    with c2:
        st.dataframe(sector, use_container_width=True, height=430)

with tab_detail:
    st.subheader("个股诊断")
    if df.empty:
        st.info("当前过滤条件下没有股票。")
    else:
        option = st.selectbox("选择股票", [f"{r.code} {r.name}" for r in df.itertuples()])
        code = option.split()[0]
        row = df[df["code"] == code].iloc[0]
        s = score_stock(row)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("综合分", s.total)
        c2.metric("成交排名", s.rank_score)
        c3.metric("动量", s.momentum_score)
        c4.metric("量能", s.volume_score)
        st.markdown("#### 诊断摘要")
        summary = [
            f"{row['code']} {row['name']} 当前综合分 {s.total}/100。",
            f"连续排名路径为 {row['rank_path']}，平均排名 {row['avg_rank']}。",
            f"最新涨跌 {row['pct_chg']:+.2f}%，近几日涨跌路径为 {row['pct_path']}。",
            f"成交额约 {row['amount_yi']:.1f} 亿，量比 {row['vol_ratio']:.2f}。",
        ]
        if s.notes:
            summary.append("主要提示：" + "；".join(s.notes) + "。")
        st.write("\n\n".join(summary))
        score_df = pd.DataFrame({
            "维度": ["成交排名", "涨跌动量", "量能变化", "稳定性"],
            "分数": [s.rank_score, s.momentum_score, s.volume_score, s.stability_score],
        })
        st.plotly_chart(px.bar(score_df, x="维度", y="分数", range_y=[0, 45], height=320), use_container_width=True)

with tab_notes:
    st.subheader("复盘笔记")
    today = datetime.now().strftime("%Y-%m-%d")
    entries = load_journal()
    current = next((x.get("content", "") for x in entries if x.get("date") == today), "")
    text = st.text_area("今日观察", value=current, height=220)
    if st.button("保存复盘", type="primary"):
        if text.strip():
            save_journal(today, text.strip())
            st.success("已保存")
        else:
            st.warning("内容不能为空")
    st.divider()
    for item in entries:
        with st.expander(item.get("date", "")):
            st.markdown(item.get("content", ""))
            st.caption(item.get("updated_at") or item.get("created_at", ""))
