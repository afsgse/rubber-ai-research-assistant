"""页面主题与可复用 HTML 呈现组件。

界面约束：白底深色字、青绿色主色、无渐变、无动画，保证投研工具的克制与专业。
"""

from __future__ import annotations

import html
from typing import Any

import streamlit as st


GLOBAL_CSS = """
<style>
:root {
    --ink: #17212b;
    --muted: #5f6f7d;
    --line: #dde6ea;
    --paper: #ffffff;
    --soft: #f4f7f8;
    --teal: #0f766e;
    --teal-dark: #0b5d57;
    --navy: #17324d;
    --amber: #b45309;
    --red: #b42318;
    --green: #087443;
    --blue: #0369a1;
}
html, body, [class*="css"] {
    font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans SC", "Segoe UI", sans-serif;
}
.stApp {
    background: #ffffff;
    color: var(--ink);
}
[data-testid="stHeader"] {
    background: transparent;
}
[data-testid="stSidebar"] {
    background: #f4f7f8;
    border-right: 1px solid var(--line);
    width: 292px !important;
}
[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.35rem;
}
[data-testid="stSidebar"] [role="radiogroup"] {
    gap: 0.36rem;
}
[data-testid="stSidebar"] [role="radiogroup"] > label {
    padding: 0.62rem 0.72rem;
    border: 1px solid transparent;
    border-radius: 9px;
    transition: none !important;
}
[data-testid="stSidebar"] [role="radiogroup"] > label:hover {
    background: #e9f0f1;
}
[data-testid="stSidebar"] [role="radiogroup"] > label:has(input:checked) {
    background: #e2f1ef;
    border-color: #b7d8d4;
}
[data-testid="stSidebar"] [role="radiogroup"] > label:has(input:checked) p {
    color: #0b5d57 !important;
    font-weight: 700;
}
div[data-testid="stRadio"] p {
    font-size: 0.95rem;
}
.block-container {
    max-width: 1480px;
    padding-top: 3.25rem;
    padding-bottom: 3.5rem;
}
h1, h2, h3, h4 {
    color: var(--ink) !important;
    letter-spacing: -0.02em;
}
p, label, .stMarkdown {
    color: var(--ink);
}
.sidebar-brand {
    padding: 0 0.25rem 0.9rem;
    border-bottom: 1px solid var(--line);
    margin-bottom: 0.9rem;
}
.brand-mark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: #0f766e;
    color: #fff;
    font-weight: 800;
    letter-spacing: 0.04em;
    margin-right: 0.55rem;
}
.brand-name {
    font-weight: 800;
    font-size: 1.02rem;
    color: #17212b;
}
.brand-sub {
    color: #667784;
    font-size: 0.76rem;
    margin-top: 0.1rem;
}
.sidebar-note {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 10px;
    padding: 0.82rem 0.88rem;
    margin-top: 1rem;
    font-size: 0.78rem;
    line-height: 1.6;
    color: #52626f;
}
.sidebar-note strong { color: #17324d; }
.mock-banner {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    padding: 0.62rem 0.82rem;
    background: #fff8e7;
    border: 1px solid #efd291;
    color: #6c4a12;
    border-radius: 9px;
    font-size: 0.84rem;
    font-weight: 600;
    margin-bottom: 1.05rem;
}
.mock-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #d89b17;
    flex: 0 0 auto;
}
.page-kicker {
    color: #0f766e;
    font-weight: 800;
    letter-spacing: 0.11em;
    font-size: 0.74rem;
    text-transform: uppercase;
    margin-bottom: 0.25rem;
}
.page-title {
    color: #17212b;
    font-weight: 800;
    font-size: 2rem;
    line-height: 1.2;
    margin: 0;
    letter-spacing: -0.03em;
}
.page-subtitle {
    color: #5f6f7d;
    font-size: 0.94rem;
    line-height: 1.7;
    margin-top: 0.45rem;
    max-width: 920px;
}
.page-head {
    margin-bottom: 1.15rem;
}
.section-head {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 1rem;
    margin: 1.15rem 0 0.72rem;
}
.section-title {
    font-weight: 800;
    font-size: 1.18rem;
    color: #17212b;
    margin: 0;
}
.section-desc {
    color: #6a7985;
    font-size: 0.82rem;
    margin-top: 0.18rem;
}
.section-tag {
    color: #0f766e;
    background: #e9f5f3;
    border: 1px solid #c5e4df;
    padding: 0.22rem 0.52rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    white-space: nowrap;
}
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 0.8rem;
    margin: 0.9rem 0 1.15rem;
}
.kpi-card {
    background: #ffffff;
    border: 1px solid #dce6ea;
    border-top: 3px solid var(--accent, #0f766e);
    border-radius: 13px;
    padding: 1rem 1.02rem 0.92rem;
    box-shadow: 0 3px 12px rgba(23, 50, 77, 0.045);
    min-height: 138px;
}
.kpi-label {
    color: #687885;
    font-size: 0.8rem;
    font-weight: 700;
    letter-spacing: 0.02em;
}
.kpi-value {
    color: #17212b;
    font-size: 1.58rem;
    font-weight: 800;
    line-height: 1.25;
    margin-top: 0.34rem;
    letter-spacing: -0.03em;
    white-space: nowrap;
}
.kpi-unit {
    color: #72818d;
    font-size: 0.72rem;
    font-weight: 600;
    margin-left: 0.28rem;
}
.kpi-delta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 0.64rem;
    padding-top: 0.55rem;
    border-top: 1px dashed #e1e8ec;
    font-size: 0.75rem;
}
.up { color: #b42318; }
.down { color: #087443; }
.flat { color: #64748b; }
.panel {
    background: #ffffff;
    border: 1px solid #dce6ea;
    border-radius: 14px;
    padding: 1rem;
    box-shadow: 0 3px 14px rgba(23, 50, 77, 0.04);
}
.alert-card {
    border: 1px solid #e7e1d5;
    border-left: 4px solid #d89b17;
    border-radius: 11px;
    padding: 0.92rem 1rem;
    background: #fffdf8;
    margin-bottom: 0.66rem;
}
.alert-card.high { border-left-color: #c2412d; background: #fffaf8; }
.alert-top {
    display: flex;
    align-items: center;
    gap: 0.48rem;
    justify-content: space-between;
}
.alert-title { font-weight: 800; color: #25313c; }
.alert-value { font-weight: 800; color: #17324d; font-variant-numeric: tabular-nums; }
.alert-reason { font-size: 0.83rem; color: #52626f; line-height: 1.65; margin-top: 0.34rem; }
.alert-action { font-size: 0.8rem; color: #77510d; line-height: 1.6; margin-top: 0.32rem; }
.badge {
    display: inline-flex;
    align-items: center;
    border-radius: 999px;
    padding: 0.18rem 0.53rem;
    font-size: 0.72rem;
    font-weight: 800;
    line-height: 1.35;
    white-space: nowrap;
}
.badge-bull { color: #b42318; background: #fdecea; border: 1px solid #f5c6bf; }
.badge-bear { color: #087443; background: #e8f6ee; border: 1px solid #b9e0ca; }
.badge-neutral { color: #52606d; background: #eef2f5; border: 1px solid #d6dfe6; }
.badge-high { color: #991b1b; background: #feeceb; border: 1px solid #fac5c0; }
.badge-mid { color: #8a5108; background: #fff3dc; border: 1px solid #f1d7a1; }
.badge-low { color: #456172; background: #edf4f7; border: 1px solid #cddfe7; }
.badge-done { color: #087443; background: #e8f6ee; border: 1px solid #b9e0ca; }
.badge-watch { color: #8a5108; background: #fff3dc; border: 1px solid #f1d7a1; }
.badge-wait { color: #8b3a13; background: #fff0e6; border: 1px solid #f3c7a5; }
.news-card {
    background: #ffffff;
    border: 1px solid #dce6ea;
    border-radius: 13px;
    padding: 1rem 1.05rem;
    margin-bottom: 0.78rem;
}
.news-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.42rem;
    color: #6a7985;
    font-size: 0.76rem;
}
.chip {
    display: inline-block;
    padding: 0.15rem 0.48rem;
    border-radius: 6px;
    background: #f0f4f5;
    color: #415463;
    font-size: 0.72rem;
    font-weight: 700;
}
.news-title {
    color: #17212b;
    font-weight: 800;
    font-size: 1.03rem;
    margin: 0.46rem 0 0.3rem;
    line-height: 1.45;
}
.news-body {
    color: #536370;
    font-size: 0.84rem;
    line-height: 1.72;
}
.extract-box {
    margin-top: 0.76rem;
    padding: 0.76rem 0.84rem;
    background: #f7fafb;
    border: 1px solid #e1eaed;
    border-radius: 9px;
}
.extract-summary { color: #293844; font-size: 0.83rem; line-height: 1.65; }
.extract-vars { margin-top: 0.46rem; display: flex; gap: 0.35rem; flex-wrap: wrap; align-items: center; }
.var-chip {
    background: #e8f4f2;
    color: #0b5d57;
    border: 1px solid #c4e1dd;
    font-size: 0.7rem;
    font-weight: 700;
    padding: 0.12rem 0.44rem;
    border-radius: 999px;
}
.summary-box {
    background: #f7fafb;
    border: 1px solid #d7e4e8;
    border-radius: 14px;
    padding: 1.08rem 1.15rem;
    margin-top: 0.84rem;
}
.summary-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    margin-bottom: 0.68rem;
}
.summary-title { font-size: 1.05rem; font-weight: 800; }
.summary-list { margin: 0.42rem 0 0; padding-left: 1.12rem; }
.summary-list li { font-size: 0.88rem; color: #33434f; line-height: 1.75; margin-bottom: 0.22rem; }
.subhead { font-size: 0.82rem; font-weight: 800; color: #17324d; margin-bottom: 0.2rem; }
.answer-box {
    background: #f2faf8;
    border: 1px solid #bfe0da;
    border-radius: 13px;
    padding: 1rem 1.1rem;
}
.answer-label { color: #0b5d57; font-weight: 800; font-size: 0.77rem; letter-spacing: 0.08em; margin-bottom: 0.36rem; }
.answer-text { color: #1e3037; font-size: 0.92rem; line-height: 1.85; white-space: pre-wrap; }
.source-card {
    background: #fff;
    border: 1px solid #dce6ea;
    border-left: 3px solid #0f766e;
    border-radius: 10px;
    padding: 0.82rem 0.92rem;
    margin-top: 0.58rem;
}
.source-head { display: flex; justify-content: space-between; gap: 0.7rem; font-size: 0.82rem; font-weight: 800; color: #17324d; }
.source-meta { font-size: 0.72rem; color: #6b7b87; margin-top: 0.16rem; }
.source-snippet { margin-top: 0.44rem; font-size: 0.81rem; color: #455563; line-height: 1.72; }
.pipeline {
    display: grid;
    grid-template-columns: repeat(7, minmax(112px, 1fr));
    gap: 0.46rem;
    overflow-x: auto;
    padding: 0.9rem 0.86rem 0.9rem;
    background: #f7fafb;
    border: 1px solid #dce6ea;
    border-radius: 13px;
    margin-bottom: 1rem;
}
.pipe-node {
    position: relative;
    background: #ffffff;
    border: 1px solid #dbe6e9;
    border-radius: 10px;
    padding: 0.68rem 0.56rem;
    min-width: 112px;
}
.pipe-node.active { border-color: #76b9b1; box-shadow: inset 0 0 0 1px #76b9b1; }
.pipe-node.waiting { border-color: #edc995; background: #fffaf2; }
.pipe-num {
    width: 24px;
    height: 24px;
    border-radius: 7px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #17324d;
    color: #ffffff;
    font-size: 0.72rem;
    font-weight: 800;
    margin-bottom: 0.43rem;
}
.pipe-node.waiting .pipe-num { background: #b45309; }
.pipe-name { font-weight: 800; font-size: 0.84rem; color: #21313d; }
.pipe-meta { color: #6a7985; font-size: 0.68rem; margin-top: 0.24rem; }
.step-card {
    background: #fff;
    border: 1px solid #dce6ea;
    border-radius: 12px;
    padding: 0.95rem 1rem;
    margin-bottom: 0.68rem;
}
.step-card.waiting { background: #fffaf2; border-color: #edd2a8; }
.step-head { display: flex; justify-content: space-between; align-items: center; gap: 0.7rem; }
.step-name { font-weight: 800; font-size: 0.98rem; color: #17212b; }
.step-duration { color: #6a7985; font-size: 0.74rem; font-variant-numeric: tabular-nums; }
.step-io-grid { display: grid; grid-template-columns: 1fr 1.7fr; gap: 0.78rem; margin-top: 0.7rem; }
.io-label { color: #7a8994; font-weight: 800; font-size: 0.69rem; letter-spacing: 0.06em; margin-bottom: 0.16rem; }
.io-text { color: #394a57; font-size: 0.81rem; line-height: 1.68; }
.signal-hero {
    background: #ffffff;
    border: 1px solid #dce6ea;
    border-radius: 14px;
    padding: 1.15rem 1.2rem;
    box-shadow: 0 3px 14px rgba(23,50,77,.04);
}
.signal-top { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.signal-name { font-size: 1.55rem; font-weight: 800; }
.signal-score { font-size: 0.84rem; color: #687885; text-align: right; }
.signal-score strong { display: block; color: #17212b; font-size: 1.28rem; margin-top: 0.15rem; }
.evidence-box { margin-top: 0.88rem; padding-top: 0.82rem; border-top: 1px solid #e4ebee; }
.evidence-title { font-size: 0.78rem; font-weight: 800; margin-bottom: 0.28rem; }
.evidence-title.good { color: #0b5d57; }
.evidence-title.warn { color: #9a5208; }
.evidence-list { padding-left: 1.1rem; margin: 0; }
.evidence-list li { font-size: 0.83rem; line-height: 1.72; color: #43535f; margin-bottom: 0.16rem; }
.feedback-item {
    border: 1px solid #dce6ea;
    border-radius: 10px;
    padding: 0.74rem 0.82rem;
    margin-bottom: 0.52rem;
    background: #fff;
}
.feedback-head { display: flex; justify-content: space-between; gap: 0.6rem; align-items: center; }
.feedback-point { font-size: 0.8rem; color: #41525f; line-height: 1.55; margin-top: 0.28rem; }
.feedback-correction { font-size: 0.8rem; color: #0b5d57; line-height: 1.55; margin-top: 0.24rem; }
.footer-note {
    margin-top: 2.3rem;
    padding-top: 0.9rem;
    border-top: 1px solid #e1e8ec;
    color: #798894;
    font-size: 0.75rem;
    display: flex;
    justify-content: space-between;
    gap: 1rem;
    flex-wrap: wrap;
}
.stButton > button, .stDownloadButton > button {
    border-radius: 9px;
    font-weight: 700;
    border-color: #b9cbd2;
    transition: none !important;
}
.stButton > button[kind="primary"] {
    background: #0f766e;
    border-color: #0f766e;
    color: #ffffff;
}
.stButton > button[kind="primary"] p,
.stButton > button[kind="primary"] span,
[data-testid="stBaseButton-primary"] p,
[data-testid="stBaseButton-primary"] span,
[data-testid="stBaseButton-primaryFormSubmit"] p,
[data-testid="stBaseButton-primaryFormSubmit"] span {
    color: #ffffff !important;
}
.stFormSubmitButton > button {
    background: #0f766e !important;
    border-color: #0f766e !important;
    border-radius: 9px;
    font-weight: 700;
}
.stFormSubmitButton > button:hover {
    background: #0b5d57 !important;
    border-color: #0b5d57 !important;
}
.stButton > button[kind="primary"]:hover {
    background: #0b5d57;
    border-color: #0b5d57;
}
.stTextInput input, .stTextArea textarea, [data-baseweb="select"] > div {
    border-radius: 8px !important;
}
[data-testid="stExpander"] {
    border-radius: 10px;
    border-color: #dce6ea;
}
@media (max-width: 1100px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .step-io-grid { grid-template-columns: 1fr; }
}
</style>
"""


def inject_css() -> None:
    st.html(GLOBAL_CSS)


def esc(value: Any) -> str:
    return html.escape(str(value))


def direction_badge(direction: str) -> str:
    cls = {"利多": "badge-bull", "利空": "badge-bear", "偏多": "badge-bull", "偏空": "badge-bear"}.get(
        direction, "badge-neutral"
    )
    return f'<span class="badge {cls}">{esc(direction)}</span>'


def intensity_badge(intensity: str) -> str:
    cls = {"高": "badge-high", "中": "badge-mid", "低": "badge-low"}.get(intensity, "badge-low")
    return f'<span class="badge {cls}">强度 {esc(intensity)}</span>'


def status_badge(status: str) -> str:
    cls = {"完成": "badge-done", "需关注": "badge-watch", "待确认": "badge-wait"}.get(status, "badge-neutral")
    return f'<span class="badge {cls}">{esc(status)}</span>'


def render_section(title: str, desc: str = "", tag: str = "") -> None:
    tag_html = f'<span class="section-tag">{esc(tag)}</span>' if tag else ""
    st.html(
        f"""
        <div class="section-head">
          <div><div class="section-title">{esc(title)}</div><div class="section-desc">{esc(desc)}</div></div>
          {tag_html}
        </div>
        """,
    )

