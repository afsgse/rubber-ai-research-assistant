"""各页面共用的页头、模拟数据声明、页脚和数字格式。"""

from __future__ import annotations

from typing import Any

import streamlit as st

from config import MOCK_NOTICE, MOCK_TODAY
from styles import esc


def render_mock_notice() -> None:
    st.html(
        f'<div class="mock-banner"><span class="mock-dot"></span><span>{esc(MOCK_NOTICE)}</span></div>',
    )


def render_page_header(title: str, subtitle: str, kicker: str) -> None:
    # 每个页面入口都显式调用，保证“模拟数据”声明固定出现在页面顶部。
    render_mock_notice()
    st.html(
        f"""
        <div class="page-head">
          <div class="page-kicker">{esc(kicker)}</div>
          <h1 class="page-title">{esc(title)}</h1>
          <div class="page-subtitle">{esc(subtitle)}</div>
        </div>
        """,
    )


def render_footer(page_name: str) -> None:
    st.html(
        f"""
        <div class="footer-note">
          <span>大宗商品 AI 投研助手 · {esc(page_name)}</span>
          <span>模拟基准日 {MOCK_TODAY.isoformat()} · 全部为模拟数据 · 不构成投资建议</span>
        </div>
        """,
    )


def format_delta(value: float, unit: str = "", *, percent: float | None = None) -> tuple[str, str]:
    """返回 (符号, CSS 类)。中国市场习惯：上涨红色、下跌绿色。"""
    if value > 0:
        arrow, cls = "▲", "up"
    elif value < 0:
        arrow, cls = "▼", "down"
    else:
        arrow, cls = "■", "flat"
    if percent is not None:
        text = f"{arrow} {value:+,.2f}{unit}（{percent:+.2f}%）"
    else:
        text = f"{arrow} {value:+,.2f}{unit}"
    return text, cls


def render_metric_cards(metrics: list[dict[str, Any]]) -> None:
    cards: list[str] = []
    for item in metrics:
        digits = int(item.get("digits", 2))
        value = f"{item['value']:,.{digits}f}"
        delta = item["change"]
        unit = item["unit"]
        if item["key"] == "tire_rate":
            delta_text = f"▲ {delta:+.2f} 个百分点" if delta > 0 else (f"▼ {delta:+.2f} 个百分点" if delta < 0 else "■ 0.00 个百分点")
        elif item["key"] in {"spot_price", "futures_price"}:
            delta_text = f"▲ {delta:+,.2f}（{item['change_pct']:+.2f}%）" if delta > 0 else (f"▼ {delta:+,.2f}（{item['change_pct']:+.2f}%）" if delta < 0 else "■ 0.00（0.00%）")
        else:
            delta_text = f"▲ {delta:+,.2f} {unit}" if delta > 0 else (f"▼ {delta:+,.2f} {unit}" if delta < 0 else f"■ 0.00 {unit}")
        cls = "up" if delta > 0 else ("down" if delta < 0 else "flat")
        if item["key"] == "port_inventory":
            # 库存上升用琥珀色提示压力；跌用蓝绿色表示去库，不改动红涨绿跌的价格习惯。
            display_cls = "up" if delta > 0 else ("down" if delta < 0 else "flat")
        else:
            display_cls = cls
        cards.append(
            f"""
            <div class="kpi-card" style="--accent:{item['accent']}">
              <div class="kpi-label">{esc(item['label'])}</div>
              <div class="kpi-value">{esc(value)}<span class="kpi-unit">{esc(unit)}</span></div>
              <div class="kpi-delta"><span class="{display_cls}">{esc(delta_text)}</span><span class="flat">较昨日</span></div>
            </div>
            """
        )
    st.html(f'<div class="kpi-grid">{"".join(cards)}</div>')

