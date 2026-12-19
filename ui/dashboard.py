"""页面 1：投研看板。"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from db import get_market_data
from market import compute_market_anomalies, latest_signal, latest_snapshot
from styles import esc, render_section
from ui.common import render_footer, render_metric_cards, render_page_header


def _price_chart(rows: list[dict]) -> alt.Chart:
    df = pd.DataFrame(rows)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    long_df = df.melt(
        id_vars=["trade_date"],
        value_vars=["spot_price", "futures_price"],
        var_name="series",
        value_name="price",
    )
    long_df["系列"] = long_df["series"].map({"spot_price": "现货价", "futures_price": "期货价"})
    long_df["模拟日期"] = long_df["trade_date"].dt.strftime("%m-%d")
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
                "price:Q",
                title="元/吨",
                scale=alt.Scale(zero=False, padding=16),
                axis=alt.Axis(grid=True, gridColor="#E8EEF1", domain=False, tickCount=5, labelColor="#677784", titleColor="#677784"),
            ),
            color=alt.Color(
                "系列:N",
                scale=alt.Scale(domain=["现货价", "期货价"], range=["#0F766E", "#D97706"]),
                legend=alt.Legend(orient="top", title=None, labelColor="#344451", symbolStrokeWidth=3),
            ),
            tooltip=[
                alt.Tooltip("trade_date:T", title="日期", format="%Y-%m-%d"),
                alt.Tooltip("系列:N", title="系列"),
                alt.Tooltip("price:Q", title="价格（元/吨）", format=",.2f"),
            ],
        )
        .properties(height=305, background="#ffffff")
        .configure_view(strokeWidth=0)
        .configure_axis(labelFont="Microsoft YaHei", titleFont="Microsoft YaHei", titlePadding=12)
        .configure_legend(labelFont="Microsoft YaHei")
    )


def _inventory_chart(rows: list[dict]) -> alt.Chart:
    df = pd.DataFrame(rows)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    latest_date = df["trade_date"].max()
    df["阶段"] = df["trade_date"].eq(latest_date).map({True: "最新", False: "历史"})
    return (
        alt.Chart(df)
        .mark_bar(
            cornerRadiusTopLeft=2,
            cornerRadiusTopRight=2,
            size=11,
        )
        .encode(
            x=alt.X(
                "trade_date:T",
                title=None,
                axis=alt.Axis(format="%m-%d", labelAngle=0, grid=False, tickColor="#CBD5DF", labelColor="#677784"),
            ),
            y=alt.Y(
                "port_inventory:Q",
                title="万吨",
                scale=alt.Scale(zero=False, padding=12),
                axis=alt.Axis(grid=True, gridColor="#E8EEF1", domain=False, tickCount=5, labelColor="#677784", titleColor="#677784"),
            ),
            color=alt.Color(
                "阶段:N",
                scale=alt.Scale(domain=["历史", "最新"], range=["#9BBDB8", "#D97706"]),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("trade_date:T", title="日期", format="%Y-%m-%d"),
                alt.Tooltip("port_inventory:Q", title="港口库存（万吨）", format=",.2f"),
            ],
        )
        .properties(height=305, background="#ffffff")
        .configure_view(strokeWidth=0)
        .configure_axis(labelFont="Microsoft YaHei", titleFont="Microsoft YaHei", titlePadding=12)
    )


def _render_alerts(anomalies: list[dict], signal: dict) -> None:
    if not anomalies:
        st.success("今日未触发异常规则，继续按常规频率监控。")
        return
    cards: list[str] = []
    for item in anomalies:
        level_cls = "high" if item["level"] == "高" else ""
        badge_cls = "badge-high" if item["level"] == "高" else "badge-mid"
        cards.append(
            f"""
            <div class="alert-card {level_cls}">
              <div class="alert-top">
                <div><span class="badge {badge_cls}">{esc(item['level'])}优先级</span>&nbsp; <span class="alert-title">{esc(item['title'])}</span></div>
                <div class="alert-value">{esc(item['value_text'])}</div>
              </div>
              <div class="alert-reason">{esc(item['reason'])}</div>
              <div class="alert-action"><strong>核查动作：</strong>{esc(item['action'])}</div>
            </div>
            """
        )
    st.html("".join(cards))
    st.caption(
        f"关联规则观察：综合得分 {signal['score']:+d}，当前为“{signal['direction']}”；仅作模拟研究提示。"
    )


def render() -> None:
    render_page_header(
        "投研看板",
        "把行情、库存与下游开工放在同一张桌面：先看今日变化，再定位异常，最后决定需要核查什么。",
        "NATURAL RUBBER · MARKET MONITOR",
    )
    rows = get_market_data()
    snapshot = latest_snapshot(rows)
    render_metric_cards(snapshot["metrics"])
    st.caption(
        f"模拟基准日 {snapshot['trade_date']} 对比上一交易日 {snapshot['previous_date']}；"
        "基差严格按“现货价 − 期货价”计算。"
    )

    render_section("近 60 个交易日价格", "现货与期货同轴对比，观察期现结构与短期波动", "60D")
    left, right = st.columns([1.68, 1], gap="medium")
    with left:
        with st.container(border=True):
            st.markdown("**现货价 / 期货价走势**")
            st.altair_chart(_price_chart(rows), width="stretch", theme=None)
    with right:
        with st.container(border=True):
            st.markdown("**港口库存变化**")
            st.altair_chart(_inventory_chart(rows), width="stretch", theme=None)
            st.caption("最新一日用琥珀色标出；连续累库阶段直观可见。")

    anomalies = compute_market_anomalies(rows)
    signal = latest_signal(rows)
    render_section("异常提醒", "三类透明规则：基差 Z-score 偏离、库存连续上升、轮胎开工率下降", f"{len(anomalies)} 条")
    alert_col, context_col = st.columns([1.72, 1], gap="medium")
    with alert_col:
        _render_alerts(anomalies, signal)
    with context_col:
        latest = snapshot["latest"]
        prev = snapshot["previous"]
        with st.container(border=True):
            st.markdown("**监控口径**")
            st.html(
                f"""
                <div class="extract-box">
                  <div class="subhead">基差异常</div>
                  <div class="extract-summary">最新基差较近 20 个交易日分布偏离达到 1.5σ 且绝对偏离不少于 180 元/吨。</div>
                  <div class="subhead" style="margin-top:.65rem">库存连续上升</div>
                  <div class="extract-summary">港口库存至少连续 3 个交易日增加。</div>
                  <div class="subhead" style="margin-top:.65rem">开工率下降</div>
                  <div class="extract-summary">轮胎开工率至少连续 3 日回落，或单日降幅达到 0.30 个百分点。</div>
                </div>
                """,
            )
            st.caption(
                f"昨日基差 {prev['basis']:+,.0f} → 今日 {latest['basis']:+,.0f} 元/吨；"
                f"昨日库存 {prev['port_inventory']:.2f} → 今日 {latest['port_inventory']:.2f} 万吨。"
            )
    render_footer("投研看板")
