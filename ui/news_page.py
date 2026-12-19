"""页面 2：资讯提取。"""

from __future__ import annotations

import math
from typing import Any

import streamlit as st

from config import MOCK_TODAY, NEWS_CATEGORIES
from db import get_news, get_prompt_template
from news import generate_daily_summary
from styles import direction_badge, esc, intensity_badge, render_section
from ui.common import render_footer, render_page_header


def _list_html(items: list[str]) -> str:
    return '<ul class="summary-list">' + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"


def _render_summary(result: dict[str, Any]) -> None:
    st.html(
        f"""
        <div class="summary-box">
          <div class="summary-head">
            <div class="summary-title">今日模拟投研摘要</div>
            <span class="badge badge-low">{esc(result.get('method', '本地规则摘要'))}</span>
          </div>
          <div class="subhead">核心要点</div>
          {_list_html(result['highlights'])}
          <div class="subhead" style="margin-top:.86rem;color:#b42318">利多因素</div>
          {_list_html(result['bullish'])}
          <div class="subhead" style="margin-top:.86rem;color:#087443">利空因素</div>
          {_list_html(result['bearish'])}
          <div class="subhead" style="margin-top:.86rem;color:#8a5108">待核实事项</div>
          {_list_html(result['verify'])}
        </div>
        """,
    )
    if result.get("fallback_reason"):
        st.caption(f"大模型未返回有效结果，已自动回退本地规则：{result['fallback_reason']}")


def _news_card(row: dict[str, Any]) -> str:
    variables = row.get("variables") or []
    var_html = "".join(f'<span class="var-chip">{esc(v)}</span>' for v in variables)
    return f"""
    <div class="news-card">
      <div class="news-meta">
        <span>{esc(row['publish_date'])}</span>
        <span class="chip">{esc(row['category'])}</span>
        {direction_badge(row['impact_direction'])}
        {intensity_badge(row['impact_intensity'])}
        <span>来源：{esc(row['source'])}</span>
      </div>
      <div class="news-title">{esc(row['title'])}</div>
      <div class="news-body">{esc(row['body'])}</div>
      <div class="extract-box">
        <div class="news-meta" style="margin-bottom:.4rem"><strong style="color:#0b5d57">AI 自动提取</strong><span>· {esc(row['extraction_method'])}</span></div>
        <div class="extract-summary"><strong>摘要：</strong>{esc(row['summary'])}</div>
        <div class="extract-vars"><span class="io-label" style="margin:0">涉及变量</span>{var_html}</div>
      </div>
    </div>
    """


def render() -> None:
    render_page_header(
        "资讯提取",
        "模拟资讯进入系统后先结构化为方向、强度、变量和摘要；没有 API Key 时由本地词典与规则完成，并保留可解释字段。",
        "NEWS EXTRACTION · STRUCTURED SIGNALS",
    )
    all_news = get_news()
    today_rows = [row for row in all_news if row["publish_date"] == MOCK_TODAY.isoformat()]

    with st.container(border=True):
        left, right = st.columns([2.1, 1], vertical_alignment="center")
        with left:
            st.markdown("**今日投研摘要**")
            st.caption(
                f"汇总模拟基准日 {MOCK_TODAY.isoformat()} 的 {len(today_rows)} 条资讯，自动归类为要点、利多、利空与待核实事项。"
            )
        with right:
            generate = st.button("一键生成今日投研摘要", type="primary", width="stretch")
        if generate:
            template = get_prompt_template("今日投研摘要")
            with st.spinner("正在汇总当日模拟资讯…"):
                st.session_state["daily_summary"] = generate_daily_summary(
                    today_rows,
                    prompt_template=template["content"] if template else None,
                    use_llm=True,
                )
        if "daily_summary" in st.session_state:
            _render_summary(st.session_state["daily_summary"])
        else:
            st.caption("点击右侧按钮即可生成；输出固定为 4 条核心要点，并区分多空和待核实信息。")

    render_section("模拟资讯流", "可按日期、分类、影响方向组合筛选；每条均展示原文与结构化提取结果", f"{len(all_news)} 条")
    dates = sorted({row["publish_date"] for row in all_news}, reverse=True)
    filter_cols = st.columns([1.05, 1.8, 1.15], gap="medium")
    with filter_cols[0]:
        date_option = st.selectbox("发布日期", ["全部日期"] + dates, index=0)
    with filter_cols[1]:
        selected_categories = st.multiselect(
            "资讯分类",
            options=NEWS_CATEGORIES,
            default=[],
            placeholder="全部分类",
        )
    with filter_cols[2]:
        selected_directions = st.multiselect(
            "影响方向",
            options=["利多", "利空", "中性"],
            default=[],
            placeholder="全部方向",
        )

    filtered = all_news
    if date_option != "全部日期":
        filtered = [row for row in filtered if row["publish_date"] == date_option]
    if selected_categories:
        filtered = [row for row in filtered if row["category"] in selected_categories]
    if selected_directions:
        filtered = [row for row in filtered if row["impact_direction"] in selected_directions]

    page_size = 6
    total_pages = max(1, math.ceil(len(filtered) / page_size))
    signature = (date_option, tuple(selected_categories), tuple(selected_directions))
    if st.session_state.get("news_filter_signature") != signature:
        st.session_state["news_filter_signature"] = signature
        st.session_state["news_page"] = 1
    current_page = min(max(1, int(st.session_state.get("news_page", 1))), total_pages)
    st.session_state["news_page"] = current_page

    if not filtered:
        st.info("当前筛选条件下没有模拟资讯，请放宽日期、分类或方向。")
    else:
        start = (current_page - 1) * page_size
        for row in filtered[start : start + page_size]:
            st.html(_news_card(row))

    nav_left, nav_mid, nav_right = st.columns([1, 2.2, 1], vertical_alignment="center")
    with nav_left:
        if st.button("← 上一页", disabled=current_page <= 1, width="stretch"):
            st.session_state["news_page"] = current_page - 1
            st.rerun()
    with nav_mid:
        st.html(
            f"<div style='text-align:center;color:#687885;font-size:.82rem;padding-top:.25rem'>第 {current_page} / {total_pages} 页 · 当前筛选命中 {len(filtered)} 条</div>",
        )
    with nav_right:
        if st.button("下一页 →", disabled=current_page >= total_pages, width="stretch"):
            st.session_state["news_page"] = current_page + 1
            st.rerun()
    render_footer("资讯提取")
