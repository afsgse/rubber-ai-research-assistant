"""项目级配置：集中管理模拟基准日、分类和路径。"""

from __future__ import annotations

import os
import tempfile
from datetime import date
from pathlib import Path


APP_NAME = "大宗商品 AI 投研助手"
ASSET_NAME = "天然橡胶（RU）"
PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"

# 使用固定基准日，保证面试演示、测试和截图中的数字完全可复现。
MOCK_TODAY = date(2026, 12, 18)


def _resolve_db_path() -> Path:
    """优先本地 data/；若部署平台源码目录只读，则回退到系统临时目录。"""
    override = os.getenv("RUBBER_DB_PATH")
    if override:
        return Path(override)

    local_path = DATA_DIR / "rubber_research.db"
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Streamlit Community Cloud 的源码目录通常是只读的，通过探针主动检测。
        probe = DATA_DIR / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return local_path
    except OSError:
        # 云端容器 /tmp 可写；数据为演示用途，重启后重新灌入即可。
        return Path(tempfile.gettempdir()) / "rubber_ai_research.db"


DB_PATH = _resolve_db_path()

NEWS_CATEGORIES = [
    "产区天气",
    "割胶",
    "进口到港",
    "库存",
    "轮胎需求",
    "宏观",
]

IMPACT_LABELS = ["利多", "利空", "中性"]
INTENSITY_LABELS = ["高", "中", "低"]

MOCK_NOTICE = "模拟数据 · 仅用于项目演示，不接入真实交易，不构成投资建议"

SAMPLE_KB_QUESTIONS = [
    "天然橡胶的基差是如何形成的？",
    "港口库存上升对胶价意味着什么？",
    "轮胎开工率下降时应该关注哪些信号？",
    "期现结合套保的基本流程是什么？",
    "价格波动和履约风险应如何控制？",
]

PAGE_NAMES = [
    "投研看板",
    "资讯提取",
    "AI 投研知识库",
    "Agent 工作流",
    "信号核验与回测",
    "效果评估",
]

