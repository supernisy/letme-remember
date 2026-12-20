"""数据目录解析与运行时配置。

隐私边界（design D3）：记忆数据目录永远位于本代码仓库之外，可由
命令行参数、环境变量或用户级配置指定。公开仓库里不放任何真实记忆。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ENV_DATA_DIR = "LMR_DATA_DIR"
ENV_HOME = "LMR_HOME"
ENV_MIGRATION_DIR = "LMR_MIGRATION_DIR"
ENV_DISABLE_TOKENIZER = "LMR_DISABLE_TOKENIZER"
ENV_NO_NETWORK_PROBE = "LMR_NO_NETWORK_PROBE"
ENV_DISABLE_EMBEDDING = "LMR_DISABLE_EMBEDDING"
ENV_EMBED_MODEL = "LMR_EMBED_MODEL"
# 读路径零写入：LMR_READONLY=1 强制只读召回（mode=ro、跳过同步与访问计数）；
# LMR_SKIP_ACCESS_LOG=1 仅跳过访问计数（仍允许同步索引）。
ENV_READONLY = "LMR_READONLY"
ENV_SKIP_ACCESS_LOG = "LMR_SKIP_ACCESS_LOG"


def _home_dir() -> Path:
    """家目录：默认 ~/.letme-remember，可用 LMR_HOME 整体搬走。

    有这个开关，才能在同一台机器上模拟「另一台新机」——数据、密钥、
    用户级配置三者一起隔离，不会碰到正在用的那份。
    """
    override = os.environ.get(ENV_HOME)
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".letme-remember"


HOME_DIR = _home_dir()
DEFAULT_DATA_DIR = HOME_DIR / "data"
USER_CONFIG_DIR = HOME_DIR
USER_CONFIG_PATH = USER_CONFIG_DIR / "config.json"

DEFAULT_SETTINGS = {
    "redact_b_class": False,
    "injection_budget_bytes": 8192,
    "max_results": 20,
    "recency_half_life_days": 90.0,
    "recency_floor": 0.1,
    "recency_decay_base": 0.5,
    # 被取代条目（带 superseded_by）在检索时的降权因子，<1；幅度后期用指标调
    "supersede_penalty": 0.5,
    # 过期条目（带 invalid_at）在检索时的降权因子，默认 0.1；不再硬排除
    "expired_penalty": 0.1,
    # boost = 入库后排序乘数（0~10），检索时抬升条目排位（旧名 weight，见 docs/concept-glossary.md）
    "boost_min": 0.0,
    "boost_max": 10.0,
    # keep_score（1~5，蒸馏时的入库前筛选阀）→ boost 基准的确定性映射。
    # keep_score=1/2 是「边缘可弃」，低于 KEEP_SCORE_MIN(3) 会被截断不落库，
    # 这里仍给映射以保留语义；默认单调递增、可覆盖。
    "keep_score_map": {1: 0.2, 2: 0.5, 3: 1.0, 4: 2.0, 5: 3.0},
    # 检索回馈上调系数：boost_effective = boost_base × (1 + access_gain × log(1+count))
    "access_gain": 0.2,
    # applicability 维度加权（方向①）：查询词命中 audience/scenario 时上浮分数
    "app_audience_bonus": 1.15,
    "app_scenario_bonus": 1.10,
    # 重要度↔新鲜度联动强度（0=关闭联动，回到固定半衰期）
    "importance_link": 0.5,
    # 联动时的 boost 归一化基准（boost == boost_norm 时不拉伸半衰期）
    "boost_norm": 1.0,
    "allowlist_extra": [],
    # v1.1 LLM 软判断 / 批量蒸馏（默认关闭、不联网，key 只从私有来源读取）
    "llm_enabled": False,
    "llm_base_url": "",
    "llm_model": "",
    "llm_key": "",
    # v1.3 本地语义检索（可选依赖，未装 sentence-transformers 时自动降级）
    "embedding_enabled": True,
    "embedding_model": "paraphrase-multilingual-MiniLM-L12-v2",
    "semantic_mix": 0.5,  # 语义 vs 关键词的混合比例（旧名 semantic_weight；0.5=各占一半）
}


def keep_score_to_boost(keep_score, settings=None):
    """把蒸馏时的 keep_score（1~5）映射为 boost 基准（0~10 内）。

    确定性映射、单调递增、可覆盖：默认 {1:0.2, 2:0.5, 3:1.0, 4:2.0, 5:3.0}。
    越界或非整数值回退到 3→1.0（中性基准）。settings 可为 None（用默认映射）。
    """
    settings = settings or {}
    mapping = settings.get("keep_score_map") or DEFAULT_SETTINGS["keep_score_map"]
    try:
        score = int(keep_score)
    except (TypeError, ValueError):
        score = 3
    if score < 1:
        score = 1
    if score > 5:
        score = 5
    return float(mapping.get(score, 1.0))


def resolve_data_dir(explicit=None):
    """优先级：命令行 > 环境变量 > 用户级配置 > 默认值。"""
    raw = explicit or os.environ.get(ENV_DATA_DIR)
    if not raw:
        raw = load_user_config().get("data_dir")
    if not raw:
        return DEFAULT_DATA_DIR.resolve()
    return Path(str(raw)).expanduser().resolve()


def resolve_migration_dir(data_dir):
    """迁移产物目录：迁移包、钥匙台账、复核清单、恢复卡。

    默认落在数据目录的上级（`<data-dir>/..` 下的 `migration/`），这样它天然
    不在数据目录这个 git 仓库的跟踪范围内——包与密钥绝不能跟着记忆一起被提交。
    需要放到别的磁盘时用 `LMR_MIGRATION_DIR` 覆盖。
    """
    override = os.environ.get(ENV_MIGRATION_DIR)
    if override:
        return Path(str(override)).expanduser().resolve()
    return Path(data_dir).resolve().parent / "migration"


def load_user_config():
    if not USER_CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(USER_CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_user_config(data_dir):
    """初始化时写一份只含路径与开关的配置，不含任何记忆内容。"""
    USER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"data_dir": str(data_dir)}
    payload.update({k: v for k, v in DEFAULT_SETTINGS.items() if k != "allowlist_extra"})
    USER_CONFIG_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return USER_CONFIG_PATH


def settings_for(data_dir):
    """合并默认设置、用户级配置与数据目录内配置（后者优先级最高）。"""
    result = dict(DEFAULT_SETTINGS)
    for source in (load_user_config(), _data_config(data_dir)):
        for key, value in source.items():
            if key in DEFAULT_SETTINGS:
                result[key] = value
    return result


def _data_config(data_dir):
    path = Path(data_dir) / "config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class Paths:
    """数据目录内的固定布局。索引目录是可随时删除的缓存。"""

    def __init__(self, data_dir):
        self.root = Path(data_dir)
        self.store = self.root / "store"
        self.archive = self.root / "archive"
        self.index = self.root / ".index"
        self.db = self.index / "index.db"
        self.memory_md = self.root / "MEMORY.md"
        self.proposals = self.root / "proposals"
        self.staging = self.root / "staging"
        self.attachments = self.root / "attachments"
        self.backups = self.staging / "backups"
        self.config = self.root / "config.json"
        self.audit = self.root / "audit.log"

    def all_dirs(self):
        return [self.store, self.archive, self.index, self.proposals, self.staging,
                self.attachments]

    def memory_files(self):
        """活跃与归档条目都进索引；归档条目仍可按历史时点查到。"""
        files = sorted(self.store.glob("*.md"))
        if self.archive.is_dir():
            files += sorted(self.archive.glob("*.md"))
        return files
