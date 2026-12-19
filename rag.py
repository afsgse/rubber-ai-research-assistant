"""本地检索增强问答（RAG）。

流程：问题规范化 → 字符二元组/领域词 BM25 检索 → 阈值判断 → 抽取式回答 → 来源片段。
检索不到足够证据时固定拒答，不调用模型“自由发挥”。
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from llm import chat_completion, is_llm_configured


REFUSAL_TEXT = "资料中没有相关依据，无法据此回答。"

# 预测、实时行情、个股等请求超出静态知识库边界，先做范围门控。
OUT_OF_SCOPE_PATTERN = re.compile(
    r"明天|下周|今日.*(?:最新|收盘|价格|行情)|今天.*(?:最新|收盘|价格|行情)|"
    r"最新.*(?:收盘价|价格|行情)|实时行情|预测|一定会涨|会不会涨|会涨吗|会跌吗|"
    r"股价|某家上市公司|买入|卖出建议|目标价|止损位"
)

DOMAIN_TERMS = [
    "天然橡胶", "基差", "现货", "期货", "套期保值", "期现结合", "卖出套保", "买入套保",
    "供给", "需求", "割胶", "开割率", "强降雨", "降雨", "轮胎", "开工率", "全钢胎", "半钢胎",
    "成品库存", "原料库存", "港口库存", "仓单", "库存拐点", "均值回归", "交割", "传导",
    "价格波动", "风险", "敞口限额", "止损", "套保比例", "投机", "合同履约", "交货",
    "信用", "账期", "应收账款", "仓储", "货权", "仓单真实性", "流程", "计算", "走强",
]

STOP_BIGRAMS = {
    "如何", "什么", "哪些", "怎么", "为何", "为什么", "应该", "是否", "可以", "需要",
    "意味着", "意味", "味着", "进行", "判断", "关注", "时候", "怎样", "有哪", "哪些",
    "一定", "马上", "立即", "会对", "对胶", "胶价", "么意", "么是", "是如", "如何",
}


def _normalize(text: str) -> str:
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", text.lower())


def _bigrams(text: str) -> list[str]:
    normalized = _normalize(text)
    return [normalized[i : i + 2] for i in range(len(normalized) - 1) if normalized[i : i + 2] not in STOP_BIGRAMS]


def _query_terms(query: str) -> dict[str, float]:
    """领域词为主、字符二元组为辅；“天然橡胶”等泛词只保留很低权重。

    若连续二字片段已被“基差”“套期保值”等领域词覆盖，则不再重复计分，
    避免泛词命中数量压过真正的问题主题。
    """
    weights: dict[str, float] = {}
    normalized_query = _normalize(query)
    matched_spans: list[tuple[int, int]] = []
    broad_terms = {"天然橡胶", "橡胶", "价格"}
    for term in DOMAIN_TERMS:
        normalized_term = _normalize(term)
        start = normalized_query.find(normalized_term)
        if start >= 0:
            weights[term] = 0.45 if term in broad_terms else 3.0
            if term not in broad_terms:
                matched_spans.append((start, start + len(normalized_term)))

    for term in _bigrams(query):
        if term in weights:
            continue
        start = normalized_query.find(term)
        covered = start >= 0 and any(left <= start and start + len(term) <= right for left, right in matched_spans)
        if not covered:
            weights[term] = max(weights.get(term, 0), 0.55)
    return weights


def _document_tokens(doc: dict[str, Any]) -> list[str]:
    combined = f"{doc['title']} {doc['category']} {doc['content']}"
    tokens = _bigrams(combined)
    normalized = _normalize(combined)
    tokens.extend(term for term in DOMAIN_TERMS if _normalize(term) in normalized)
    return tokens


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[。！？；])", text) if part.strip()]


def retrieve_documents(
    query: str,
    documents: list[dict[str, Any]] | None = None,
    *,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """返回按相关性排序的来源片段；没有足够证据时返回空列表。"""
    if documents is None:
        from db import get_kb_documents

        documents = get_kb_documents()
    if not query.strip() or not documents or OUT_OF_SCOPE_PATTERN.search(query):
        return []

    query_weights = _query_terms(query)
    if not query_weights:
        return []
    doc_tokens = [_document_tokens(doc) for doc in documents]
    doc_term_counts = [Counter(tokens) for tokens in doc_tokens]
    n_docs = len(documents)
    df: Counter[str] = Counter()
    for counts in doc_term_counts:
        for term in counts:
            df[term] += 1

    scored: list[dict[str, Any]] = []
    for doc, counts in zip(documents, doc_term_counts):
        raw_score = 0.0
        matched_weight = 0.0
        matched_terms: list[str] = []
        for term, weight in query_weights.items():
            frequency = counts.get(term, 0)
            if frequency <= 0:
                continue
            idf = math.log((n_docs + 1) / (df[term] + 0.5)) + 1
            raw_score += weight * idf * (1 + math.log(frequency))
            matched_weight += weight
            matched_terms.append(term)

        title_norm = _normalize(doc["title"])
        category_norm = _normalize(doc["category"])
        title_bonus = sum(min(weight, 2.0) for term, weight in query_weights.items() if len(term) >= 2 and term in title_norm)
        category_bonus = sum(min(weight * 0.65, 1.4) for term, weight in query_weights.items() if len(term) >= 2 and term in category_norm)
        total_weight = sum(query_weights.values())
        coverage = matched_weight / total_weight if total_weight else 0.0
        score = raw_score + title_bonus + category_bonus

        scored.append(
            {
                **doc,
                "score": round(score, 4),
                "coverage": round(coverage, 4),
                "matched_terms": matched_terms,
                "_query_weights": query_weights,
            }
        )

    scored.sort(key=lambda item: (item["score"], item["coverage"]), reverse=True)
    top_score = scored[0]["score"] if scored else 0.0
    selected: list[dict[str, Any]] = []
    for rank, item in enumerate(scored[:top_k], start=1):
        # 绝对阈值 + 覆盖率约束，防止只因“天然橡胶”等泛词命中而误答。
        if item["score"] < 5.0 or item["coverage"] < 0.16:
            continue
        if rank > 1 and item["score"] < top_score * 0.72:
            continue
        selected.append(item)
    return selected


def _sentence_score(sentence: str, query: str, weights: dict[str, float]) -> float:
    normalized_sentence = _normalize(sentence)
    sentence_bigrams = set(_bigrams(sentence))
    score = 0.0
    for term, weight in weights.items():
        if term in normalized_sentence or term in sentence_bigrams:
            score += weight
    # 对明确问到的领域词增加少量奖励。
    for term in DOMAIN_TERMS:
        if _normalize(term) in _normalize(query) and _normalize(term) in normalized_sentence:
            score += 0.8
    return score


def _best_fragments(doc: dict[str, Any], query: str, limit: int = 2) -> list[str]:
    weights = _query_terms(query)
    sentences = _split_sentences(doc["content"])
    ranked = sorted(
        enumerate(sentences),
        key=lambda pair: (_sentence_score(pair[1], query, weights), -pair[0]),
        reverse=True,
    )
    chosen_indices = sorted(index for index, _ in ranked[:limit])
    return [sentences[index] for index in chosen_indices]


def answer_question_rule(query: str, documents: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """完全离线的抽取式 RAG；每个结论句都直接来自来源片段。"""
    sources = retrieve_documents(query, documents=documents, top_k=3)
    if not sources:
        return {
            "answer": REFUSAL_TEXT,
            "sources": [],
            "method": "本地检索（证据不足）",
            "confidence": 0.0,
        }

    answer_lines: list[str] = []
    output_sources: list[dict[str, Any]] = []
    total_score = sum(item["score"] for item in sources)
    for idx, source in enumerate(sources, start=1):
        # 同一资料内保留 3 个最相关句子，避免只取前两句而漏掉条件或例外说明。
        fragments = _best_fragments(source, query, limit=3)
        if not fragments:
            continue
        output_sources.append(
            {
                "ref": f"资料{idx}",
                "doc_key": source["doc_key"],
                "title": source["title"],
                "category": source["category"],
                "source_name": source["source_name"],
                "score": source["score"],
                "coverage": source["coverage"],
                "snippet": "".join(fragments),
            }
        )
        answer_lines.append(f"{''.join(fragments)} [资料{idx}]")

    if not answer_lines:
        return {
            "answer": REFUSAL_TEXT,
            "sources": [],
            "method": "本地检索（证据不足）",
            "confidence": 0.0,
        }
    # 把分数最高的来源放在前面，置信度只用于界面解释，不代表投资含义。
    confidence = min(0.99, sources[0]["coverage"] * 0.65 + min(sources[0]["score"] / 30, 0.34))
    return {
        "answer": "\n".join(answer_lines),
        "sources": output_sources,
        "method": "本地检索 + 抽取式回答",
        "confidence": round(confidence, 3),
        "score_total": round(total_score, 2),
    }


def answer_question(
    query: str,
    documents: list[dict[str, Any]] | None = None,
    *,
    use_llm: bool = True,
    prompt_template: str | None = None,
) -> dict[str, Any]:
    """先检索，再回答；无 Key 或调用失败时使用本地抽取式回答。"""
    rule_result = answer_question_rule(query, documents=documents)
    if not rule_result["sources"]:
        return rule_result
    if not use_llm or not is_llm_configured():
        return rule_result

    context = "\n\n".join(
        f"[资料{i}]《{src['title']}》\n{src['snippet']}"
        for i, src in enumerate(rule_result["sources"], start=1)
    )
    system_prompt = prompt_template or (
        "你是天然橡胶投研知识库助手。只能依据给定来源片段回答；证据不足时只回答"
        "“资料中没有相关依据”。回答后用 [资料1] 等标注引用，不得编造。"
    )
    result = chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"来源片段：\n{context}\n\n问题：{query}"},
        ]
    )
    if not result.ok or not result.content.strip():
        rule_result["fallback_reason"] = result.error or "模型返回空内容"
        return rule_result
    return {
        **rule_result,
        "answer": result.content.strip(),
        "method": f"本地检索 + LLM 生成（{result.model}）",
    }
