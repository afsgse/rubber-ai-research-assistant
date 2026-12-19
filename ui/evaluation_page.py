"""页面 6：离线效果评估与人工反馈闭环。"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config import MOCK_TODAY
from db import (
    add_feedback,
    get_eval_questions,
    get_feedback,
    get_kb_documents,
    get_news,
)
from evaluation import evaluate_kb, evaluate_news_extraction
from news import generate_daily_summary_rule
from styles import esc, render_section
from ui.common import render_footer, render_page_header


def _metric_row(items: list[tuple[str, str, str, str]]) -> None:
    cards = "".join(
        f"""
        <div class="kpi-card" style="--accent:{accent}">
          <div class="kpi-label">{esc(label)}</div>
          <div class="kpi-value">{esc(value)}</div>
          <div class="kpi-delta"><span class="flat">{esc(sub)}</span></div>
        </div>
        """
        for label, value, sub, accent in items
    )
    st.html(
        f'<div class="kpi-grid" style="grid-template-columns:repeat({len(items)},minmax(0,1fr))">{cards}</div>',
    )


def _render_kb_evaluation() -> None:
    documents = get_kb_documents()
    questions = get_eval_questions()
    result = evaluate_kb(documents, questions, use_llm=False)
    render_section(
        "知识库问答评测",
        "20 道固定题：17 道资料内问题检验来源命中与关键证据，3 道越界问题检验能否明确拒答",
        "DETERMINISTIC · LOCAL RAG",
    )
    _metric_row(
        [
            ("通过率", f"{result['pass_rate'] * 100:.1f}%", f"{result['passed']} / {result['total']} 题通过", "#0F766E"),
            ("错误题数", str(len(result["wrong"])), "来源未命中或拒答失败", "#B42318" if result["wrong"] else "#475569"),
            ("越界拒答", f"{sum(1 for row in result['details'] if row['should_refuse'] and row['passed'])} / 3", "无依据问题不编造", "#0369A1"),
        ]
    )
    st.progress(result["pass_rate"], text=f"知识库问答通过率 {result['pass_rate'] * 100:.1f}%")

    st.markdown(f"**错误题列表 · {len(result['wrong'])} 题**")
    if result["wrong"]:
        for item in result["wrong"]:
            st.html(
                f"""
                <div class="alert-card">
                  <div class="alert-top"><span class="alert-title">{esc(item['question_id'])} · {esc(item['question'])}</span><span class="badge badge-high">未通过</span></div>
                  <div class="alert-reason">{esc(item['reason'])}</div>
                  <div class="alert-action">期望资料：{esc('、'.join(item['expected_doc_keys']) or '应拒答')}；实际命中：{esc('、'.join(item['actual_doc_keys']) or '拒答')}</div>
                </div>
                """,
            )
    else:
        st.success("错误题列表为空：20 道评测题全部通过，包含 3 道资料范围外问题的明确拒答。")

    detail_df = pd.DataFrame(
        [
            {
                "题号": row["question_id"],
                "问题": row["question"],
                "结果": "通过" if row["passed"] else "未通过",
                "判定依据": row["reason"],
                "期望来源": " / ".join(row["expected_doc_keys"]) or "拒答",
                "实际命中": " / ".join(row["actual_doc_keys"]) or "拒答",
            }
            for row in result["details"]
        ]
    )
    with st.expander("查看 20 道题逐题明细", expanded=False):
        st.dataframe(detail_df, hide_index=True, width="stretch", height=430)


def _render_news_evaluation() -> None:
    news_rows = get_news()
    result = evaluate_news_extraction(news_rows)
    render_section(
        "资讯提取评测",
        "以人工编写的期望标签为金标准，检验本地规则在 30 条模拟资讯上的分类与方向判断",
        "LABELED SET · 30 ITEMS",
    )
    _metric_row(
        [
            ("分类准确率", f"{result['category_accuracy'] * 100:.1f}%", f"{result['category_correct']} / {result['total']} 条正确", "#0F766E"),
            ("方向判断准确率", f"{result['direction_accuracy'] * 100:.1f}%", f"{result['direction_correct']} / {result['total']} 条正确", "#0369A1"),
            ("评测样本", str(result["total"]), "6 个分类 · 3 种方向", "#475569"),
        ]
    )
    st.caption("规则基线可解释、可复现；错误样本说明词典规则对语境反转和跨主题表述仍有局限，可作为后续 Prompt/模型优化依据。")

    category_title = f"分类错误列表 · {len(result['category_errors'])} 条"
    direction_title = f"方向判断错误列表 · {len(result['direction_errors'])} 条"
    left, right = st.columns(2, gap="medium")
    with left:
        st.markdown(f"**{category_title}**")
        if result["category_errors"]:
            for item in result["category_errors"]:
                st.html(
                    f"""
                    <div class="alert-card">
                      <div class="alert-top"><span class="alert-title">#{item['id']} · {esc(item['title'])}</span><span class="badge badge-mid">分类偏差</span></div>
                      <div class="alert-reason">人工标签：<strong>{esc(item['expected'])}</strong> → 规则预测：<strong>{esc(item['predicted'])}</strong></div>
                    </div>
                    """,
                )
        else:
            st.success("分类错误列表为空。")
    with right:
        st.markdown(f"**{direction_title}**")
        if result["direction_errors"]:
            for item in result["direction_errors"]:
                st.html(
                    f"""
                    <div class="alert-card">
                      <div class="alert-top"><span class="alert-title">#{item['id']} · {esc(item['title'])}</span><span class="badge badge-mid">方向偏差</span></div>
                      <div class="alert-reason">人工标签：<strong>{esc(item['expected'])}</strong> → 规则预测：<strong>{esc(item['predicted'])}</strong></div>
                      <div class="alert-action">{esc(item['body'])}</div>
                    </div>
                    """,
                )
        else:
            st.success("方向错误列表为空。")


def _render_feedback() -> None:
    today_news = [row for row in get_news() if row["publish_date"] == MOCK_TODAY.isoformat()]
    summary = generate_daily_summary_rule(today_news)
    points: list[tuple[str, str]] = []
    for idx, text in enumerate(summary["highlights"], start=1):
        points.append((f"核心要点 {idx}", text))
    for idx, text in enumerate(summary["bullish"], start=1):
        points.append((f"利多因素 {idx}", text))
    for idx, text in enumerate(summary["bearish"], start=1):
        points.append((f"利空因素 {idx}", text))
    for idx, text in enumerate(summary["verify"], start=1):
        points.append((f"待核实事项 {idx}", text))

    render_section(
        "人工反馈闭环",
        "对 AI 摘要点标记有用/无用并填写修正意见；反馈写入 SQLite，用于复盘摘要误判、追踪 Prompt 改进方向",
        "HUMAN FEEDBACK LOOP",
    )
    records = get_feedback()
    useful_count = sum(1 for row in records if row["helpful"])
    _metric_row(
        [
            ("已保存反馈", str(len(records)), "SQLite feedback 表", "#0F766E"),
            ("标记有用", str(useful_count), "人工确认", "#087443"),
            ("标记无用", str(len(records) - useful_count), "进入修正复盘", "#B45309"),
        ]
    )
    with st.form("feedback_form", border=True):
        labels = [f"[{group}] {text}" for group, text in points]
        selected_label = st.selectbox("选择要评价的 AI 摘要点", labels, key="feedback_point_select")
        point_text = selected_label.split("] ", 1)[1]
        group_label = selected_label.split(" ", 1)[0].strip("[")
        helpful_label = st.radio("这条摘要点是否有用？", ["有用", "无用"], horizontal=True, key="feedback_helpful")
        correction = st.text_area(
            "修正意见（必填）",
            placeholder="例如：应补充库存累积与开工率下降同时出现的交叉验证，不要只复述标题。",
            height=100,
            key="feedback_correction",
        )
        submitted = st.form_submit_button("提交人工反馈", type="primary")
    if submitted:
        try:
            add_feedback(
                point_text=point_text,
                helpful=helpful_label == "有用",
                correction=correction,
                target_key=f"{group_label}｜{MOCK_TODAY.isoformat()}",
            )
            st.session_state["feedback_flash"] = "人工反馈已写入 SQLite，可在下方记录中追溯。"
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if st.session_state.get("feedback_flash"):
        st.success(st.session_state.pop("feedback_flash"))

    st.markdown(f"**反馈记录 · 最近 {len(records)} 条**")
    if not records:
        st.info("还没有人工反馈。提交第一条后，这里会出现可追溯的记录。")
        return
    for idx, row in enumerate(records, start=1):
        helpful = bool(row["helpful"])
        badge = '<span class="badge badge-done">有用</span>' if helpful else '<span class="badge badge-watch">无用</span>'
        st.html(
            f"""
            <div class="feedback-item">
              <div class="feedback-head"><strong>记录 #{row['id']} · {esc(row['target_key'])}</strong><span>{badge}&nbsp; <span class="source-meta">{esc(row['created_at'])}</span></span></div>
              <div class="feedback-point"><strong>评价要点：</strong>{esc(row['point_text'])}</div>
              <div class="feedback-correction"><strong>修正意见：</strong>{esc(row['correction'])}</div>
            </div>
            """,
        )


def render() -> None:
    render_page_header(
        "效果评估",
        "把“看起来能用”变成可量化证据：用固定评测集检查 RAG 和资讯提取，再把人工反馈沉淀为下一轮优化的输入。",
        "EVALUATION · FEEDBACK · ITERATION",
    )
    _render_kb_evaluation()
    _render_news_evaluation()
    _render_feedback()
    render_footer("效果评估")
