"""核心业务单元测试：数据一致性、信号回测、RAG、工作流与反馈。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


TEST_DB = Path(tempfile.gettempdir()) / "rubber_ai_research_unittest.db"
os.environ["RUBBER_DB_PATH"] = str(TEST_DB)
os.environ.pop("LLM_API_KEY", None)
os.environ.pop("OPENAI_API_KEY", None)

from config import MOCK_TODAY  # noqa: E402
from db import (  # noqa: E402
    add_feedback,
    confirm_agent_run,
    database_counts,
    get_agent_steps,
    get_eval_questions,
    get_feedback,
    get_kb_documents,
    get_market_data,
    get_news,
    get_prompt_template,
    get_prompt_versions,
    reset_database,
    save_prompt_version,
)
from evaluation import evaluate_kb, evaluate_news_extraction  # noqa: E402
from llm import is_llm_configured  # noqa: E402
from market import (  # noqa: E402
    compute_market_anomalies,
    latest_signal,
    latest_snapshot,
    run_backtest,
)
from news import generate_daily_summary, generate_daily_summary_rule  # noqa: E402
from rag import REFUSAL_TEXT, answer_question, answer_question_rule  # noqa: E402
from workflow import get_workflow_view, run_agent_workflow  # noqa: E402


class CoreBusinessTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_database()

    def test_seed_counts_and_basis_identity(self) -> None:
        counts = database_counts()
        self.assertEqual(counts["market_daily"], 60)
        self.assertEqual(counts["news"], 30)
        self.assertEqual(counts["kb_documents"], 12)
        self.assertEqual(counts["eval_questions"], 20)
        rows = get_market_data()
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows[-1]["trade_date"], MOCK_TODAY.isoformat())
        for row in rows:
            self.assertAlmostEqual(row["basis"], row["spot_price"] - row["futures_price"], places=6)

    def test_dashboard_metrics_anomalies_and_signal(self) -> None:
        rows = get_market_data()
        snapshot = latest_snapshot(rows)
        self.assertEqual(len(snapshot["metrics"]), 5)
        self.assertAlmostEqual(snapshot["latest"]["basis"], 520.0, places=2)
        anomalies = compute_market_anomalies(rows)
        self.assertGreaterEqual(len(anomalies), 3)
        self.assertEqual({item["title"] for item in anomalies}, {"基差异常", "库存连续上升", "轮胎开工率下降"})

        signal = latest_signal(rows)
        self.assertEqual(signal["direction"], "偏空")
        self.assertEqual(signal["score"], -2)
        self.assertTrue(signal["trigger_reasons"])
        self.assertTrue(signal["counter_evidence"])
        self.assertTrue(any("基差" in item for item in signal["counter_evidence"]))

    def test_backtest_outputs_curve_trades_and_metrics(self) -> None:
        backtest = run_backtest(get_market_data())
        metrics = backtest["metrics"]
        self.assertEqual(len(backtest["curve"]), 60)
        self.assertEqual(len(backtest["signals"]), 41)
        self.assertGreaterEqual(metrics["trade_count"], 5)
        self.assertGreater(metrics["win_rate"], 0)
        self.assertLessEqual(metrics["win_rate"], 1)
        self.assertLess(metrics["max_drawdown"], 0)
        self.assertEqual(len(backtest["trades"]), metrics["trade_count"])
        self.assertAlmostEqual(metrics["final_equity"], backtest["curve"][-1]["equity"], places=6)
        # 信号只使用历史窗口：第一天可计算信号时应恰好基于前 20 个交易日。
        self.assertEqual(backtest["signals"][0]["trade_date"], get_market_data()[19]["trade_date"])

    def test_news_extraction_summary_and_evaluation(self) -> None:
        news = get_news()
        today = [row for row in news if row["publish_date"] == MOCK_TODAY.isoformat()]
        self.assertEqual(len(today), 6)
        summary = generate_daily_summary_rule(today)
        self.assertTrue(3 <= len(summary["highlights"]) <= 5)
        for key in ("bullish", "bearish", "verify"):
            self.assertTrue(summary[key])
        eval_result = evaluate_news_extraction(news)
        self.assertGreaterEqual(eval_result["category_accuracy"], 0.9)
        self.assertGreaterEqual(eval_result["direction_accuracy"], 0.9)
        self.assertEqual(eval_result["total"], 30)

    def test_rag_sources_refusal_and_twenty_question_evaluation(self) -> None:
        documents = get_kb_documents()
        result = answer_question_rule("天然橡胶的基差是如何形成的？", documents)
        self.assertTrue(result["sources"])
        self.assertIn("[资料1]", result["answer"])
        self.assertIn("基差", result["answer"])
        for source in result["sources"]:
            self.assertTrue(source["snippet"])
            self.assertTrue(source["title"])

        refusal = answer_question_rule("公司食堂几点开饭？", documents)
        self.assertEqual(refusal["answer"], REFUSAL_TEXT)
        self.assertEqual(refusal["sources"], [])
        future = answer_question_rule("明天天然橡胶期货会涨吗？", documents)
        self.assertEqual(future["sources"], [])

        evaluation = evaluate_kb(documents, get_eval_questions(), use_llm=False)
        self.assertEqual(evaluation["total"], 20)
        self.assertEqual(evaluation["pass_rate"], 1.0)
        self.assertEqual(evaluation["wrong"], [])

    def test_workflow_runs_all_steps_and_requires_human_confirmation(self) -> None:
        result = run_agent_workflow()
        view = get_workflow_view(result["run_id"])
        self.assertEqual(view["run"]["status"], "awaiting_confirmation")
        self.assertEqual(
            [step["step_name"] for step in view["steps"]],
            ["行情监控", "资讯提取", "数据清洗", "知识库检索", "信号生成", "逻辑核验", "人工确认"],
        )
        self.assertEqual(view["steps"][0]["status"], "需关注")
        self.assertEqual(view["steps"][-1]["status"], "待确认")
        self.assertTrue(all(step["output_text"] for step in view["steps"]))
        self.assertTrue(all(step["duration_ms"] >= 0 for step in view["steps"]))

        confirm_agent_run(result["run_id"], "测试确认")
        confirmed = get_workflow_view(result["run_id"])
        self.assertEqual(confirmed["run"]["status"], "completed")
        self.assertEqual(get_agent_steps(result["run_id"])[-1]["status"], "完成")

    def test_prompt_versions_and_feedback_persistence(self) -> None:
        template = get_prompt_template("资讯影响提取")
        self.assertIsNotNone(template)
        new_version = save_prompt_version("资讯影响提取", template["content"] + "\n新增约束", "测试版本")
        self.assertEqual(new_version, 2)
        self.assertEqual(len(get_prompt_versions("资讯影响提取")), 2)
        self.assertIn("新增约束", get_prompt_template("资讯影响提取")["content"])
        with self.assertRaises(ValueError):
            save_prompt_version("资讯影响提取", "", "空内容")

        feedback_id = add_feedback("测试摘要点", False, "补充库存与开工率交叉验证", "核心要点 1")
        self.assertGreater(feedback_id, 0)
        records = get_feedback()
        self.assertEqual(records[0]["helpful"], 0)
        self.assertIn("交叉验证", records[0]["correction"])
        with self.assertRaises(ValueError):
            add_feedback("测试摘要点", True, "", "核心要点 1")

    def test_no_key_rule_fallback(self) -> None:
        self.assertFalse(is_llm_configured())
        today = [row for row in get_news() if row["publish_date"] == MOCK_TODAY.isoformat()]
        result = generate_daily_summary(today, use_llm=True)
        self.assertEqual(result["method"], "本地规则摘要")
        qa = answer_question("基差是如何计算的？", get_kb_documents(), use_llm=True)
        self.assertIn("本地检索", qa["method"])
        self.assertTrue(qa["sources"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
