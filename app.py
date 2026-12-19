"""大宗商品 AI 投研助手（天然橡胶样例）—— Streamlit 单入口。"""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="大宗商品 AI 投研助手｜天然橡胶",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

from config import ASSET_NAME, MOCK_TODAY, PAGE_NAMES
from db import init_db
from llm import get_llm_config, is_llm_configured
from styles import inject_css
from ui import (
    backtest_page,
    dashboard,
    evaluation_page,
    knowledge,
    news_page,
    workflow_page,
)


def _render_sidebar() -> str:
    with st.sidebar:
        st.html(
            """
            <div class="sidebar-brand">
              <div style="display:flex;align-items:center">
                <div class="brand-mark">NR</div>
                <div>
                  <div class="brand-name">大宗商品 AI 投研</div>
                  <div class="brand-sub">NATURAL RUBBER LAB</div>
                </div>
              </div>
            </div>
            """,
        )
        page = st.radio(
            "页面导航",
            PAGE_NAMES,
            label_visibility="collapsed",
            key="main_navigation",
        )
        cfg = get_llm_config()
        mode = f"可选模型增强：{cfg['model']}" if is_llm_configured() else "本地规则 · 无需 Key"
        st.html(
            f"""
            <div class="sidebar-note">
              <strong>样例品种：</strong>{ASSET_NAME}<br>
              <strong>模拟基准日：</strong>{MOCK_TODAY.isoformat()}<br>
              <strong>运行模式：</strong>{mode}<br><br>
              全套数据均为模拟生成，用于面试演示与工作流验证；不接真实交易，不构成任何投资建议。
            </div>
            """,
        )
    return page


def main() -> None:
    # 首次启动自动建表并灌入模拟数据；后续启动复用已存在的 SQLite 数据。
    init_db()
    inject_css()
    page = _render_sidebar()
    renderers = {
        "投研看板": dashboard.render,
        "资讯提取": news_page.render,
        "AI 投研知识库": knowledge.render,
        "Agent 工作流": workflow_page.render,
        "信号核验与回测": backtest_page.render,
        "效果评估": evaluation_page.render,
    }
    renderers[page]()


if __name__ == "__main__":
    main()
