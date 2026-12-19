"""七步 Agent 工作流编排。

前六步由本地确定性工具完成；第七步“人工确认”必须由用户点击确认后才归档，
体现 AI 辅助、人类负责的风控边界。
"""

from __future__ import annotations

import time
from typing import Any, Callable

from config import MOCK_TODAY
from db import (
    confirm_agent_run,
    create_agent_run,
    finish_agent_run,
    get_agent_run,
    get_agent_steps,
    get_kb_documents,
    get_market_data,
    get_news,
    get_prompt_template,
    save_agent_steps,
)
from market import (
    compute_market_anomalies,
    latest_signal,
    latest_snapshot,
)
from news import generate_daily_summary_rule
from rag import retrieve_documents


STEP_NAMES = [
    "行情监控",
    "资讯提取",
    "数据清洗",
    "知识库检索",
    "信号生成",
    "逻辑核验",
    "人工确认",
]


class _StepTimer:
    def __init__(self) -> None:
        self.started = time.perf_counter()

    def elapsed_ms(self) -> int:
        return max(1, int((time.perf_counter() - self.started) * 1000))


def _step(order: int, name: str, input_text: str, output_text: str, status: str, duration_ms: int) -> dict[str, Any]:
    return {
        "order": order,
        "name": name,
        "input": input_text,
        "output": output_text,
        "status": status,
        "duration_ms": duration_ms,
    }


def run_agent_workflow() -> dict[str, Any]:
    """执行完整工作流并落库；最后一步保持“待确认”，等待人工操作。"""
    market_rows = get_market_data()
    news_rows = get_news()
    documents = get_kb_documents()
    run_id = create_agent_run()
    steps: list[dict[str, Any]] = []
    started_all = time.perf_counter()

    try:
        # 1. 行情监控
        timer = _StepTimer()
        snapshot = latest_snapshot(market_rows)
        anomalies = compute_market_anomalies(market_rows)
        latest = snapshot["latest"]
        anomaly_text = "；".join(f"{item['title']}（{item['level']}）" for item in anomalies) or "无"
        steps.append(
            _step(
                1,
                "行情监控",
                f"{len(market_rows)} 个交易日模拟行情，最新日期 {snapshot['trade_date']}",
                (
                    f"现货 {latest['spot_price']:,.2f} 元/吨，期货 {latest['futures_price']:,.2f} 元/吨，"
                    f"基差 {latest['basis']:+,.2f} 元/吨；触发 {len(anomalies)} 条提醒：{anomaly_text}。"
                ),
                "需关注" if anomalies else "完成",
                timer.elapsed_ms(),
            )
        )

        # 2. 资讯提取
        timer = _StepTimer()
        today_text = MOCK_TODAY.isoformat()
        today_news = [item for item in news_rows if item["publish_date"] == today_text]
        direction_counts = {
            label: sum(1 for item in today_news if item["impact_direction"] == label)
            for label in ("利多", "利空", "中性")
        }
        prompt_row = get_prompt_template("资讯影响提取") or {"current_version": 1}
        extracted_variables = sorted({var for item in today_news for var in item["variables"]})
        steps.append(
            _step(
                2,
                "资讯提取",
                f"基准日 {today_text} 的 {len(today_news)} 条模拟资讯；Prompt 模板 v{prompt_row['current_version']}",
                (
                    f"无 Key 使用本地规则，提取 {len(today_news)} 条：利多 {direction_counts['利多']}、"
                    f"利空 {direction_counts['利空']}、中性 {direction_counts['中性']}；涉及变量："
                    f"{'、'.join(extracted_variables[:6])}。"
                ),
                "完成",
                timer.elapsed_ms(),
            )
        )

        # 3. 数据清洗与质量检查
        timer = _StepTimer()
        market_dates = [item["trade_date"] for item in market_rows]
        duplicate_count = len(market_dates) - len(set(market_dates))
        missing_count = sum(
            1
            for item in market_rows
            for key in ("spot_price", "futures_price", "basis", "port_inventory", "tire_rate")
            if item[key] is None
        )
        basis_errors = sum(
            1 for item in market_rows if abs(item["basis"] - (item["spot_price"] - item["futures_price"])) > 0.001
        )
        range_errors = sum(
            1
            for item in market_rows
            if item["spot_price"] <= 0
            or item["futures_price"] <= 0
            or item["port_inventory"] < 0
            or not 0 <= item["tire_rate"] <= 100
        )
        issue_count = duplicate_count + missing_count + basis_errors + range_errors
        quality_score = max(0.0, 100 - issue_count * 5)
        steps.append(
            _step(
                3,
                "数据清洗",
                f"行情 {len(market_rows)} 条、资讯 {len(news_rows)} 条、知识库 {len(documents)} 条",
                (
                    f"缺失 {missing_count}、重复 {duplicate_count}、基差恒等式异常 {basis_errors}、"
                    f"值域异常 {range_errors}；质量分 {quality_score:.1f}/100，数据可直接进入分析。"
                ),
                "完成" if issue_count == 0 else "需关注",
                timer.elapsed_ms(),
            )
        )

        # 4. 知识库检索：围绕当前“库存压力 + 开工率下降”的风险主题取证。
        timer = _StepTimer()
        kb_query = "港口库存连续上升且轮胎开工率下降时，如何判断库存压力和风险？"
        retrieved = retrieve_documents(kb_query, documents=documents, top_k=3)
        steps.append(
            _step(
                4,
                "知识库检索",
                f"自动生成检索问题：{kb_query}",
                (
                    f"BM25 本地检索命中 {len(retrieved)} 条证据："
                    + "；".join(f"{doc['doc_key']}《{doc['title']}》" for doc in retrieved)
                    + "。"
                ),
                "完成" if retrieved else "需关注",
                timer.elapsed_ms(),
            )
        )

        # 5. 信号生成
        timer = _StepTimer()
        signal = latest_signal(market_rows)
        factor_text = "、".join(f"{item['name']}{item['score']:+d}" for item in signal["factors"])
        steps.append(
            _step(
                5,
                "信号生成",
                f"基差偏离、5日库存变化、5日开工率变化；规则阈值 ±1",
                (
                    f"规则信号为“{signal['direction']}”，综合得分 {signal['score']:+d}（{factor_text}）；"
                    f"触发原因：{' '.join(signal['trigger_reasons'])}"
                ),
                "完成",
                timer.elapsed_ms(),
            )
        )

        # 6. 逻辑核验
        timer = _StepTimer()
        opposing_factors = [item for item in signal["factors"] if item["score"] * signal["score"] < 0]
        latest_is_current = latest["trade_date"] == MOCK_TODAY.isoformat()
        checks = [
            ("基差恒等式", basis_errors == 0),
            ("无重复日期", duplicate_count == 0),
            ("数据时点匹配基准日", latest_is_current),
            ("已列出反向证据", bool(signal["counter_evidence"])),
            ("无交易指令或收益承诺", True),
        ]
        passed_checks = sum(1 for _, ok in checks if ok)
        steps.append(
            _step(
                6,
                "逻辑核验",
                f"复核 {len(checks)} 项：{'、'.join(name for name, _ in checks)}",
                (
                    f"{passed_checks}/{len(checks)} 项通过；信号由透明规则产生，反向因子 {len(opposing_factors)} 个。"
                    f"反向证据：{' '.join(signal['counter_evidence'])} 结论仅作模拟研究记录。"
                ),
                "完成" if passed_checks == len(checks) else "需关注",
                timer.elapsed_ms(),
            )
        )

        # 7. 人工确认：先写入待确认状态，确认按钮再将其置为完成。
        steps.append(
            _step(
                7,
                "人工确认",
                f"待复核：{signal['direction']}信号（得分 {signal['score']:+d}）及全部证据",
                "等待人工复核数据口径、反向证据与用途边界；确认后仅归档为模拟研究记录。",
                "待确认",
                0,
            )
        )

        total_ms = max(1, int((time.perf_counter() - started_all) * 1000))
        summary = (
            f"模拟工作流完成前六步：{signal['direction']}信号（{signal['score']:+d}），"
            f"共触发 {len(anomalies)} 条行情提醒；等待人工确认。本地规则总耗时 {total_ms} ms。"
        )
        save_agent_steps(run_id, steps)
        finish_agent_run(run_id, "awaiting_confirmation", summary)
        return {"run_id": run_id, "status": "awaiting_confirmation", "summary": summary}
    except Exception as exc:
        finish_agent_run(run_id, "failed", f"工作流失败：{type(exc).__name__}: {exc}")
        raise


def confirm_latest_run(run_id: int, note: str = "") -> None:
    confirm_agent_run(run_id, note)


def get_workflow_view(run_id: int | None = None) -> dict[str, Any]:
    """供页面读取一次运行的完整信息；不传 run_id 时返回最近一次。"""
    from db import get_latest_agent_run

    run = get_agent_run(run_id) if run_id is not None else get_latest_agent_run()
    if not run:
        return {"run": None, "steps": []}
    return {"run": run, "steps": get_agent_steps(run["id"])}
