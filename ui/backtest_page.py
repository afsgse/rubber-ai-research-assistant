"""页面 5：信号核验与模拟回测。"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from db import get_market_data
from market import (
    SIGNAL_THRESHOLD,
    TRANSACTION_COST_RATE,
    latest_signal,
    run_backtest,
)
from styles import direction_badge, esc, render_section
from ui.common import render_footer, render_page_header


def _list_html(items: list[str]) -> str:
    return '<ul class="evidence-list">' + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"


def _equity_chart(curve: list[dict]) -> alt.Chart:
    df = pd.DataFrame(curve)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["策略净值"] = df["equity"] * 100
    df["期货持有基准"] = df["benchmark"] * 100
    long_df = df.melt(
        id_vars=["trade_date", "signal_direction"],
        value_vars=["策略净值", "期货持有基准"],
        var_name="曲线",
        value_name="净值",
    )
    return (
        alt.Chart(long_df)
        .mark_line(strokeWidth=2.4, interpolate="monotone")
        .encode(
            x=alt.X(
                "trade_date:T",
                title=None,
                axis=alt.Axis(format="%m-%d", labelAngle=0, grid=False, tickColor="#CBD5DF", labelColor="#677784"),
            ),
            y=alt.Y(
                "净值:Q",
                title="模拟净值（起点=100）",
                scale=alt.Scale(zero=False, padding=12),
                axis=alt.Axis(grid=True, gridColor="#E8EEF1", domain=False, tickCount=5, labelColor="#677784", titleColor="#677784"),
            ),
            color=alt.Color(
                "曲线:N",
                scale=alt.Scale(domain=["策略净值", "期货持有基准"], range=["#0F766E", "#94A3B8"]),
                legend=alt.Legend(orient="top", title=None, labelColor="#344451", symbolStrokeWidth=3),
            ),
            tooltip=[
                alt.Tooltip("trade_date:T", title="日期", format="%Y-%m-%d"),
                alt.Tooltip("曲线:N", title="曲线"),
                alt.Tooltip("净值:Q", title="模拟净值", format=".2f"),
                alt.Tooltip("signal_direction:N", title="当日信号"),
            ],
        )
        .properties(height=320, background="#ffffff")
        .configure_view(strokeWidth=0)
        .configure_axis(labelFont="Microsoft YaHei", titleFont="Microsoft YaHei", titlePadding=12)
        .configure_legend(labelFont="Microsoft YaHei")
    )


def _render_signal(signal: dict) -> None:
    direction = signal["direction"]
    badge = direction_badge(direction)
    st.html(
        f"""
        <div class="signal-hero">
          <div class="signal-top">
            <div>
              <div class="io-label">LATEST RULE SIGNAL · {esc(signal['trade_date'])}</div>
              <div class="signal-name">{badge}&nbsp; {esc(direction)}信号</div>
            </div>
            <div class="signal-score">综合得分<strong>{signal['score']:+d}</strong>置信标签：{esc(signal['confidence'])}</div>
          </div>
        </div>
        """,
    )
    reason_col, counter_col = st.columns(2, gap="medium")
    with reason_col:
        st.html(
            f'<div class="evidence-box" style="border:1px solid #d9e8e5;border-radius:10px;padding:.82rem"><div class="evidence-title good">触发原因 · 支持当前信号</div>{_list_html(signal["trigger_reasons"])}</div>',
        )
    with counter_col:
        st.html(
            f'<div class="evidence-box" style="border:1px solid #f0d8b2;border-radius:10px;padding:.82rem;margin-top:0"><div class="evidence-title warn">反向证据 / 保留项</div>{_list_html(signal["counter_evidence"])}</div>',
        )

    factor_df = pd.DataFrame(
        [
            {
                "规则因子": item["name"],
                "当前读数": item["reading"],
                "得分": f"{item['score']:+d}",
                "方向": item["direction"],
                "解释": item["reason"],
            }
            for item in signal["factors"]
        ]
    )
    st.markdown("**规则因子拆解**")
    st.dataframe(
        factor_df,
        hide_index=True,
        width="stretch",
        column_config={"解释": st.column_config.TextColumn(width="large")},
    )
    st.caption(
        f"评分规则：基差、库存、开工率三项因子得分相加；综合得分 ≥ +{SIGNAL_THRESHOLD} 判为偏多，"
        f"≤ -{SIGNAL_THRESHOLD} 判为偏空，其余为中性。每个因子和整体结论均保留反向证据。"
    )


def _metric_cards(metrics: dict) -> None:
    cards = [
        ("策略胜率", f"{metrics['win_rate'] * 100:.1f}%", f"{metrics['wins']} 胜 / {metrics['trade_count']} 笔交易", "#0F766E"),
        ("累计收益", f"{metrics['cumulative_return'] * 100:+.2f}%", f"净值 {metrics['final_equity']:.4f}", "#0F766E"),
        ("最大回撤", f"{metrics['max_drawdown'] * 100:.2f}%", "基于每日策略净值", "#B42318"),
        ("交易次数", f"{metrics['trade_count']} 笔", f"手续费假设：单边 {metrics['transaction_cost_bps']}bp", "#0369A1"),
    ]
    html = "".join(
        f"""
        <div class="kpi-card" style="--accent:{accent}">
          <div class="kpi-label">{esc(label)}</div>
          <div class="kpi-value">{esc(value)}</div>
          <div class="kpi-delta"><span class="flat">{esc(sub)}</span></div>
        </div>
        """
        for label, value, sub, accent in cards
    )
    st.html(f'<div class="kpi-grid" style="grid-template-columns:repeat(4,minmax(0,1fr))">{html}</div>')


def render() -> None:
    render_page_header(
        "信号核验与回测",
        "规则信号不只给方向：每个判断都拆出触发因子、相反证据和可追溯读数，再用 60 天模拟数据检验这套规则。",
        "SIGNAL AUDIT · SIMULATED BACKTEST",
    )
    rows = get_market_data()
    signal = latest_signal(rows)
    backtest = run_backtest(rows)

    render_section("最新规则信号", "截至模拟基准日的透明规则输出；不构成投资建议", "LATEST")
    _render_signal(signal)

    render_section("逐日信号审计", "每一天的信号均保留触发原因和反向证据，便于抽查逻辑是否稳定", f"{len(backtest['signals'])} 个信号日")
    history_df = pd.DataFrame(
        [
            {
                "日期": item["trade_date"],
                "方向": item["direction"],
                "得分": item["score"],
                "触发原因": "；".join(item["trigger_reasons"]),
                "反向证据 / 保留项": "；".join(item["counter_evidence"]),
            }
            for item in reversed(backtest["signals"])
        ]
    )
    st.dataframe(
        history_df,
        hide_index=True,
        width="stretch",
        height=300,
        column_config={
            "触发原因": st.column_config.TextColumn(width="large"),
            "反向证据 / 保留项": st.column_config.TextColumn(width="large"),
        },
    )

    render_section("60 天模拟回测", "规则只用截至当日的历史窗口；方向收益取下一交易日收盘价变化", "BACKTEST")
    st.html(
        '<div class="mock-banner"><span class="mock-dot"></span><span>模拟回测，不代表真实收益，不构成投资建议。结果依赖人为设定的模拟数据与成本假设。</span></div>',
    )
    _metric_cards(backtest["metrics"])
    with st.container(border=True):
        st.markdown("**模拟净值曲线 · 起点 100**")
        st.altair_chart(_equity_chart(backtest["curve"]), width="stretch", theme=None)
        st.caption(
            f"样本 {backtest['metrics']['sample_days']} 天，期货持有基准收益 {backtest['metrics']['benchmark_return'] * 100:+.2f}%；"
            f"策略单边成本假设 {TRANSACTION_COST_RATE * 10000:.0f}bp，持仓方向改变或平仓时扣费。"
        )

    with st.expander("查看逐笔交易明细与回测边界", expanded=False):
        trade_df = pd.DataFrame(
            [
                {
                    "入场日": item["entry_date"],
                    "离场日": item["exit_date"],
                    "方向": item["direction"],
                    "单笔净收益": f"{item['return'] * 100:+.2f}%",
                }
                for item in backtest["trades"]
            ]
        )
        st.dataframe(trade_df, hide_index=True, width="stretch")
        st.markdown(
            """
            **方法与边界**

            - 每个交易日仅使用截至当日的基差、库存与开工率数据生成信号，不使用未来数据。
            - 偏多按 +1 单位、偏空按 -1 单位暴露于模拟期货价格，中性为空仓；收益按 T 日至 T+1 日收盘变化计算。
            - 胜率按连续同方向持仓定义一笔交易，已扣除往返成本；未模拟保证金、强行平仓、涨跌停、冲击成本与展期。
            - 回测收益略低于期货基准并不矛盾：胜率不是唯一指标，少数亏损交易的幅度也会显著影响累计结果。
            """
        )
    render_footer("信号核验与回测")
