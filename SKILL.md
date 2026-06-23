---
name: a-stock-analyst
description: A股量化选股诊断工具 — 多源数据筛选 + 技术面诊断 + 市场情绪 + AI智能分析 + iFinD专业数据
model: DeepSeek-V4-Flash
data_sources:
  - Tushare (历史日线，限速1次/分)
  - AkShare (实时行情、涨跌停池、资金流向)
  - iFinD MCP (专业金融数据，需桌面端证书)
  - 腾讯行情 (批量实时行情)
---

# A股量化选股诊断工具

## 工具概述

提供 10 个分析工具，覆盖数据获取、筛选、诊断、评分、AI 分析全流程：

| 工具名称 | 说明 | 数据源 |
|---------|------|--------|
| `volume_screener` | 成交额/成交量排名筛选 | Tushare + AkShare |
| `market_sentiment` | 全市场情绪指标 | AkShare |
| `stock_diagnosis` | 个股技术面诊断 | Tushare |
| `deep_score` | 多维度深度评分(UZI风格) | 综合 |
| `ai_analyze` | AI 智能分析 | DeepSeek |
| `akshare_spot` | 全市场实时行情 | AkShare |
| `akshare_limit_pool` | 涨跌停股票池 | AkShare |
| `akshare_fund_flow` | 个股资金流向 | AkShare |
| `ifind_stock_info` | 股票详细信息 | iFinD MCP |
| `ifind_screener` | 智能选股 | iFinD MCP |

---

### volume_screener
筛选连续 N 天成交额/成交量排名前 M 的股票，识别资金持续关注的个股。

**参数：**
- `top_n` (integer, 默认 100): 取排名前 N 只
- `lookback` (integer, 默认 3): 连续达标天数
- `by` (string, "amount"|"vol"): 排序依据（成交额/成交量）

**返回：**
- `stocks[]`: 每只股票含 code, name, price, pct_chg, amount_yi, avg_rank, ranks[], trend
- `total`: 结果总数

**使用场景：**
- 识别连续放量的资金关注个股
- 发现板块资金聚焦方向

---

### market_sentiment
获取全市场实时情绪量化指标

**参数：** 无

**返回：**
- `composite_score` (0-100): 综合情绪评分
- `sentiment_label`: 偏多/偏空/中性
- `advance_decline`: 上涨/下跌/平盘家数
- `limit_up/limit_down`: 涨停/跌停家数
- `distribution`: 涨跌区间分布（10个区间）

**使用场景：**
- 判断市场整体多空氛围
- 极端情绪提示（涨跌超7%个股>50只时预警）

---

### stock_diagnosis
对单只股票进行技术面深度诊断

**参数：**
- `code` (string, 必填): 股票代码，如 `000725`
- `days` (integer, 默认 60): 回看天数

**返回：**
- `mas`: MA5/MA10/MA20/MA30/MA60 均线价格及距收盘百分比
- `signals[]`: 技术信号（多头排列/空头排列/放量/高波动等）

**使用场景：**
- 查看个股均线形态
- 判断多空趋势和关键支撑阻力位

---

### deep_score
多维度量化评分（UZI 风格），每维度 1-10 分

**参数：**
- `code` (string, 必填): 股票代码
- `run_ai` (boolean, 默认 true): 是否运行 AI 综合研判

**评分维度：**
| 维度 | 分值范围 | 核心规则 |
|------|---------|---------|
| 资金面 | 1-10 | 均排名≤15 +3分，趋势↑ +1分 |
| 技术面 | 1-10 | 站上均线数，多/空头排列 |
| 市场情绪 | 1-10 | 全市场情绪分映射 |
| 资金流向 | 1-10 | 主力净流入阈值判断 |
| 龙虎榜 | 1-10 | 涨幅/净买入/上榜次数 |

**使用场景：**
- 快速量化个股多维度质量
- 结合 AI 报告做决策参考

---

### ai_analyze
调用 DeepSeek 大模型进行智能分析

**参数：**
- `code` (string, 必填): 股票代码
- `question` (string): 分析方向或具体问题
- `mode` ("standard"|"deep"): 标准模式/深度(UZI)模式

**返回：**
- standard 模式: AI 对话内容 + 历史
- deep 模式: 多维度评分 + AI 综合研判报告

**使用场景：**
- 全面分析：从资金面、技术面、风险、操作建议四维度
- 专项分析：仅分析资金面或技术面
- 深度分析：多维度量化 + AI 综合研判

---

### akshare_spot
全市场实时行情快照

**参数：**
- `force` (boolean): 是否强制刷新缓存

---

### akshare_limit_pool
涨停/跌停股票列表

**参数：**
- `type` ("up"|"down"): 涨停池或跌停池

---

### akshare_fund_flow
个股资金流向（主力/超大单/大单/中单/小单）

**参数：**
- `code` (string, 必填): 股票代码

---

### ifind_stock_info
通过 iFinD MCP 获取股票详细信息

**参数：**
- `ts_code` (string, 必填): 股票代码，如 `000725.SZ`

**注意：** 需要同花顺 iFinD 桌面端安装后提供客户端证书。

---

### ifind_screener
通过 iFinD MCP 智能选股

**参数：**
- `conditions` (object, 必填): 选股条件字典

**条件示例：**
```json
{"industry": "电子", "pe_lt": 30, "market": "主板"}
```

---

## 数据源说明

| 数据源 | 类型 | 速率限制 | 可用性 |
|--------|------|---------|--------|
| Tushare | 历史日线 | 1次/分 | ✅ 始终可用 |
| AkShare | 实时行情 | 无限制 | ✅ 始终可用 |
| iFinD MCP | 专业全量 | 依订阅 | ⚠️ 需桌面端证书 |
| 腾讯行情 | 批量实时 | 无限制 | ✅ 始终可用 |

## 使用流程

推荐的完整分析流程：

```
1. volume_screener → 筛选资金关注个股
2. market_sentiment → 判断市场环境
3. stock_diagnosis → 个股技术面确认
4. deep_score → 多维度量化评分
5. ai_analyze → AI 综合研判
```

## 故障处理

- **Tushare 限速**: 缓存机制自动处理，首次运行需约 1 分钟
- **数据缺失**: 自动多源降级（Tushare→AkShare→腾讯）
- **iFinD 不可用**: 静默降级到 Tushare/AkShare
- **DeepSeek 超时**: 自动重试，超时 120 秒

---

*最后更新: 2026-06-07*
*数据源: Tushare(历史) + AkShare(实时) + iFinD MCP(专业)*
