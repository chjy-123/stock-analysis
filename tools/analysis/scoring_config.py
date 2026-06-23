"""Rule-based multi-factor scoring for deep analysis."""


def _clip(score, lo=1, hi=10):
    return max(lo, min(hi, round(score)))


def _grade(dim, label, score, strengths=None, weaknesses=None):
    return {
        "dim": dim,
        "label": label,
        "score": _clip(score),
        "pass": strengths or [],
        "fail": weaknesses or [],
    }


def _score_capital(cap):
    score = 5
    strengths = []
    weaknesses = []
    avg_rank = cap.get("avg_rank", 999)
    if avg_rank <= 15:
        score += 3
        strengths.append(f"Average rank is very strong: {avg_rank}")
    elif avg_rank <= 40:
        score += 2
        strengths.append(f"Average rank is strong: {avg_rank}")
    elif avg_rank <= 80:
        score += 1
        strengths.append(f"Average rank is acceptable: {avg_rank}")
    elif avg_rank > 150:
        score -= 2
        weaknesses.append(f"Average rank is weak: {avg_rank}")

    trend = cap.get("trend", "")
    if trend in ["提升", "up"]:
        score += 1
        strengths.append("Ranking trend is improving")
    elif trend in ["下降", "down"]:
        score -= 1
        weaknesses.append("Ranking trend is weakening")

    vol_ratio = float(cap.get("vol_ratio", 1.0) or 1.0)
    if vol_ratio >= 2:
        score += 1
        strengths.append(f"Volume ratio is high: {vol_ratio}")
    elif vol_ratio < 0.7:
        score -= 1
        weaknesses.append(f"Volume ratio is low: {vol_ratio}")
    return _grade("capital", "Capital", score, strengths, weaknesses)


def _score_technical(kline):
    score = 5
    strengths = []
    weaknesses = []
    ma_above = int(kline.get("ma_above_count", 0) or 0)
    if ma_above >= 5:
        score += 3
        strengths.append("Price is above all tracked moving averages")
    elif ma_above >= 4:
        score += 2
        strengths.append(f"Price is above {ma_above} moving averages")
    elif ma_above >= 3:
        score += 1
        strengths.append(f"Price is above {ma_above} moving averages")
    elif ma_above <= 1:
        score -= 2
        weaknesses.append(f"Price is above only {ma_above} moving averages")

    signal_text = " ".join((s.get("name", "") + " " + s.get("desc", "")) for s in kline.get("signals_raw", []))
    low = signal_text.lower()
    if "bullish" in low or "volume expansion" in low:
        score += 1
        strengths.append("Technical signals are constructive")
    if "bearish" in low or "high volatility" in low:
        score -= 1
        weaknesses.append("Technical signals show risk")
    return _grade("technical", "Technical", score, strengths, weaknesses)


def _score_sentiment(sent):
    score = float(sent.get("composite_score", 50) or 50) / 10
    strengths = []
    weaknesses = []
    if score >= 7:
        strengths.append("Market sentiment is supportive")
    elif score <= 3:
        weaknesses.append("Market sentiment is weak")
    return _grade("sentiment", "Sentiment", score, strengths, weaknesses)


def _score_fund_flow(ff):
    score = 5
    strengths = []
    weaknesses = []
    main = float(ff.get("net_main_inflow", 0) or 0)
    super_large = float(ff.get("super_large_inflow", 0) or 0)
    if main > 50_000_000:
        score += 3
        strengths.append(f"Large main-fund inflow: {main / 1e4:.0f} wan")
    elif main > 0:
        score += 1
        strengths.append(f"Main-fund inflow: {main / 1e4:.0f} wan")
    elif main < -30_000_000:
        score -= 2
        weaknesses.append(f"Large main-fund outflow: {main / 1e4:.0f} wan")
    elif main < 0:
        score -= 1
        weaknesses.append(f"Main-fund outflow: {main / 1e4:.0f} wan")
    if super_large > 0:
        score += 1
        strengths.append("Super-large orders are net buying")
    return _grade("fund_flow", "Fund Flow", score, strengths, weaknesses)


def _score_lhb(lhb):
    score = 5
    strengths = []
    weaknesses = []
    ret = float(lhb.get("lhb_return_5d", 0) or 0)
    count = int(lhb.get("lhb_count_5d", 0) or 0)
    net_buy = float(lhb.get("lhb_net_buy", 0) or 0)
    if ret > 20:
        score += 2
        strengths.append(f"LHB 5-day return is strong: {ret:.1f}%")
    elif ret < -10:
        score -= 1
        weaknesses.append(f"LHB 5-day return is weak: {ret:.1f}%")
    if count >= 3:
        score += 1
        strengths.append(f"LHB appearances in 5 days: {count}")
    if net_buy > 0:
        score += 1
        strengths.append("LHB net buy is positive")
    elif net_buy < 0:
        score -= 1
        weaknesses.append("LHB net buy is negative")
    return _grade("lhb", "LHB", score, strengths, weaknesses)


def compute_scores(data):
    grades = []
    if data.get("capital"):
        grades.append(_score_capital(data["capital"]))
    if data.get("kline"):
        grades.append(_score_technical(data["kline"]))
    if data.get("sentiment"):
        grades.append(_score_sentiment(data["sentiment"]))
    if data.get("fund_flow"):
        grades.append(_score_fund_flow(data["fund_flow"]))
    if data.get("lhb"):
        grades.append(_score_lhb(data["lhb"]))

    scores = {g["dim"]: g["score"] for g in grades}
    weights = {"capital": 1.0, "technical": 1.0, "sentiment": 0.8, "fund_flow": 0.9, "lhb": 0.5}
    total_weight = sum(weights.get(dim, 1.0) for dim in scores)
    overall = round(sum(score * weights.get(dim, 1.0) for dim, score in scores.items()) / total_weight, 1) if total_weight else 0
    return {"scores": scores, "overall": overall, "grades": grades}
