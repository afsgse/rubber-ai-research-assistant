"""可选的大模型接口。

没有配置 API Key 时不发起任何网络请求，所有能力自动走本地规则实现。
配置兼容 OpenAI Chat Completions 协议的接口即可启用。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import requests


@dataclass
class LLMResult:
    ok: bool
    content: str = ""
    error: str = ""
    model: str = ""


def get_llm_config() -> dict[str, str]:
    """读取环境变量；支持通用 LLM_*，也兼容 OPENAI_*。"""
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
    base_url = (
        os.getenv("LLM_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or "https://api.openai.com/v1"
    ).rstrip("/")
    model = os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini"
    timeout = os.getenv("LLM_TIMEOUT", "25")
    return {
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
        "timeout": timeout,
    }


def is_llm_configured() -> bool:
    return bool(get_llm_config()["api_key"])


def chat_completion(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.1,
    json_mode: bool = False,
) -> LLMResult:
    """调用兼容 Chat Completions 的接口；失败时返回错误，由调用方降级。"""
    cfg = get_llm_config()
    if not cfg["api_key"]:
        return LLMResult(ok=False, error="未配置 API Key")

    payload: dict[str, Any] = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        response = requests.post(
            f"{cfg['base_url']}/chat/completions",
            headers={
                "Authorization": f"Bearer {cfg['api_key']}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=float(cfg["timeout"]),
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return LLMResult(ok=True, content=content, model=cfg["model"])
    except Exception as exc:  # 网络、配额、格式错误都统一降级
        return LLMResult(ok=False, error=f"{type(exc).__name__}: {exc}", model=cfg["model"])


def safe_json_loads(text: str) -> dict[str, Any] | None:
    """容忍 ```json 代码块，尽量解析模型返回的 JSON。"""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        value = json.loads(cleaned)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None
