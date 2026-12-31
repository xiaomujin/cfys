"""阶段4：写入结果文件"""

from collections import defaultdict
from pathlib import Path

from .models import SpeedResult

FAST_LABEL = "高速"


def _format_line(r: SpeedResult, prefix: str = "") -> str:
    label = FAST_LABEL if r.is_fast else ""
    metrics = f"{r.latency_ms}ms | {r.speed_mbps}Mbps | 评分{r.score}"
    details = " ".join(part for part in (prefix, label, metrics) if part)
    return f"{r.node.raw} [{details}]\n"


def write_results(path: Path, results: list[SpeedResult], prefix: str = "") -> None:
    """写入完整结果"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in results:
            f.write(_format_line(r, prefix))


def select_best(
    results: list[SpeedResult],
    regions: list[str],
    max_per_region: int,
    min_score: float = 0.0,
) -> list[SpeedResult]:
    """按地区筛选，每地区挑选评分最高的 max_per_region 个，整体按评分降序返回

    Args:
        results: 测速结果（应已带 score）
        regions: 筛选的地区代码列表
        max_per_region: 每个地区最多保留数量
        min_score: 评分低于此值的节点不参与挑选
    """
    groups: dict[str, list[SpeedResult]] = defaultdict(list)
    for r in results:
        if r.node.region in regions and r.score >= min_score:
            groups[r.node.region].append(r)

    selected: list[SpeedResult] = []
    for region in regions:
        items = groups.get(region, [])
        if not items:
            continue
        # 按评分降序，取评分最高的 max_per_region 个
        items.sort(key=lambda reg: reg.score, reverse=True)
        selected.extend(items[:max_per_region])

    # 整体按评分降序返回
    selected.sort(key=lambda reg: reg.score, reverse=True)
    return selected


def write_best(
    path: Path,
    results: list[SpeedResult],
    extra_file: Path | None = None,
    prefix: str = "",
) -> None:
    """写入精选结果，可选追加额外地址文件内容"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in results:
            f.write(_format_line(r, prefix))
        # 追加额外地址文件内容
        if extra_file and extra_file.exists():
            f.write("\n")
            with extra_file.open("r", encoding="utf-8") as ef:
                for line in ef:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        f.write(line + "\n")


def print_summary(
    input_count: int,
    tcp_count: int,
    speed_count: int,
    fast_count: int,
    best_count: int,
    full_path: Path,
    best_path: Path,
) -> None:
    """打印统计摘要"""
    print(f"\n{'=' * 50}")
    print("测试结果汇总")
    print(f"{'=' * 50}")
    print(f"输入节点:    {input_count}")
    print(f"TCP 可达:    {tcp_count}")
    print(f"速度测试:    {speed_count}")
    print(f"{FAST_LABEL}:        {fast_count}")
    print(f"精选节点:    {best_count}")
    print(f"\n完整结果: {full_path}")
    print(f"精选结果: {best_path}")
    print(f"{'=' * 50}")
