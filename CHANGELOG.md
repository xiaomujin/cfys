# 更新日志

## 2026-08-07

### 新功能：DNS 推送独立评分配置

- [push_dns.py](push_dns.py) 筛选时改用 `[dns]` 节的独立 `SPEED_WEIGHT` / `MIN_SCORE`，与 `best_ips.txt`（`[score]` 节）互不影响
- DNS 推送新增评分阈值过滤：评分低于 `[dns] MIN_SCORE` 的节点不再写入 `dns_ips.txt` / 推送到 DNS（此前仅参与排序，无过滤）
- 配置回退：`[dns]` 节未配置 `SPEED_WEIGHT` / `MIN_SCORE` 时，自动沿用 `[score]` 节的值，旧配置文件无需修改即可运行
- [src/config.py](src/config.py) 的 `DnsConfig` 新增 `speed_weight`、`min_score` 字段

### 配置更改提示

| 配置 | 状态 | 说明 |
|------|------|------|
| `[dns] SPEED_WEIGHT` | 新增 | DNS 推送独立带宽权重，默认 `0.7`；未配置时回退 `[score]` 节 |
| `[dns] MIN_SCORE` | 新增 | DNS 推送独立评分阈值，默认 `20.0`（设为 `0` 则不过滤）；未配置时回退 `[score]` 节 |

> **升级提示**：希望 DNS 推送使用更严格（或更宽松）门槛的用户，可在 `config.toml` 的
> `[dns]` 段添加 `SPEED_WEIGHT` / `MIN_SCORE`（参考 [config.example.toml](config.example.toml)）。

## 2026-08-05

### 新功能：节点综合评分

- 新增评分模块 [src/score.py](src/score.py)，全项目唯一评分实现
- 评分公式：`Score = 带宽权重 × 速度得分 + (1 - 带宽权重) × 延迟得分`（0~100 分）
  - 速度得分：`(V - Vmin) / (Vmax - Vmin) × 100`（相对本次批次归一化）
  - 延迟得分：`Lmin / L × 100`（越低延迟分越高）
- 结果文件行格式增加评分字段：
  ```
  1.2.3.4:443#HK [优选高速 50.0ms | 100.0Mbps | 评分85.2]
  ```
- 评分低于 `MIN_SCORE` 的节点不再写入 `best_ips.txt` / `ips.txt`

### 评分逻辑统一

- [push_dns.py](push_dns.py) 移除内联评分公式，统一调用 `src/score.py` 的 `compute_score_values`
- 带宽权重默认值收敛为单一常量 `score.DEFAULT_SPEED_WEIGHT`（0.7）
- DNS 筛选时优先使用文件内已记录的评分，旧格式文件自动回退重新计算（兼容旧结果文件）

### 精选逻辑调整

- [select_best](src/output.py) 改为：按地区分组 → 每地区挑选评分最高的 `MAX_PER_REGION` 个 → 整体按评分降序返回
- 移除 `PREFER_FAST` 配置（其语义已被评分排序取代）

### 配置更改提示

| 配置 | 状态 | 说明 |
|------|------|------|
| `[score] SPEED_WEIGHT` | 新增 | 带宽权重，默认 `0.7`（延迟权重 = 1 - SPEED_WEIGHT） |
| `[score] MIN_SCORE` | 新增 | 评分入池门槛，当前配置 `20.0`（设为 `0` 则不过滤） |
| `[regions] PREFER_FAST` | 移除 | 已失效，可安全删除；`MAX_PER_REGION` 保留 |

> **升级提示**：使用旧配置文件的用户，请在 `config.toml` 中添加 `[score]` 段
> （参考 [config.example.toml](config.example.toml)），并删除已无用的 `PREFER_FAST` 配置。
