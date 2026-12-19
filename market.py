"""行情指标、异常监控、规则信号与 60 天模拟回测。

回测只使用当日及历史窗口，持有收益取“模拟日 T 收盘到 T+1 收盘”，
避免把未来价格泄漏到信号中。所有结果仅用于方法演示。
"""

from __future__ import annotations

import statistics
from typing import Any


SIGNAL_THRESHOLD = 1
TRANSACTION_COST_RATE = 0.0005  # 单边 5bp，往返约 10bp，仅作模拟假设


def _change(current: float, previous: float) -> tuple[float, float]:
    absolute = current - previous
    percent = (absolute / previous * 100) if previous else 0.0
    return absolute, percent


def latest_snapshot(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """生成首页五张指标卡所需的今日值与昨日对比。"""
    if len(rows) < 2:
        raise ValueError("至少需要两天行情")
    latest, previous = rows[-1], rows[-2]
    metrics: list[dict[str, Any]] = []
    definitions = [
        ("spot_price", "现货价", "元/吨", "spot", "#0F766E", 2),
        ("futures_price", "期货价", "元/吨", "futures", "#B45309", 2),
        ("basis", "基差", "元/吨", "basis", "#0369A1", 2),
        ("port_inventory", "港口库存", "万吨", "inventory", "#475569", 2),
        ("tire_rate", "轮胎开工率", "%", "operating", "#BE123C", 2),
    ]
    for key, label, unit, tone, accent, digits in definitions:
        change, pct = _change(latest[key], previous[key])
        metrics.append(
            {
                "key": key,
                "label": label,
                "value": latest[key],
                "unit": unit,
                "digits": digits,
                "change": change,
                "change_pct": pct,
                "tone": tone,
                "accent": accent,
            }
        )
    return {
        "trade_date": latest["trade_date"],
        "previous_date": previous["trade_date"],
        "latest": latest,
        "previous": previous,
        "metrics": metrics,
    }


def _consecutive_direction(rows: list[dict[str, Any]], key: str, increasing: bool) -> int:
    count = 0
    for idx in range(len(rows) - 1, 0, -1):
        condition = rows[idx][key] > rows[idx - 1][key] if increasing else rows[idx][key] < rows[idx - 1][key]
        if condition:
            count += 1
        else:
            break
    return count


def compute_market_anomalies(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """根据基差偏离、库存连续上升、开工率下降三条透明规则生成提醒。"""
    anomalies: list[dict[str, Any]] = []
    if len(rows) < 21:
        return anomalies

    # 1) 基差相对近 20 个交易日分布的偏离程度（Z-score）。
    window = rows[-20:]
    bases = [item["basis"] for item in window]
    mean_basis = statistics.mean(bases)
    std_basis = statistics.pstdev(bases)
    latest_basis = window[-1]["basis"]
    deviation = latest_basis - mean_basis
    z_score = deviation / std_basis if std_basis > 0.01 else 0.0
    if abs(z_score) >= 1.5 and abs(deviation) >= 180:
        direction_text = "高于" if deviation > 0 else "低于"
        anomalies.append(
            {
                "type": "basis",
                "level": "高" if abs(z_score) >= 2.2 else "中",
                "title": "基差异常",
                "value_text": f"{latest_basis:,.0f} 元/吨",
                "reason": (
                    f"基差 {latest_basis:,.0f} 元/吨，{direction_text}近20日均值 "
                    f"{mean_basis:,.0f} 元/吨；偏离 {deviation:+,.0f} 元/吨（{z_score:+.1f}σ）。"
                ),
                "action": "核查现货成交、仓单和交割月结构，区分真实紧缺与低流动性报价。",
            }
        )

    # 2) 港口库存连续增加，反映到港与出库的相对强弱。
    inventory_up_days = _consecutive_direction(rows, "port_inventory", increasing=True)
    if inventory_up_days >= 3:
        start_inventory = rows[-1 - inventory_up_days]["port_inventory"]
        increase = rows[-1]["port_inventory"] - start_inventory
        anomalies.append(
            {
                "type": "inventory",
                "level": "高" if inventory_up_days >= 5 or increase >= 1.0 else "中",
                "title": "库存连续上升",
                "value_text": f"{rows[-1]['port_inventory']:.2f} 万吨",
                "reason": (
                    f"港口库存已连续 {inventory_up_days} 个交易日上升，累计增加 {increase:+.2f} 万吨，"
                    "供给到港快于下游消化。"
                ),
                "action": "拆分到港量、保税区入库与贸易商出库速度，确认是季节性到港还是需求转弱。",
            }
        )

    # 3) 轮胎开工率连续回落，反映下游生产负荷变化。
    rate_down_days = _consecutive_direction(rows, "tire_rate", increasing=False)
    latest_rate_change = rows[-1]["tire_rate"] - rows[-2]["tire_rate"]
    if rate_down_days >= 3 or latest_rate_change <= -0.30:
        drop = rows[-1]["tire_rate"] - rows[-1 - max(rate_down_days, 1)]["tire_rate"]
        anomalies.append(
            {
                "type": "tire_rate",
                "level": "高" if rate_down_days >= 5 or drop <= -1.5 else "中",
                "title": "轮胎开工率下降",
                "value_text": f"{rows[-1]['tire_rate']:.2f}%",
                "reason": (
                    f"轮胎开工率已连续 {rate_down_days} 个交易日下降，累计回落 {drop:.2f} 个百分点，"
                    "下游采购意愿承压。"
                ),
                "action": "继续跟踪全钢胎与半钢胎分化、成品库存、检修计划及终端订单。",
            }
        )
    return anomalies


def calculate_signal(window: list[dict[str, Any]]) -> dict[str, Any]:
    """对给定历史窗口计算透明加权规则信号，返回原因和反向证据。"""
    if len(window) < 20:
        return {
            "trade_date": window[-1]["trade_date"] if window else "",
            "direction": "中性",
            "score": 0,
            "confidence": "低",
            "factors": [],
            "trigger_reasons": ["历史样本不足 20 个交易日，暂不生成有效信号。"],
            "counter_evidence": ["数据不足本身是结论的不确定性来源。"],
        }

    latest = window[-1]
    bases = [row["basis"] for row in window[-20:]]
    mean_basis = statistics.mean(bases)
    std_basis = statistics.pstdev(bases)
    basis_deviation = latest["basis"] - mean_basis
    basis_z = basis_deviation / std_basis if std_basis > 0.01 else 0.0
    # 基差同时受“标准分 + 最小绝对偏离”约束，避免低波动期的微小噪声被放大。
    if basis_z >= 1.5 and basis_deviation >= 120:
        basis_score = 2
        basis_direction = "偏多"
        basis_reason = f"基差较20日均值高 {basis_deviation:+.0f} 元/吨，现货相对期货偏强。"
    elif basis_z <= -1.5 and basis_deviation <= -120:
        basis_score = -2
        basis_direction = "偏空"
        basis_reason = f"基差较20日均值低 {basis_deviation:+.0f} 元/吨，现货相对期货偏弱。"
    elif basis_z >= 0.9 and basis_deviation >= 60:
        basis_score = 1
        basis_direction = "偏多"
        basis_reason = f"基差较20日均值高 {basis_deviation:+.0f} 元/吨，出现温和偏强信号。"
    elif basis_z <= -0.9 and basis_deviation <= -60:
        basis_score = -1
        basis_direction = "偏空"
        basis_reason = f"基差较20日均值低 {basis_deviation:+.0f} 元/吨，出现温和偏弱信号。"
    else:
        basis_score = 0
        basis_direction = "中性"
        basis_reason = f"基差偏离 {basis_deviation:+.0f} 元/吨（{basis_z:+.1f}σ），未达到有效阈值。"

    inv_change = latest["port_inventory"] - window[-6]["port_inventory"]
    inv_up_days = _consecutive_direction(window, "port_inventory", increasing=True)
    inv_down_days = _consecutive_direction(window, "port_inventory", increasing=False)
    if inv_change >= 1.0 and inv_up_days >= 3:
        inv_score, inv_direction = -2, "偏空"
    elif inv_change >= 0.4:
        inv_score, inv_direction = -1, "偏空"
    elif inv_change <= -1.0 and inv_down_days >= 3:
        inv_score, inv_direction = 2, "偏多"
    elif inv_change <= -0.4:
        inv_score, inv_direction = 1, "偏多"
    else:
        inv_score, inv_direction = 0, "中性"
    if inv_score < 0:
        inv_reason = f"5日港口库存变化 {inv_change:+.2f} 万吨，库存累积对价格偏空。"
    elif inv_score > 0:
        inv_reason = f"5日港口库存变化 {inv_change:+.2f} 万吨，库存去化对价格偏多。"
    else:
        inv_reason = f"5日港口库存变化 {inv_change:+.2f} 万吨，变化未达到有效阈值。"

    rate_change = latest["tire_rate"] - window[-6]["tire_rate"]
    rate_down_days = _consecutive_direction(window, "tire_rate", increasing=False)
    rate_up_days = _consecutive_direction(window, "tire_rate", increasing=True)
    if rate_change <= -1.5 and rate_down_days >= 3:
        rate_score, rate_direction = -2, "偏空"
    elif rate_change <= -0.5:
        rate_score, rate_direction = -1, "偏空"
    elif rate_change >= 1.5 and rate_up_days >= 3:
        rate_score, rate_direction = 2, "偏多"
    elif rate_change >= 0.5:
        rate_score, rate_direction = 1, "偏多"
    else:
        rate_score, rate_direction = 0, "中性"
    if rate_score < 0:
        rate_reason = f"5日轮胎开工率变化 {rate_change:+.2f} 个百分点，下游负荷下降偏空。"
    elif rate_score > 0:
        rate_reason = f"5日轮胎开工率变化 {rate_change:+.2f} 个百分点，下游负荷改善偏多。"
    else:
        rate_reason = f"5日轮胎开工率变化 {rate_change:+.2f} 个百分点，变化有限。"

    factors = [
        {
            "name": "基差偏离",
            "score": basis_score,
            "direction": basis_direction,
            "reading": f"{basis_deviation:+.0f} 元/吨（20日）",
            "reason": basis_reason,
        },
        {
            "name": "库存变化",
            "score": inv_score,
            "direction": inv_direction,
            "reading": f"{inv_change:+.2f} 万吨（5日）",
            "reason": inv_reason,
        },
        {
            "name": "开工率变化",
            "score": rate_score,
            "direction": rate_direction,
            "reading": f"{rate_change:+.2f} 个百分点（5日）",
            "reason": rate_reason,
        },
    ]
    total_score = sum(item["score"] for item in factors)
    if total_score >= SIGNAL_THRESHOLD:
        direction = "偏多"
    elif total_score <= -SIGNAL_THRESHOLD:
        direction = "偏空"
    else:
        direction = "中性"
    confidence = "高" if abs(total_score) >= 4 else ("中" if abs(total_score) >= 2 else "低")

    target_sign = 1 if direction == "偏多" else (-1 if direction == "偏空" else 0)
    if target_sign == 0:
        trigger_reasons = [
            f"综合得分 {total_score:+d}，未达到 ±{SIGNAL_THRESHOLD} 的方向阈值。"
        ] + [item["reason"] for item in factors if item["score"] != 0]
        counter_evidence = [
            f"{item['name']}给出{item['direction']}证据（{item['score']:+d}）：{item['reason']}"
            for item in factors
            if item["score"] != 0
        ]
        if not counter_evidence:
            counter_evidence = ["三项因子均未触发，需等待新的库存、开工率或基差数据。"]
    else:
        trigger_reasons = [
            f"{item['name']}（{item['score']:+d}）：{item['reason']}"
            for item in factors
            if item["score"] * target_sign > 0
        ]
        counter_evidence = [
            f"{item['name']}（{item['score']:+d}）：{item['reason']}"
            for item in factors
            if item["score"] * target_sign < 0
        ]
        if not counter_evidence:
            if direction == "偏空":
                counter_evidence = [
                    "暂无直接反向因子；若基差回升至20日均值上方且库存转为下降，偏空评分可能下修。"
                ]
            else:
                counter_evidence = [
                    "暂无直接反向因子；若库存重新累积且轮胎开工率继续下降，偏多评分可能下修。"
                ]

    return {
        "trade_date": latest["trade_date"],
        "direction": direction,
        "score": total_score,
        "confidence": confidence,
        "factors": factors,
        "trigger_reasons": trigger_reasons,
        "counter_evidence": counter_evidence,
    }


def generate_signal_series(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """逐日滚动生成信号；每一天只使用截至该日的历史数据。"""
    return [calculate_signal(rows[: idx + 1]) for idx in range(19, len(rows))]


def latest_signal(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return calculate_signal(rows)


def run_backtest(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """使用次日收盘收益评估规则方向；包含 5bp 单边模拟成本与最终平仓成本。"""
    signals = generate_signal_series(rows)
    signal_map = {item["trade_date"]: item for item in signals}
    position_map = {"偏多": 1, "偏空": -1, "中性": 0}

    equity = 1.0
    peak = 1.0
    max_drawdown = 0.0
    benchmark_equity = 1.0
    curve: list[dict[str, Any]] = [
        {
            "trade_date": rows[0]["trade_date"],
            "equity": 1.0,
            "benchmark": 1.0,
            "position": 0,
            "daily_return": 0.0,
            "signal_direction": "中性",
            "signal_score": 0,
        }
    ]
    active_position = 0

    # 持有区间为 T 收盘到 T+1 收盘；成本在换仓或平仓时扣除。
    for idx in range(len(rows) - 1):
        signal = signal_map.get(rows[idx]["trade_date"], {"direction": "中性", "score": 0})
        desired = position_map[signal["direction"]]
        turnover = abs(desired - active_position)
        cost = turnover * TRANSACTION_COST_RATE
        futures_return = rows[idx + 1]["futures_price"] / rows[idx]["futures_price"] - 1
        strategy_return = desired * futures_return - cost
        active_position = desired
        equity *= 1 + strategy_return
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity / peak - 1)
        benchmark_equity *= 1 + futures_return
        curve.append(
            {
                "trade_date": rows[idx + 1]["trade_date"],
                "equity": round(equity, 6),
                "benchmark": round(benchmark_equity, 6),
                "position": active_position,
                "daily_return": round(strategy_return, 6),
                "signal_direction": signal["direction"],
                "signal_score": signal["score"],
            }
        )

    # 最后一个交易日若仍有持仓，按模拟收盘价平仓并扣一次单边成本。
    if active_position != 0:
        equity *= 1 - TRANSACTION_COST_RATE
        curve[-1]["equity"] = round(equity, 6)
        final_drawdown = equity / max(peak, equity) - 1
        max_drawdown = min(max_drawdown, final_drawdown)

    # 以连续同方向持仓定义一笔交易，计算逐笔收益与胜率。
    tradable_positions: list[tuple[int, int]] = []
    for idx in range(len(rows) - 1):
        direction = signal_map.get(rows[idx]["trade_date"], {"direction": "中性"})["direction"]
        tradable_positions.append((idx, position_map[direction]))

    trades: list[dict[str, Any]] = []
    current_pos = 0
    entry_idx = -1
    for idx, desired in tradable_positions:
        if desired != current_pos:
            if current_pos != 0 and entry_idx >= 0:
                entry_price = rows[entry_idx]["futures_price"]
                exit_price = rows[idx]["futures_price"]
                gross = current_pos * (exit_price / entry_price - 1)
                net = gross - 2 * TRANSACTION_COST_RATE
                trades.append(
                    {
                        "entry_date": rows[entry_idx]["trade_date"],
                        "exit_date": rows[idx]["trade_date"],
                        "direction": "偏多" if current_pos > 0 else "偏空",
                        "return": net,
                    }
                )
            current_pos = desired
            entry_idx = idx if desired != 0 else -1

    if current_pos != 0 and entry_idx >= 0:
        entry_price = rows[entry_idx]["futures_price"]
        exit_price = rows[-1]["futures_price"]
        gross = current_pos * (exit_price / entry_price - 1)
        net = gross - 2 * TRANSACTION_COST_RATE
        trades.append(
            {
                "entry_date": rows[entry_idx]["trade_date"],
                "exit_date": rows[-1]["trade_date"],
                "direction": "偏多" if current_pos > 0 else "偏空",
                "return": net,
            }
        )

    wins = sum(1 for trade in trades if trade["return"] > 0)
    win_rate = wins / len(trades) if trades else 0.0
    final_equity = curve[-1]["equity"]
    metrics = {
        "win_rate": win_rate,
        "wins": wins,
        "cumulative_return": final_equity - 1,
        "max_drawdown": max_drawdown,
        "trade_count": len(trades),
        "final_equity": final_equity,
        "benchmark_return": benchmark_equity - 1,
        "transaction_cost_bps": int(TRANSACTION_COST_RATE * 10000),
        "sample_days": len(rows),
        "signal_days": len(signals),
    }
    return {"metrics": metrics, "curve": curve, "trades": trades, "signals": signals}
