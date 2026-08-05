"""节点综合评分（唯一评分实现，全项目共用）

评分公式:
  Score = α × S_speed + (1-α) × S_latency

  - 带宽得分 S_speed = (V - Vmin) / (Vmax - Vmin) × 100（相对当前批次归一化）
  - 延迟得分 S_latency = Lmin / L × 100（倒数法，越低延迟分越高）
  - α 为带宽权重（speed_weight），延迟权重 = 1 - α

所有消费方统一调用本模块：
  - main.py 测速完成后用 apply_scores 计算
  - push_dns.py 筛选时用 compute_score_values 计算
"""

import math
from dataclasses import replace

from .models import SpeedResult

DEFAULT_SPEED_WEIGHT = 0.7  # 默认带宽权重（config.toml [score] SPEED_WEIGHT 可覆盖）


def compute_score_values(
    speeds: list[float],
    latencies: list[float],
    speed_weight: float = DEFAULT_SPEED_WEIGHT,
) -> list[float]:
    """纯数值版综合评分：按位置逐项计算，返回评分列表（0~100，保留 1 位小数）

    Args:
        speeds: 各节点下载速度（Mbps）
        latencies: 各节点延迟（ms），缺失或无效用 math.inf
        speed_weight: 带宽权重（延迟权重 = 1 - speed_weight）

    规则:
      - 速度得分：(V - Vmin) / (Vmax - Vmin) × 100；全同速时给中间分 50
      - 延迟得分：Lmin / L × 100；延迟缺失/无效时给最低分 0
    """
    if not speeds:
        return []

    valid_latencies = [l for l in latencies if 0 < l < math.inf]
    speed_min, speed_max = min(speeds), max(speeds)
    latency_min = min(valid_latencies) if valid_latencies else 1.0

    scores = []
    for speed, latency in zip(speeds, latencies):
        # 带宽得分：越高越好
        if speed_max > speed_min:
            s_speed = (speed - speed_min) / (speed_max - speed_min) * 100
        else:
            s_speed = 50.0  # 所有带宽相同时给中间分

        # 延迟得分：越低越好
        if 0 < latency < math.inf:
            s_latency = latency_min / latency * 100
        else:
            s_latency = 0.0  # 延迟缺失或为 0 时给最低分

        score = speed_weight * s_speed + (1 - speed_weight) * s_latency
        scores.append(round(score, 1))

    return scores


def apply_scores(
    results: list[SpeedResult],
    speed_weight: float = DEFAULT_SPEED_WEIGHT,
) -> list[SpeedResult]:
    """为测速结果计算综合评分，返回带 score 的新列表（不修改原对象）"""
    if not results:
        return results

    scores = compute_score_values(
        [r.speed_mbps for r in results],
        [r.latency_ms for r in results],
        speed_weight,
    )
    return [replace(r, score=s) for r, s in zip(results, scores)]


def filter_by_min_score(
    results: list[SpeedResult],
    min_score: float,
) -> list[SpeedResult]:
    """过滤掉评分低于阈值的节点"""
    return [r for r in results if r.score >= min_score]
