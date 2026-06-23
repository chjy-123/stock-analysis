"""Core A-share screening, diagnosis, sentiment, and AI analysis engine."""
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import akshare as ak
import numpy as np
import pandas as pd
import requests
import tushare as ts

from config import DATA_DIR, DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, TOKEN

pd.set_option("display.max_columns", 25)
pd.set_option("display.width", 200)
pd.set_option("display.max_rows", 100)


def _code_to_ts(code):
    c = str(code).strip().lower()
    for prefix in ["sz", "sh", "bj"]:
        if c.startswith(prefix):
            c = c[len(prefix):]
            break
    c = c.zfill(6)
    if c.startswith(("6", "9")):
        return c + ".SH"
    if c.startswith(("0", "2", "3")):
        return c + ".SZ"
    return c + ".BJ"


def _ts_to_code(ts_code):
    return str(ts_code).replace(".SH", "").replace(".SZ", "").replace(".BJ", "")


def _known_trading_days(n=5):
    known = [
        "20260605", "20260604", "20260603", "20260602", "20260601",
        "20260529", "20260528", "20260527", "20260526", "20260525",
    ]
    return known[:n]


class AkShareSource:
    @staticmethod
    def get_spot_all():
        df = ak.stock_zh_a_spot()
        df = df.rename(columns={
            "代码": "code",
            "名称": "name",
            "最新价": "price",
            "涨跌幅": "pct_chg",
            "涨跌额": "change",
            "成交量": "volume",
            "成交额": "amount",
            "今开": "open",
            "最高": "high",
            "最低": "low",
            "昨收": "pre_close",
            "换手率": "turnover",
        })
        if "code" not in df.columns:
            raise RuntimeError(f"Unexpected AkShare columns: {list(df.columns)}")
        df["code"] = df["code"].astype(str).str.zfill(6)
        df["ts_code"] = df["code"].apply(_code_to_ts)
        return df[~df["ts_code"].str.endswith(".BJ")].copy()

    @staticmethod
    def get_stock_names():
        df = ak.stock_info_a_code_name()
        return {str(r["code"]).zfill(6): r["name"] for _, r in df.iterrows()}


class TushareSource:
    def __init__(self):
        self.pro = ts.pro_api(TOKEN) if TOKEN else None
        self._last_call = 0.0
        self._min_interval = 63

    def _wait(self):
        elapsed = time.time() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.time()

    def _cache(self, name):
        return str(Path(DATA_DIR) / name)

    def get_all_daily(self, trade_date):
        cache = self._cache(f"daily/all_{trade_date}.csv")
        if os.path.exists(cache):
            return pd.read_csv(cache, encoding="utf-8")
        if self.pro is None:
            print("  [Tushare] TUSHARE_TOKEN is not set; using local cache only")
            return None
        self._wait()
        try:
            df = self.pro.daily(trade_date=trade_date)
            if df is not None and not df.empty:
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                df.to_csv(cache, index=False, encoding="utf-8")
            return df
        except Exception as exc:
            print(f"  [Tushare] {trade_date}: {exc}")
            return None

    def get_trade_cal(self, start="20260601", end=None):
        end = end or datetime.now().strftime("%Y%m%d")
        cache = self._cache(f"trade_cal_{start}_{end}.csv")
        if os.path.exists(cache):
            return pd.read_csv(cache, encoding="utf-8")
        if self.pro is None:
            print("  [Tushare cal] TUSHARE_TOKEN is not set; using fallback trading days")
            return None
        self._wait()
        try:
            df = self.pro.trade_cal(exchange="SSE", start_date=start, end_date=end)
            if df is not None:
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                df.to_csv(cache, index=False, encoding="utf-8")
            return df
        except Exception as exc:
            print(f"  [Tushare cal] {exc}")
            return None


class AStockAnalyst:
    def __init__(self):
        self.ak = AkShareSource()
        self.ts = TushareSource()
        self._spot_cache = (None, 0.0)
        self._names = None

    def _get_names(self):
        if self._names is None:
            for attempt in range(2):
                try:
                    self._names = self.ak.get_stock_names()
                    if self._names:
                        break
                except Exception:
                    if attempt == 1:
                        self._names = {}
                        print("  [warning] AkShare name lookup failed; stock names will be empty")
                    else:
                        time.sleep(1)
        return self._names

    def get_name(self, code):
        return self._get_names().get(str(code).zfill(6), "")

    def get_spot(self, force=False):
        if not force and self._spot_cache[0] is not None and self._spot_cache[1] > time.time() - 120:
            return self._spot_cache[0]
        df = self.ak.get_spot_all()
        self._spot_cache = (df, time.time())
        return df

    def get_top(self, by="volume", n=100):
        return self.get_spot().sort_values(by, ascending=False).head(n).reset_index(drop=True)

    def get_trading_days(self, n=5):
        try:
            cal = self.ts.get_trade_cal()
            if cal is not None:
                days = sorted(cal[cal["is_open"] == 1]["cal_date"].astype(str).tolist(), reverse=True)
                today = datetime.now().strftime("%Y%m%d")
                days = [d for d in days if d <= today]
                if len(days) >= n:
                    return days[:n]
        except Exception:
            pass
        return _known_trading_days(n)

    def screen_volume(self, top_n=100, lookback=3, by="amount", save=True):
        names = self._get_names()
        ts_sort = "amount" if by == "amount" else "vol"
        trading_days = self.get_trading_days(lookback)
        if len(trading_days) < lookback:
            trading_days = _known_trading_days(lookback)

        hist = {}
        for date in trading_days:
            df = self.ts.get_all_daily(date)
            if df is not None and not df.empty:
                df = df.sort_values(ts_sort, ascending=False).reset_index(drop=True)
                df["rank"] = range(1, len(df) + 1)
                hist[date] = df

        if trading_days and trading_days[0] not in hist:
            try:
                spot = self.get_spot(force=True)
                ak_col = "amount" if by == "amount" else "volume"
                spot_top = spot.sort_values(ak_col, ascending=False).head(top_n * 3).copy()
                spot_top["rank"] = range(1, len(spot_top) + 1)
                hist[trading_days[0]] = spot_top
            except Exception as exc:
                print(f"  [AkShare fallback] {exc}")

        if len(hist) < lookback:
            print(f"  [warning] only got {len(hist)} days of data; need {lookback}")
            return None

        daily = {}
        daily_pct = {}
        daily_amount = {}
        for date, df in hist.items():
            top_df = df[df["rank"] <= top_n].copy()
            daily[date] = {str(r["ts_code"]): int(r["rank"]) for _, r in top_df.iterrows()}
            daily_pct[date] = {str(r["ts_code"]): float(r.get("pct_chg", 0) or 0) for _, r in top_df.iterrows()}
            is_ts = "ts_code" in df.columns and "close" in df.columns
            divisor = 1e5 if is_ts else 1e8
            daily_amount[date] = {
                str(r["ts_code"]): float(r.get("amount", 0) or 0) / divisor
                for _, r in top_df.iterrows()
            }

        all_codes = set()
        for code_ranks in daily.values():
            all_codes.update(code_ranks.keys())

        def _get_row(df, code):
            m = df[df["ts_code"] == code]
            return m.iloc[0] if not m.empty else None

        results = []
        for code in all_codes:
            ranks = []
            for d in trading_days:
                if d not in daily or code not in daily[d]:
                    break
                ranks.append(daily[d][code])
            if len(ranks) != len(trading_days):
                continue

            latest_df = hist.get(trading_days[0])
            row = _get_row(latest_df, code) if latest_df is not None else None
            code_short = _ts_to_code(code)
            price = pct = vol = amt_raw = 0.0
            if row is not None:
                price = float(row.get("close", row.get("price", 0)) or 0)
                pct = float(row.get("pct_chg", 0) or 0)
                vol = float(row.get("vol", row.get("volume", 0)) or 0)
                amt_raw = float(row.get("amount", 0) or 0)

            is_tushare = latest_df is not None and "close" in latest_df.columns
            amount_yi = round(amt_raw / (1e5 if is_tushare else 1e8), 1)

            vols = []
            for d in trading_days:
                row_d = _get_row(hist.get(d), code) if d in hist else None
                if row_d is not None:
                    v = float(row_d.get("vol", row_d.get("volume", 0)) or 0)
                    if v > 0:
                        vols.append(v)
            vol_ratio = round(vols[0] / (sum(vols) / len(vols)), 2) if len(vols) >= 2 else 1.0

            results.append({
                "ts_code": code,
                "code": code_short,
                "name": names.get(code_short, ""),
                "ranks": ranks,
                "pct_chgs": [daily_pct[d].get(code, 0) for d in trading_days],
                "amount_yis": [round(daily_amount[d].get(code, 0), 1) for d in trading_days],
                "avg_rank": round(sum(ranks) / len(ranks), 1),
                "price": price,
                "pct_chg": pct,
                "volume_wan": round(vol / 10000, 0),
                "amount_yi": amount_yi,
                "vol_ratio": vol_ratio,
            })

        results.sort(key=lambda x: (x["ranks"][0], x["avg_rank"]))
        output = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "dates": trading_days,
            "top_n": top_n,
            "lookback": lookback,
            "by": by,
            "total": len(results),
            "stocks": results,
        }

        if save:
            os.makedirs(DATA_DIR, exist_ok=True)
            save_data = {k: output[k] for k in ["time", "dates", "top_n", "total", "lookback", "by"]}
            keep = ["code", "name", "ranks", "pct_chgs", "avg_rank", "pct_chg", "amount_yi", "vol_ratio"]
            save_data["stocks"] = [{k: s.get(k) for k in keep} for s in results]
            with open(Path(DATA_DIR) / "screen_result.json", "w", encoding="utf-8") as f:
                json.dump(save_data, f, ensure_ascii=False, indent=2)
        return output

    def print_screen(self, result, max_show=70, show_pct=True):
        if not result:
            print("No screening result")
            return
        print(f"Screen result: {result['total']} stocks at {result['time']}")
        for i, s in enumerate(result["stocks"][:max_show], 1):
            print(f"{i:>3} {s['code']} {s.get('name',''):<8} rank={s['ranks']} pct={s['pct_chg']:+.2f}% amount={s['amount_yi']:.1f}y")

    def diagnose(self, code, days=60):
        code_short = str(code).zfill(6)
        ts_code = _code_to_ts(code_short)
        name = self.get_name(code_short)
        if self.ts.pro is None:
            print("  [Tushare] TUSHARE_TOKEN is not set; diagnosis requires live Tushare data")
            return None

        end = datetime.now().strftime("%Y%m%d")
        start = (datetime.now() - timedelta(days=days + 10)).strftime("%Y%m%d")
        self.ts._wait()
        try:
            hist = self.ts.pro.daily(ts_code=ts_code, start_date=start, end_date=end)
        except Exception as exc:
            print(f"  [Tushare diagnosis] retry after error: {exc}")
            time.sleep(65)
            hist = self.ts.pro.daily(ts_code=ts_code, start_date=start, end_date=end)

        if hist is None or hist.empty:
            return None
        hist = hist.sort_values("trade_date", ascending=False)
        c = hist["close"].astype(float).values
        v = hist["vol"].astype(float).values
        p = hist["pct_chg"].astype(float).values
        latest = hist.iloc[0]
        price = float(latest["close"])

        mas = {f"MA{n}": round(float(np.mean(c[:n])), 2) for n in [5, 10, 20, 30, 60] if len(c) >= n}
        av5 = np.mean(v[:5]) if len(v) >= 5 else None
        av20 = np.mean(v[:20]) if len(v) >= 20 else None
        vr = (av5 / av20) if av5 and av20 and av20 > 0 else None
        vola = round(float(np.std(p[:20] if len(p) >= 20 else p)), 2)

        sigs = []
        if all(k in mas for k in ["MA5", "MA20", "MA60"]):
            m5, m20, m60 = mas["MA5"], mas["MA20"], mas["MA60"]
            if price > m5 > m20 > m60:
                sigs.append(("Bullish MA alignment", "price above short/mid/long moving averages"))
            elif price < m5 < m20 < m60:
                sigs.append(("Bearish MA alignment", "price below short/mid/long moving averages"))
            elif price > m20 and price < m5:
                sigs.append(("Short-term pullback", "medium-term trend is still constructive"))
            elif price < m20 and price > m5:
                sigs.append(("Rebound resistance", "medium-term trend is weak"))
            else:
                sigs.append(("Mixed trend", "direction is not clear"))
        if vr and vr > 1.5:
            sigs.append(("Volume expansion", "watch breakout direction"))
        if vola > 4:
            sigs.append(("High volatility", "risk is elevated"))

        return {"ts_code": ts_code, "name": name, "price": price, "mas": mas, "signals": sigs}

    def market_sentiment(self):
        result = {}
        try:
            spot = self.get_spot(force=True)
            pct = spot["pct_chg"].astype(float).values
            total = len(pct)
            up = int((pct > 0).sum())
            down = int((pct < 0).sum())
            flat = total - up - down
            result["advance_decline"] = {
                "total": total,
                "up": up,
                "down": down,
                "flat": flat,
                "up_ratio": round(up / total * 100, 1) if total else 0,
            }
            bins = [-100, -7, -5, -3, -1, 0, 1, 3, 5, 7, 100]
            labels = ["跌超7%", "跌5~7%", "跌3~5%", "跌1~3%", "跌0~1%", "涨0~1%", "涨1~3%", "涨3~5%", "涨5~7%", "涨超7%"]
            cat = pd.cut(pct, bins=bins, labels=labels)
            dist = cat.value_counts()
            result["distribution"] = {lb: int(dist.get(lb, 0)) for lb in labels}
        except Exception:
            result["advance_decline"] = None
            result["distribution"] = None

        try:
            zt_df = ak.stock_zt_pool_em()
            dt_df = ak.stock_dt_pool_em()
            result["limit_up"] = len(zt_df) if zt_df is not None and not zt_df.empty else 0
            result["limit_down"] = len(dt_df) if dt_df is not None and not dt_df.empty else 0
        except Exception:
            result["limit_up"] = None
            result["limit_down"] = None

        score = 50
        ad = result.get("advance_decline")
        if ad:
            r = ad["up_ratio"]
            score += 20 if r > 65 else 10 if r > 55 else -20 if r < 35 else -10 if r < 45 else 0
        lu, ld = result.get("limit_up"), result.get("limit_down")
        if lu is not None:
            score += 15 if lu > 80 else 8 if lu > 40 else 3 if lu > 15 else 0
        if ld is not None:
            score -= 15 if ld > 50 else 8 if ld > 20 else 3 if ld > 5 else 0
        score = max(0, min(100, score))
        result["composite_score"] = score
        if score >= 70:
            label, emoji = "偏多", "🟢"
        elif score >= 55:
            label, emoji = "偏多震荡", "🟡"
        elif score >= 45:
            label, emoji = "中性", "⚪"
        elif score >= 30:
            label, emoji = "偏空震荡", "🔵"
        else:
            label, emoji = "偏空", "🔴"
        result["sentiment_label"] = label
        result["sentiment_emoji"] = emoji
        return result

    def _build_stock_prompt(self, code, stock_row=None, diag=None, sentiment=None):
        name = self.get_name(code)
        parts = [f"## Stock\n- Code: {code}\n- Name: {name}"]
        if stock_row:
            parts.append(json.dumps(stock_row, ensure_ascii=False, default=str))
        if diag:
            parts.append("## Technical\n" + json.dumps(diag, ensure_ascii=False, default=str))
        if sentiment:
            parts.append("## Market Sentiment\n" + json.dumps(sentiment, ensure_ascii=False, default=str))
        return "\n\n".join(parts)

    def ai_analyze(self, code, stock_row=None, diag=None, sentiment=None, question="Please analyze this stock.", history=None, system_role=None):
        if not DEEPSEEK_API_KEY:
            return {"content": "DEEPSEEK_API_KEY is not set.", "history": history or []}
        history = history or []
        sys_prompt = system_role or (
            "You are a cautious A-share quantitative analyst. Use data-driven reasoning, "
            "state risks clearly, and include that the analysis is not investment advice."
        )
        messages = [{"role": "system", "content": sys_prompt}]
        messages.extend(history)
        if history:
            messages.append({"role": "user", "content": question})
        else:
            stock_info = self._build_stock_prompt(code, stock_row, diag, sentiment)
            messages.append({"role": "user", "content": f"{stock_info}\n\n{question}"})
        try:
            resp = requests.post(
                f"{DEEPSEEK_BASE_URL}/v1/chat/completions",
                headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"},
                json={"model": DEEPSEEK_MODEL, "messages": messages, "temperature": 0.7, "max_tokens": 4096, "stream": False},
                timeout=120,
            )
            resp.raise_for_status()
            reply = resp.json()["choices"][0]["message"]["content"]
            new_history = list(history) + [{"role": "user", "content": question}, {"role": "assistant", "content": reply}]
            return {"content": reply, "history": new_history}
        except Exception as exc:
            return {"content": f"AI analysis failed: {exc}", "history": history}

    def _collect_fund_flow(self, code):
        try:
            code_short = str(code).zfill(6)
            market = "sz" if code_short.startswith(("0", "2", "3")) else "sh"
            df = ak.stock_individual_fund_flow(stock=code_short, market=market)
            if df is not None and not df.empty:
                latest = df.iloc[0]
                return {
                    "net_main_inflow": float(latest.get("主力净流入", 0) or 0),
                    "small_order_inflow": float(latest.get("小单净流入", 0) or 0),
                    "mid_order_inflow": float(latest.get("中单净流入", 0) or 0),
                    "large_order_inflow": float(latest.get("大单净流入", 0) or 0),
                    "super_large_inflow": float(latest.get("超大单净流入", 0) or 0),
                }
        except Exception as exc:
            print(f"  [fund_flow] {exc}")
        return None

    def _collect_lhb(self, code):
        try:
            code_short = str(code).zfill(6)
            df = ak.stock_lhb_ggtj_em(symbol="近5日")
            if df is not None and not df.empty and "股票代码" in df.columns:
                m = df[df["股票代码"].astype(str).str.zfill(6) == code_short]
                if not m.empty:
                    r = m.iloc[0]
                    return {
                        "lhb_return_5d": float(r.get("近5日涨幅", 0) or 0),
                        "lhb_turnover_5d": float(r.get("近5日换手率", 0) or 0),
                        "lhb_count_5d": int(r.get("上榜次数", 0) or 0),
                    }
        except Exception:
            pass
        return None

    def deep_collect(self, code, stock_row=None):
        code_short = str(code).zfill(6)
        data = {"code": code_short, "name": self.get_name(code_short), "time": datetime.now().strftime("%Y-%m-%d %H:%M")}
        diag = self.diagnose(code)
        if diag:
            mas = diag.get("mas", {})
            data["kline"] = {
                "price": diag.get("price", 0),
                "mas": mas,
                "signals_raw": [{"name": s[0], "desc": s[1]} for s in diag.get("signals", [])],
                "signal_count": len(diag.get("signals", [])),
                "ma_above_count": sum(1 for v in mas.values() if diag.get("price", 0) > v),
            }
        if stock_row:
            data["capital"] = {
                "amount_yi": stock_row.get("amount_yi", 0),
                "price": stock_row.get("price", 0),
                "pct_chg": stock_row.get("pct_chg", 0),
                "avg_rank": stock_row.get("avg_rank", 999),
                "rank_str": stock_row.get("rank_str", ""),
                "pct_str": stock_row.get("pct_str", ""),
                "trend": stock_row.get("trend", ""),
                "sector": stock_row.get("sector", ""),
                "vol_ratio": stock_row.get("vol_ratio", 1.0),
            }
        try:
            data["sentiment"] = self.market_sentiment()
        except Exception:
            pass
        data["fund_flow"] = self._collect_fund_flow(code)
        data["lhb"] = self._collect_lhb(code)
        return data

    def score_dimensions(self, data):
        from tools.analysis.scoring_config import compute_scores
        result = compute_scores(data)
        return {
            "scores": result["scores"],
            "reasons_pass": {g["dim"]: g["pass"] for g in result["grades"]},
            "reasons_fail": {g["dim"]: g["fail"] for g in result["grades"]},
        }

    def deep_analyze(self, code, stock_row=None, run_ai=True):
        data = self.deep_collect(code, stock_row)
        scored = self.score_dimensions(data)
        scores = scored["scores"]
        overall = round(sum(scores.values()) / len(scores), 1) if scores else 0
        labels = {"capital": "Capital", "technical": "Technical", "sentiment": "Sentiment", "fund_flow": "Fund Flow", "lhb": "LHB"}
        grades = [{"dim": dim, "label": labels.get(dim, dim), "score": score, "pass": scored["reasons_pass"].get(dim, []), "fail": scored["reasons_fail"].get(dim, [])} for dim, score in sorted(scores.items())]
        result = {"data": data, "scores": scores, "overall": overall, "grades": grades}
        if run_ai:
            question = "Please provide a concise multi-factor stock analysis based on this JSON data:\n" + json.dumps(result, ensure_ascii=False, default=str)
            result["ai_report"] = self.ai_analyze(code, question=question)["content"]
        return result

    def list_available_tools(self):
        from tools.registry import ToolRegistry
        _ensure_tools_loaded()
        return ToolRegistry.get_tool_summaries()

    async def call_tool(self, name: str, **kwargs):
        from tools.registry import ToolRegistry
        _ensure_tools_loaded()
        return await ToolRegistry.call(name, **kwargs)

    def get_skill_doc(self) -> str:
        md_path = Path(__file__).resolve().parent / "SKILL.md"
        return md_path.read_text(encoding="utf-8") if md_path.exists() else ""


def _ensure_tools_loaded():
    import tools.sources.akshare_tools  # noqa: F401
    import tools.sources.ifind_tool  # noqa: F401
    import tools.analysis.screening_tool  # noqa: F401
    import tools.analysis.diagnosis_tool  # noqa: F401
    import tools.analysis.scoring_tool  # noqa: F401
    import tools.ai.deepseek_tool  # noqa: F401


def quick_screen(top_n=100, lookback=3):
    ana = AStockAnalyst()
    result = ana.screen_volume(top_n=top_n, lookback=lookback)
    ana.print_screen(result)
    return result


def quick_diag(code):
    return AStockAnalyst().diagnose(code)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "diag":
        quick_diag(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "tools":
        _ensure_tools_loaded()
        from tools.registry import ToolRegistry
        for t in ToolRegistry.get_tool_summaries():
            print(f"{t['name']:30s} {t['description'][:50]}")
    else:
        quick_screen()
