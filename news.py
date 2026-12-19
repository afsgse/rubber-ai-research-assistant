"""资讯规则提取与今日摘要。

无 API Key 时完全由本地词典、正则和聚合规则实现；配置大模型后可选增强，
但模型输出解析失败时会自动回退，保证演示不中断。
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any

from config import INTENSITY_LABELS, NEWS_CATEGORIES
from llm import chat_completion, is_llm_configured, safe_json_loads


CATEGORY_RULES: dict[str, list[str]] = {
    "产区天气": ["降雨", "暴雨", "强降雨", "降雨带", "天气", "台风", "洪水", "干旱", "气象", "胶园积水"],
    "割胶": ["割胶", "胶农", "开割", "停割", "胶水", "杯胶", "弃割", "收购价", "原料产量", "原料库存"],
    "进口到港": ["到港", "进口", "海关", "报关", "船期", "保税区", "卸货", "入库节奏", "进口胶"],
    "库存": ["库存", "仓单", "去库", "累库", "上期所", "青岛港", "出库", "入库量", "流通现货"],
    "轮胎需求": ["轮胎", "开工率", "半钢胎", "全钢胎", "汽车", "重卡", "配套", "替换", "排产", "成品库存"],
    "宏观": ["利率", "汇率", "美元指数", "美联储", "降息", "政策", "关税", "经济", "通胀", "PMI", "原油", "宏观", "风险偏好"],
}

BULLISH_PHRASES = [
    "强降雨持续", "强降雨", "暴雨", "洪水", "台风", "干旱", "停割", "暂停割胶", "割胶作业受阻",
    "割胶意愿下降", "原料供应预期偏紧", "原料供应偏紧", "供应偏紧", "产量下降", "减产",
    "船期推迟", "到港量不及预期", "不及预期", "到港时间推迟", "供应增量有限",
    "库存下降", "库存回落", "去库速度好于预期", "去库加快", "出库量增加", "仓单注销",
    "开工率环比提升", "开工率上升", "排产回升", "采购意愿改善", "补库", "需求改善",
    "成品库存下降", "降息", "美元指数走弱", "原油价格反弹", "成本支撑增强", "成本上移",
    "风险偏好回暖", "替代需求支撑", "提振", "支撑", "利多", "偏紧", "供应减少", "低于预期",
]

BEARISH_PHRASES = [
    "天气转好", "天气转晴", "割胶作业恢复", "割胶作业逐步恢复", "割胶进度加快", "割胶率回升",
    "开割面积扩大", "开割率回升", "供应量较上周增加", "产量小幅增加", "产量高于去年同期",
    "原料产量小幅增加", "原料供应增加", "供应趋于宽松", "供应宽松", "原料端供应宽松",
    "到港量增加", "到港量环比增加", "集中到港", "入库节奏加快", "入库增加", "库存累积",
    "库存小幅累积", "库存压力", "库存持续累积", "库存升至", "累库", "仓单连续四日上升",
    "仓单持续增加", "去库明显放缓", "去库放缓", "出库速度放缓", "出库速度下降", "出现回升",
    "下调开工率", "开工率下降", "订单走弱", "订单不足", "需求偏弱", "成品库存上升",
    "采购以消化库存为主", "消化自有库存", "收购价下调", "供应增加", "供给压力上升",
    "美元指数走强", "降息预期降温", "风险偏好回落", "压制", "压力增加", "宽松", "利空",
    "出货压力", "偏弱", "减弱", "减少",
]

VARIABLE_KEYWORDS = [
    "全钢胎开工率", "半钢胎开工率", "轮胎开工率", "进口成本", "合成胶成本", "可流通现货",
    "宏观流动性", "美元指数", "人民币汇率", "泰国降雨量", "原料供应", "原料采购", "原料产量",
    "原料库存", "胶农割胶意愿", "割胶作业", "开割率", "开割面积", "原料产量", "原料供应",
    "仓单库存", "港口库存", "青岛港库存", "现货库存", "保税区库存", "库存", "到港量", "进口量",
    "船期", "轮胎需求", "终端需求", "轮胎开工率", "成品库存", "开割率", "原料产量",
    "泰国降雨量", "降雨量", "胶水", "原油价格", "利率", "经济数据", "宏观政策", "供应",
]

UNCERTAIN_PATTERN = re.compile(
    r"可能|预期|预计|待[^。；，]{0,6}确认|尚待|传闻|市场消息|消息人士|计划|或将|有待观察"
)


def _score_phrases(text: str, phrases: list[str]) -> tuple[int, list[str]]:
    hits: list[str] = []
    score = 0
    for phrase in sorted(set(phrases), key=len, reverse=True):
        if phrase in text:
            hits.append(phrase)
            score += 2 if len(phrase) >= 6 else 1
    return score, hits


def _classify_category(text: str) -> str:
    scores: dict[str, int] = {}
    for category, keywords in CATEGORY_RULES.items():
        scores[category] = sum(2 if len(k) >= 3 else 1 for k in keywords if k in text)
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "宏观"


def _extract_direction_and_intensity(text: str) -> tuple[str, str]:
    bull, bull_hits = _score_phrases(text, BULLISH_PHRASES)
    bear, bear_hits = _score_phrases(text, BEARISH_PHRASES)
    if bull == 0 and bear == 0:
        return "中性", "低"

    margin = abs(bull - bear)
    if margin >= 5 or max(bull, bear) >= 9:
        intensity = "高"
    elif margin >= 2 or max(bull, bear) >= 4:
        intensity = "中"
    else:
        intensity = "低"

    if bull > bear:
        return "利多", intensity
    if bear > bull:
        return "利空", intensity
    return "中性", "低"


def _extract_variables(text: str) -> list[str]:
    """按最长关键词优先抽取变量，并去除被更长词包含的重复片段。"""
    found: list[str] = []
    occupied: list[tuple[int, int]] = []
    for keyword in sorted(set(VARIABLE_KEYWORDS), key=len, reverse=True):
        start = text.find(keyword)
        if start < 0:
            continue
        end = start + len(keyword)
        if any(not (end <= left or start >= right) for left, right in occupied):
            continue
        if keyword == "原料产量" and "原料产量" in found:
            continue
        found.append(keyword)
        occupied.append((start, end))
    return found[:5]


def _first_sentence(text: str, limit: int = 72) -> str:
    sentence = re.split(r"[。！？；]", text.strip())[0].strip()
    if len(sentence) > limit:
        return sentence[:limit].rstrip("，、") + "…"
    return sentence + ("。" if sentence and not sentence.endswith("。") else "")


def _row_direction(row: dict[str, Any]) -> str:
    return str(row.get("direction") or row.get("impact_direction") or "中性")


def _row_intensity(row: dict[str, Any]) -> str:
    return str(row.get("intensity") or row.get("impact_intensity") or "低")


def extract_news_rule(title: str, body: str) -> dict[str, Any]:
    """本地规则抽取：先分词打分，再产出结构化字段与可解释摘要。"""
    title_weight = f"{title}。{title}。{body}"
    category = _classify_category(title_weight)
    direction, intensity = _extract_direction_and_intensity(title_weight)
    variables = _extract_variables(f"{title}。{body}")
    if not variables:
        variables = ["橡胶供需"]
    return {
        "category": category,
        "direction": direction,
        "intensity": intensity,
        "variables": variables,
        "summary": _first_sentence(body),
        "method": "本地规则",
    }


def extract_news_optional_llm(
    title: str, body: str, *, prompt_template: str | None = None
) -> dict[str, Any]:
    """可选模型增强；结构不合法或接口失败时自动回退到规则。"""
    fallback = extract_news_rule(title, body)
    if not is_llm_configured():
        return fallback

    system_prompt = prompt_template or (
        "你是天然橡胶投研助理。只依据输入资讯提取信息，输出 JSON，字段为 "
        "category、direction、intensity、variables（数组）、summary。"
    )
    result = chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"标题：{title}\n正文：{body}"},
        ],
        json_mode=True,
    )
    parsed = safe_json_loads(result.content) if result.ok else None
    if not parsed:
        return fallback
    category = parsed.get("category")
    direction = parsed.get("direction")
    intensity = parsed.get("intensity")
    variables = parsed.get("variables")
    summary = parsed.get("summary")
    if (
        category not in NEWS_CATEGORIES
        or direction not in {"利多", "利空", "中性"}
        or intensity not in INTENSITY_LABELS
        or not isinstance(variables, list)
        or not isinstance(summary, str)
    ):
        return fallback
    return {
        "category": category,
        "direction": direction,
        "intensity": intensity,
        "variables": variables[:5],
        "summary": summary[:90],
        "method": f"LLM（{result.model}）",
    }


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[。！？；])", text) if part.strip()]


def _uncertain_points(items: list[dict], limit: int = 3) -> list[str]:
    points: list[str] = []
    for item in items:
        text = f"{item.get('title', '')}。{item.get('body', '')}"
        if UNCERTAIN_PATTERN.search(text):
            matched = next(
                (sentence for sentence in _sentences(item.get("body", "")) if UNCERTAIN_PATTERN.search(sentence)),
                item.get("body", ""),
            )
            points.append(f"{item.get('title', '')}：{_first_sentence(matched, 64)}")
        if len(points) >= limit:
            break
    return points or ["当日资料未标记出需要额外核实的事项。"]


def generate_daily_summary_rule(items: list[dict]) -> dict[str, Any]:
    """按“供给—库存—需求—宏观”聚合，稳定输出 3-5 条要点。"""
    group_rules = [
        ("供给端", {"产区天气", "割胶", "进口到港"}),
        ("库存端", {"库存"}),
        ("需求端", {"轮胎需求"}),
        ("宏观端", {"宏观"}),
    ]
    grouping: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        for group_name, categories in group_rules:
            if item["category"] in categories:
                grouping[group_name].append(item)
                break

    highlights: list[str] = []
    for group_name, _ in group_rules:
        rows = grouping.get(group_name, [])
        if not rows:
            continue
        direction_count = {
            direction: sum(1 for row in rows if _row_direction(row) == direction)
            for direction in ("利多", "利空", "中性")
        }
        headline_parts = [f"{row['title']}" for row in rows[:2]]
        suffix = "；".join(f"{key}{value}" for key, value in direction_count.items() if value)
        highlights.append(f"{group_name}：{'；'.join(headline_parts)}（影响分布：{suffix}）")

    if len(highlights) < 3:
        for row in items:
            point = f"{row['category']}：{row['title']}（{row['direction']}/{row['intensity']}）"
            if point not in highlights:
                highlights.append(point)
            if len(highlights) >= 3:
                break

    bullish = [
        f"{row['title']}（{row['category']}，强度{_row_intensity(row)}）"
        for row in items
        if _row_direction(row) == "利多"
    ]
    bearish = [
        f"{row['title']}（{row['category']}，强度{_row_intensity(row)}）"
        for row in items
        if _row_direction(row) == "利空"
    ]
    neutral = [
        f"{row['title']}（{row['category']}）"
        for row in items
        if _row_direction(row) == "中性"
    ]
    return {
        "highlights": highlights[:5],
        "bullish": bullish or ["当日资讯未识别出明确利多因素。"],
        "bearish": bearish or ["当日资讯未识别出明确利空因素。"],
        "neutral": neutral,
        "verify": _uncertain_points(items),
        "method": "本地规则摘要",
    }


def generate_daily_summary(
    items: list[dict],
    *,
    prompt_template: str | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    """生成今日投研摘要；模型可用时增强，失败自动回退到本地规则。"""
    rule_result = generate_daily_summary_rule(items)
    if not use_llm or not is_llm_configured() or not items:
        return rule_result

    system_prompt = prompt_template or (
        "仅依据给定模拟资讯汇总天然橡胶投研摘要。输出 JSON：highlights、bullish、bearish、verify，"
        "均为字符串数组。不得编造输入之外的事实，不构成投资建议。" 
    )
    compact_items = [
        {
            "id": row.get("id"),
            "category": row["category"],
            "title": row["title"],
            "summary": row["summary"],
            "direction": _row_direction(row),
            "intensity": _row_intensity(row),
            "body": row["body"],
        }
        for row in items
    ]
    result = chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(compact_items, ensure_ascii=False)},
        ],
        json_mode=True,
    )
    parsed = safe_json_loads(result.content) if result.ok else None
    if not parsed:
        rule_result["fallback_reason"] = result.error if not result.ok else "模型返回无法解析"
        return rule_result

    def clean_list(key: str, min_count: int = 0) -> list[str] | None:
        value = parsed.get(key)
        if not isinstance(value, list):
            return None
        cleaned = [str(item).strip() for item in value if str(item).strip()]
        return cleaned if len(cleaned) >= min_count else None

    highlights = clean_list("highlights", 3)
    bullish = clean_list("bullish")
    bearish = clean_list("bearish")
    verify = clean_list("verify")
    if not all([highlights, bullish, bearish, verify]):
        rule_result["fallback_reason"] = "模型返回缺少必需字段"
        return rule_result
    return {
        **rule_result,
        "highlights": highlights[:5],
        "bullish": bullish,
        "bearish": bearish,
        "verify": verify,
        "method": f"LLM（{result.model}）",
    }
