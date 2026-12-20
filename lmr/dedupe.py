"""写入前防稀释判据：噪音形状 + 字符二元组包含式相似度。

与 DSH 侧 `dsh-lmr/lib/dedupe.js` 同源同阈值（字符二元组、包含式分母
inter / min(|A|, |B|)，同义 ≥0.62、近似 0.45–0.62），中文短句稳、零分词、
零模型、毫秒级。只提供判据，不在这里直接拒绝写入——命中后由调用方
（宿主 hook 或模型）选择「取代 / 放弃 / 改写」。
"""

from __future__ import annotations

import re

REJECT_AT = 0.62
NEAR_AT = 0.45

# 在 dsh-lmr/lib/dedupe.js 的 8 条基础上补 1 条「DSH 文件/权限策略」快照形状，
# 共 9 组：运行时环境/一次性配置，不是跨会话结论。
NOISE_PATTERNS = [
    re.compile(r"danger-full-access", re.I),
    re.compile(r"审批提示|需审批|沙箱|白名单|network\.mode", re.I),
    re.compile(r"工作目录|cwd|端口\s*\d{4,}|127\.0\.0\.1", re.I),
    re.compile(r"provider|model\s*(名|ID)|aspect_ratio|image_size|size\s*与|参数.*(互斥|省略)|订阅", re.I),
    re.compile(r"无限画布|workbench|infinite canvas|画廊|生图|出图通道", re.I),
    re.compile(r"运行时快照|环境快照|runtime context", re.I),
    re.compile(r"TOKENPLAN|DASHSCOPE|api[_ -]?key|凭据|登录态|cred-vault", re.I),
    re.compile(r"^DSH (当前|本会话)|本会话(的)?(工具|权限|配置)", re.I),
    re.compile(r"DSH\s*(文件|默认)?\s*(策略|权限)|provider\s*默认", re.I),
]

_PUNCT = re.compile(r"[\s，。、：；「」『』“”‘’()（）\[\]【】.!?:;,._\-/\\]")


def normalize(text) -> str:
    """去空白与中英标点、转小写。"""
    return _PUNCT.sub("", str(text or "").lower())


def bigrams(text) -> set:
    """字符二元组集合（中文按字切，比整串相等宽容，比分词稳定）。"""
    cleaned = normalize(text)
    if len(cleaned) <= 1:
        return {cleaned} if cleaned else set()
    return {cleaned[i:i + 2] for i in range(len(cleaned) - 1)}


def similarity(a, b) -> float:
    """包含式相似度：分母取较小集合，短句被长句完整覆盖时也能拿高分。"""
    left, right = bigrams(a), bigrams(b)
    if not left or not right:
        return 0.0
    inter = len(left & right)
    return inter / max(1, min(len(left), len(right)))


def noise_hit(text):
    """命中运行时噪音形状时返回规则序号（0 起），否则返回 None。"""
    probe = str(text or "")
    for index, pattern in enumerate(NOISE_PATTERNS):
        if pattern.search(probe):
            return index
    return None


def check(abstract, conclusion, existing, reject_at=REJECT_AT, near_at=NEAR_AT) -> dict:
    """对一条候选摘要做噪音形状 + 撞库相似度检查。

    existing 为 recall 返回的结果列表（需含 id / abstract / host）。
    返回 {"noise": int|None, "blocked": bool, "collisions": [...]}。
    """
    probe = "%s %s" % (abstract or "", conclusion or "")
    noise = noise_hit(probe)
    collisions = []
    for item in existing or []:
        target = item.get("abstract") or item.get("name") or ""
        score = similarity(abstract, target)
        if score >= near_at:
            collisions.append({
                "id": item.get("id", ""),
                "host": item.get("host") or "unknown",
                "similarity": round(score, 3),
                "level": "same" if score >= reject_at else "near",
            })
    collisions.sort(key=lambda row: (-row["similarity"], row["id"]))
    return {
        "noise": noise,
        "blocked": noise is not None or bool(collisions),
        "collisions": collisions,
    }
