"""页面 4：Agent 工作流与 Prompt 版本管理。"""

from __future__ import annotations

import streamlit as st

from db import (
    get_prompt_template,
    get_prompt_templates,
    get_prompt_versions,
    save_prompt_version,
)
from llm import get_llm_config, is_llm_configured
from styles import esc, render_section, status_badge
from ui.common import render_footer, render_page_header
from workflow import STEP_NAMES, confirm_latest_run, get_workflow_view, run_agent_workflow


def _pipeline_html(steps: list[dict]) -> str:
    by_order = {int(step["step_order"]): step for step in steps}
    nodes: list[str] = []
    for order, name in enumerate(STEP_NAMES, start=1):
        step = by_order.get(order)
        if step:
            status = step["status"]
            classes = "pipe-node waiting" if status == "待确认" else "pipe-node active"
            meta = f"{status} · {step['duration_ms']} ms" if order < 7 or status != "待确认" else "待确认 · 人工介入"
        else:
            classes = "pipe-node"
            meta = "待运行"
        nodes.append(
            f"""
            <div class="{classes}">
              <div class="pipe-num">{order:02d}</div>
              <div class="pipe-name">{esc(name)}</div>
              <div class="pipe-meta">{esc(meta)}</div>
            </div>
            """
        )
    return f'<div class="pipeline">{"".join(nodes)}</div>'


def _render_steps(steps: list[dict]) -> None:
    for step in steps:
        waiting = step["status"] == "待确认"
        card_cls = "step-card waiting" if waiting else "step-card"
        duration = "等待人工操作" if waiting else f"耗时 {step['duration_ms']} ms"
        st.html(
            f"""
            <div class="{card_cls}">
              <div class="step-head">
                <div><span class="pipe-num" style="display:inline-flex;vertical-align:middle;margin-right:.48rem">{int(step['step_order']):02d}</span><span class="step-name">{esc(step['step_name'])}</span></div>
                <div>{status_badge(step['status'])}&nbsp; <span class="step-duration">{esc(duration)}</span></div>
              </div>
              <div class="step-io-grid">
                <div><div class="io-label">INPUT · 输入</div><div class="io-text">{esc(step['input_text'])}</div></div>
                <div><div class="io-label">OUTPUT · 输出</div><div class="io-text">{esc(step['output_text'])}</div></div>
              </div>
            </div>
            """,
        )


def _render_workflow_section() -> None:
    cfg = get_llm_config()
    llm_text = f"已配置模型 {cfg['model']}" if is_llm_configured() else "未配置 API Key · 本地规则模式"
    with st.container(border=True):
        left, right = st.columns([2.6, 1], vertical_alignment="center")
        with left:
            st.markdown("**端到端工作流编排**")
            st.caption(
                f"行情监控 → 资讯提取 → 数据清洗 → 知识库检索 → 信号生成 → 逻辑核验 → 人工确认；{llm_text}。"
            )
        with right:
            run_clicked = st.button("运行完整工作流", type="primary", width="stretch")
        if st.session_state.get("workflow_flash"):
            st.success(st.session_state.pop("workflow_flash"))
        if run_clicked:
            with st.spinner("正在执行本地工具链与逻辑核验…"):
                result = run_agent_workflow()
            st.session_state["workflow_flash"] = f"工作流 #{result['run_id']} 已完成前六步，等待人工确认。"
            st.rerun()

    view = get_workflow_view()
    run = view["run"]
    steps = view["steps"]
    if not run:
        st.html(_pipeline_html([]))
        st.info("尚未运行。点击“运行完整工作流”后，这里会展示每一步的输入、输出、状态与耗时。")
        return

    render_section(
        f"工作流 #{run['id']} 执行轨迹",
        "前六步由程序自动完成；第七步必须由人工确认，确认后才归档为模拟研究记录",
        "AWAITING HUMAN" if run["status"] == "awaiting_confirmation" else ("COMPLETED" if run["status"] == "completed" else run["status"].upper()),
    )
    st.html(_pipeline_html(steps))

    if run["status"] == "awaiting_confirmation":
        with st.container(border=True):
            st.markdown("**人工确认关口**")
            st.caption("确认前请检查信号方向、反向证据和用途声明；该确认不会向任何外部系统发送数据。")
            note = st.text_input(
                "复核备注（可选）",
                placeholder="例如：已复核基差与库存口径，仅作为模拟研究记录。",
                key=f"confirm_note_{run['id']}",
            )
            col_a, col_b = st.columns([1.2, 4])
            with col_a:
                confirmed = st.button("确认并归档", key=f"confirm_run_{run['id']}", width="stretch")
            with col_b:
                st.caption("确认后，第七步状态会由“待确认”变为“完成”。")
            if confirmed:
                confirm_latest_run(run["id"], note)
                st.session_state["workflow_flash"] = "人工确认已记录，工作流归档完成。"
                st.rerun()
    elif run["status"] == "completed":
        st.success(
            f"{run['final_summary']} 人工确认时间：{run['confirmed_at']}；备注：{run['confirmation_note'] or '人工已复核'}。"
        )
    elif run["status"] == "failed":
        st.error(run["final_summary"])

    _render_steps(steps)


def _render_prompt_section() -> None:
    render_section("Prompt 模板与版本记录", "修改后保存会生成新版本并保留全部历史；无 Key 时模板仅用于查看与可选模型调用", "VERSIONED")
    templates = get_prompt_templates()
    names = [item["name"] for item in templates]
    selected = st.selectbox("选择 Prompt 模板", names, key="prompt_template_select")
    template = get_prompt_template(selected)
    if not template:
        return
    version_count = len(get_prompt_versions(selected))
    st.caption(f"{template['description']} · 当前 v{template['current_version']} · 共 {version_count} 个版本 · 最近更新 {template['updated_at']}")

    with st.form(key=f"prompt_form_{selected}_{template['current_version']}", border=True):
        content = st.text_area("Prompt 内容", value=template["content"], height=220)
        note = st.text_input("本次修改说明", placeholder="例如：强调先列反向证据，再给结论")
        submitted = st.form_submit_button("保存为新版本", type="primary")
    if submitted:
        try:
            new_version = save_prompt_version(selected, content, note)
            st.session_state["prompt_flash"] = f"“{selected}”已保存为 v{new_version}，历史版本已保留。"
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if st.session_state.get("prompt_flash"):
        st.success(st.session_state.pop("prompt_flash"))

    versions = get_prompt_versions(selected)
    st.markdown(f"**版本记录 · {len(versions)} 个**")
    for idx, item in enumerate(versions):
        with st.expander(
            f"v{item['version']} · {item['change_note']} · {item['created_at']}",
            expanded=(idx == 0),
        ):
            st.code(item["content"], language="text")


def render() -> None:
    render_page_header(
        "Agent 工作流",
        "用可观察、可审计的步骤串联投研任务：每一步都有输入、输出、状态和耗时，最后一公里交给人工确认。",
        "AGENT ORCHESTRATION · HUMAN IN THE LOOP",
    )
    _render_workflow_section()
    _render_prompt_section()
    render_footer("Agent 工作流")
