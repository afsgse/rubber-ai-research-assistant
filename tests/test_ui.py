"""Streamlit 页面与关键交互的自动化验收测试（AppTest，不需要浏览器）。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


TEST_DB = Path(tempfile.gettempdir()) / "rubber_ai_research_uitest.db"
os.environ["RUBBER_DB_PATH"] = str(TEST_DB)
os.environ.pop("LLM_API_KEY", None)
os.environ.pop("OPENAI_API_KEY", None)

from streamlit.testing.v1 import AppTest  # noqa: E402

from config import PAGE_NAMES  # noqa: E402
from db import get_feedback, get_prompt_versions, reset_database  # noqa: E402


APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def html_text(at: AppTest) -> str:
    return "\n".join(item.proto.body for item in at.html)


def ui_text(at: AppTest) -> str:
    """把自定义 HTML 与 Streamlit 原生文本组件拼在一起，便于断言界面文案。"""
    parts = [html_text(at)]
    for collection in ("markdown", "caption", "success", "info", "warning", "error"):
        parts.extend(str(item.value) for item in getattr(at, collection))
    return "\n".join(parts)


def main_radio(at: AppTest):
    return next(item for item in at.radio if item.options == PAGE_NAMES)


class StreamlitUiTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_database()
        self.at = AppTest.from_file(APP_PATH, default_timeout=30).run()

    def assert_clean(self) -> None:
        self.assertEqual(len(self.at.exception), 0, [item.message for item in self.at.exception])

    def go(self, page_name: str) -> None:
        main_radio(self.at).set_value(page_name).run()
        self.assert_clean()
        self.assertIn(page_name, html_text(self.at))

    def find_button(self, label: str):
        for button in self.at.button:
            if button.label == label:
                return button
        raise AssertionError(f"未找到按钮：{label}")

    def test_all_six_pages_render_with_mock_notice(self) -> None:
        for page_name in PAGE_NAMES:
            self.go(page_name)
            self.assertIn("模拟数据", html_text(self.at), f"{page_name} 缺少模拟数据声明")
        self.assertEqual(main_radio(self.at).options, PAGE_NAMES)

    def test_dashboard_has_metrics_and_alerts(self) -> None:
        body = ui_text(self.at)
        for keyword in ("现货价", "期货价", "基差", "港口库存", "轮胎开工率", "基差异常", "库存连续上升", "轮胎开工率下降"):
            self.assertIn(keyword, body)
        self.assertIn("17,441.74", body)

    def test_news_filters_and_daily_summary(self) -> None:
        self.go("资讯提取")
        self.find_button("一键生成今日投研摘要").click().run()
        self.assert_clean()
        body = html_text(self.at)
        self.assertIn("今日模拟投研摘要", body)
        self.assertIn("核心要点", body)
        self.assertIn("待核实事项", body)

        self.at.multiselect[0].select("库存").run()
        self.assert_clean()
        filtered = html_text(self.at)
        cards_only = "\n".join(
            item.proto.body for item in self.at.html if 'class="news-card"' in item.proto.body
        )
        self.assertEqual(cards_only.count('class="news-card"'), 4)
        self.assertIn("上期所天胶仓单", cards_only)
        self.assertNotIn("泰国南部强降雨持续，胶园割胶作业受阻", cards_only)

    def test_knowledge_sample_answer_and_refusal(self) -> None:
        self.go("AI 投研知识库")
        self.find_button("天然橡胶的基差是如何形成的？").click().run()
        self.assert_clean()
        body = html_text(self.at)
        self.assertIn("AI 回答", body)
        self.assertIn("来源片段", body)
        self.assertIn("[资料1]", body)
        self.assertIn("基差是现货价格减去期货价格的差额", body)

        question = next(item for item in self.at.text_input if item.key == "kb_input")
        question.set_value("公司食堂几点开饭？").run()
        self.find_button("检索并回答").click().run()
        self.assert_clean()
        refused = html_text(self.at)
        self.assertIn("资料中没有相关依据", refused)
        self.assertNotIn("class=\"source-card\"", refused)

    def test_workflow_run_confirm_and_prompt_version(self) -> None:
        self.go("Agent 工作流")
        self.find_button("运行完整工作流").click().run()
        self.assert_clean()
        self.assertIn("人工确认关口", ui_text(self.at))
        self.assertIn("待确认", ui_text(self.at))
        self.find_button("确认并归档").click().run()
        self.assert_clean()
        self.assertIn("人工确认已记录", ui_text(self.at))

        text_area = self.at.text_area[0]
        text_area.set_value(text_area.value + "\n测试版本：先列反向证据。")
        note = self.at.text_input[0]
        note.set_value("自动化测试版本")
        self.find_button("保存为新版本").click().run()
        self.assert_clean()
        self.assertEqual(len(get_prompt_versions("资讯影响提取")), 2)
        self.assertIn("已保存为 v2", ui_text(self.at))

    def test_backtest_and_evaluation_feedback(self) -> None:
        self.go("信号核验与回测")
        body = ui_text(self.at)
        for keyword in ("触发原因", "反向证据", "模拟回测，不代表真实收益", "策略胜率", "累计收益", "最大回撤", "交易次数"):
            self.assertIn(keyword, body)

        self.go("效果评估")
        metrics = ui_text(self.at)
        self.assertIn("100.0%", metrics)
        self.assertIn("96.7%", metrics)
        self.assertIn("分类错误列表", metrics)
        self.assertIn("方向判断错误列表", metrics)

        helpful_radio = next(item for item in self.at.radio if item.options == ["有用", "无用"])
        helpful_radio.set_value("无用")
        correction = self.at.text_area[0]
        correction.set_value("应补充库存与开工率交叉验证，并标注来源编号。")
        self.find_button("提交人工反馈").click().run()
        self.assert_clean()
        self.assertEqual(len(get_feedback()), 1)
        self.assertIn("人工反馈已写入 SQLite", ui_text(self.at))


if __name__ == "__main__":
    unittest.main(verbosity=2)
