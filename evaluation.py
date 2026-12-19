"""离线效果评估：知识库问答 20 题与资讯提取 30 条。"""

from __future__ import annotations

from typing import Any

from rag import REFUSAL_TEXT, answer_question


def evaluate_kb(
    documents: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    *,
    use_llm: bool = False,
) -> dict[str, Any]:
    """逐题记录来源与判定理由；默认只用确定性本地规则，便于复现。"""
    details: list[dict[str, Any]] = []
    wrong: list[dict[str, Any]] = []
    for item in questions:
        result = answer_question(item["question"], documents=documents, use_llm=use_llm)
        actual_keys = [src["doc_key"] for src in result["sources"]]
        answer = result["answer"]
        if item["should_refuse"]:
            passed = (REFUSAL_TEXT in answer or "资料中没有" in answer) and not result["sources"]
            reason = "按预期拒答" if passed else "无依据问题未拒答"
        else:
            source_hit = any(key in actual_keys for key in item["expected_doc_keys"])
            term_hit = (not item["required_terms"]) or any(term in answer for term in item["required_terms"])
            passed = source_hit and term_hit
            if passed:
                reason = "来源命中且包含关键证据词"
            elif not source_hit:
                reason = f"未检索到期望资料 {item['expected_doc_keys']}"
            else:
                reason = f"来源命中，但回答缺少关键证据词 {item['required_terms']}"
        detail = {
            "question_id": item["question_id"],
            "question": item["question"],
            "passed": passed,
            "reason": reason,
            "expected_doc_keys": item["expected_doc_keys"],
            "actual_doc_keys": actual_keys,
            "answer": answer,
            "should_refuse": bool(item["should_refuse"]),
        }
        details.append(detail)
        if not passed:
            wrong.append(detail)
    total = len(details)
    passed_count = sum(1 for row in details if row["passed"])
    return {
        "total": total,
        "passed": passed_count,
        "pass_rate": passed_count / total if total else 0.0,
        "wrong": wrong,
        "details": details,
    }


def evaluate_news_extraction(news_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """以人工编写的期望标签为金标准，评估分类与方向判断。"""
    total = len(news_rows)
    category_correct = 0
    direction_correct = 0
    category_errors: list[dict[str, Any]] = []
    direction_errors: list[dict[str, Any]] = []
    for row in news_rows:
        ok_category = row["category"] == row["expected_category"]
        ok_direction = row["impact_direction"] == row["expected_direction"]
        category_correct += int(ok_category)
        direction_correct += int(ok_direction)
        if not ok_category:
            category_errors.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "expected": row["expected_category"],
                    "predicted": row["category"],
                }
            )
        if not ok_direction:
            direction_errors.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "expected": row["expected_direction"],
                    "predicted": row["impact_direction"],
                    "body": row["body"],
                }
            )
    return {
        "total": total,
        "category_correct": category_correct,
        "direction_correct": direction_correct,
        "category_accuracy": category_correct / total if total else 0.0,
        "direction_accuracy": direction_correct / total if total else 0.0,
        "category_errors": category_errors,
        "direction_errors": direction_errors,
    }
