"""页面 3：AI 投研知识库。"""

from __future__ import annotations

import streamlit as st

from config import SAMPLE_KB_QUESTIONS
from db import get_kb_documents, get_prompt_template
from rag import answer_question
from styles import esc, render_section
from ui.common import render_footer, render_page_header


def _fill_sample(question: str) -> None:
    st.session_state["kb_input"] = question
    st.session_state["kb_auto"] = True


def _render_result(query: str, result: dict) -> None:
    sources = result.get("sources", [])
    if not sources:
        st.html(
            f"""
            <div class="answer-box" style="background:#fffaf2;border-color:#efd291">
              <div class="answer-label" style="color:#8a5108">检索结果 · 证据不足</div>
              <div class="answer-text">{esc(result['answer'])}</div>
              <div class="source-meta" style="margin-top:.55rem">问题：{esc(query)}</div>
            </div>
            """,
        )
        return

    st.html(
        f"""
        <div class="answer-box">
          <div class="answer-label">AI 回答 · {esc(result.get('method', '本地检索'))}</div>
          <div class="answer-text">{esc(result['answer'])}</div>
          <div class="source-meta" style="margin-top:.6rem">检索匹配度 {float(result.get('confidence', 0)) * 100:.0f}% · 仅基于下列来源片段抽取，不含外部事实</div>
        </div>
        """,
    )
    if result.get("fallback_reason"):
        st.caption(f"大模型调用失败，已回退到本地抽取式回答：{result['fallback_reason']}")
    render_section("来源片段", "每一条回答均保留命中的内部资料，可直接核对原文片段", f"{len(sources)} 条证据")
    for source in sources:
        st.html(
            f"""
            <div class="source-card">
              <div class="source-head">
                <span><span class="badge badge-low">[{esc(source['ref'])}]</span>&nbsp; {esc(source['title'])}</span>
                <span class="source-meta">相关度 {float(source['score']):.1f}</span>
              </div>
              <div class="source-meta">{esc(source['category'])} · {esc(source['source_name'])} · {esc(source['doc_key'])}</div>
              <div class="source-snippet">{esc(source['snippet'])}</div>
            </div>
            """,
        )


def render() -> None:
    render_page_header(
        "AI 投研知识库",
        "先检索、再回答：本地 BM25 从 12 条内置资料中找证据，回答逐句引用来源；证据不足时明确回答“资料中没有”。",
        "RAG · EVIDENCE-FIRST RESEARCH",
    )
    documents = get_kb_documents()
    categories = sorted({doc["category"] for doc in documents})
    st.caption(
        f"知识库覆盖 {len(documents)} 条资料 · {' / '.join(categories)} · 当前为离线规则模式，可选配置大模型增强表达"
    )

    render_section("示例问题", "点击任意问题会自动检索并展示回答与证据片段")
    sample_cols = st.columns(3, gap="small")
    for idx, question in enumerate(SAMPLE_KB_QUESTIONS[:3]):
        with sample_cols[idx]:
            st.button(
                question,
                key=f"sample_kb_{idx}",
                width="stretch",
                on_click=_fill_sample,
                args=(question,),
            )
    sample_cols_2 = st.columns([1, 1, 1], gap="small")
    for idx, question in enumerate(SAMPLE_KB_QUESTIONS[3:], start=3):
        with sample_cols_2[idx - 3]:
            st.button(
                question,
                key=f"sample_kb_{idx}",
                width="stretch",
                on_click=_fill_sample,
                args=(question,),
            )

    render_section("向知识库提问", "也可以输入资料范围外的问题，验证系统的拒答边界", "先检索 · 后回答")
    st.session_state.setdefault("kb_input", "")
    input_col, button_col = st.columns([4.2, 1], vertical_alignment="bottom")
    with input_col:
        st.text_input(
            "问题",
            key="kb_input",
            placeholder="例如：基差走强意味着什么？",
            label_visibility="collapsed",
        )
    with button_col:
        ask_clicked = st.button("检索并回答", type="primary", width="stretch", key="kb_ask")

    query = st.session_state.get("kb_input", "").strip()
    auto_run = bool(st.session_state.pop("kb_auto", False))
    if ask_clicked or auto_run:
        if not query:
            st.warning("请先输入问题，或点击上方示例问题。")
        else:
            template = get_prompt_template("知识库问答")
            with st.spinner("正在检索资料并核验证据…"):
                result = answer_question(
                    query,
                    documents=documents,
                    use_llm=True,
                    prompt_template=template["content"] if template else None,
                )
            st.session_state["kb_last_answer"] = {"query": query, "result": result}

    last = st.session_state.get("kb_last_answer")
    if last:
        _render_result(last["query"], last["result"])
    else:
        st.info("等待提问。系统不会在未检索到证据时调用模型或补写常识。")
    render_footer("AI 投研知识库")
