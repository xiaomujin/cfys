# 更新日志

## 2026-12-31

- 新增 `[output] PREFIX`，默认为空。完整和精选结果可在方括号内添加自定义前缀，手动追加的地址不变。
- 结果和控制台汇总中的「优选高速」简化为「高速」。DNS 从行尾读取测速指标，兼容旧结果，避免误读前缀中的数字。

## 2026-10-31

### 修复：过滤非法地区令牌

- [src/sources.py](src/sources.py) 新增 `is_valid_region()`：地区令牌必须为空、或恰好两个大写字母，其余一律丢弃
- **空地区必须保留**：CIDR 源生成的节点没有地区，由地区发现阶段补全，属于正常输入；只过滤非空且不合法的令牌
- 数据来源：远程源 `zip.cm.edu.kg/all.txt` 中有 16 行写作 `#Unknown`，经 [src/parser.py](src/parser.py) 的 `region.upper()` 放大为 `UNKNOWN` 后混入结果，`full_ips.txt` 中已积累 4 条
- 丢弃时在控制台打印数量与令牌种类，例如 `丢弃非法地区令牌 16 个（UNKNOWN）`
- 该规则同时挡住 `N/A`、`-`、`HKG` 等未来可能出现的变体

### 移除：优选高速不再回写 ips.txt

- [src/output.py](src/output.py) 删除 `write_fast_ips()`，[main.py](main.py) 移除对应调用与导入
- 此前 `ips.txt` 既是 `[app] INPUT_FILE` 输入源，又被当作「优选高速」的累积输出，导致输入文件被程序持续写脏、历史 IP 只增不减，且每轮都要重复测速这些旧地址
- `ips.txt` 现在只读，需要本地节点池时手工维护
- 摘要中的「优选高速」计数保留，它反映本次测速达到 `[speed] MIN_MBPS` 的节点数

### 文档

- [README.md](README.md) 按当前代码全面重写：补全 [src/region.py](src/region.py)、[src/score.py](src/score.py)、`[score]`、`[dns] SPEED_WEIGHT` / `MIN_SCORE`、CIDR 数据源、缓存文件与结果文件格式说明
- 移除已失效的 `[regions] PREFER_FAST` 说明
- 修正测速体积（5MB → 20MB）、默认地区列表、流水线阶段描述
- [CHANGELOG.md](CHANGELOG.md) 补记 2026-07-09 与 2026-08-07 缺失的地区发现相关条目

### 配置更改提示

| 配置 | 状态 | 说明 |
|------|------|------|
| `[app] INPUT_FILE` | 语义变更 | 只读输入池，程序不再写入；需要本地节点请手工编辑 |
| 其余配置 | 无变化 | 本次改动不新增、不删除任何配置项 |

> **升级提示**：如果你此前依赖 `ips.txt` 自动累积优质 IP，请改为保存 `best_ips.txt` 或 `full_ips.txt`。
> 同时建议检查 `full_ips.txt` 中是否存在 `#UNKNOWN` 行——升级后新产生的结果不会再包含它们。

## 2026-08-07

### 新功能：DNS 推送独立评分配置

- [push_dns.py](push_dns.py) 筛选时改用 `[dns]` 节的独立 `SPEED_WEIGHT` / `MIN_SCORE`，与 `best_ips.txt`（`[score]` 节）互不影响
- DNS 推送新增评分阈值过滤：评分低于 `[dns] MIN_SCORE` 的节点不再写入 `dns_ips.txt` / 推送到 DNS（此前仅参与排序，无过滤）
- 配置回退：`[dns]` 节未配置 `SPEED_WEIGHT` / `MIN_SCORE` 时，自动沿用 `[score]` 节的值，旧配置文件无需修改即可运行
- [src/config.py](src/config.py) 的 `DnsConfig` 新增 `speed_weight`、`min_score` 字段

### 修复：地区发现剔除无法确定地区的节点

- [src/region.py](src/region.py) 将 `no_header_indices` 统一为 `drop_indices`
- 有 IATA 但未收录于 `locations.json` 的节点同样剔除，避免占用测速名额
- 统计输出增加「剔除 IATA 未收录」数量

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

- [push_dns.py](push_dns.py) 移除内联评分公式，统一调用 [src/score.py](src/score.py) 的 `compute_score_values`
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

## 2026-07-09（补记）

### 新功能：地区发现与 CIDR 数据源

- 新增 [src/region.py](src/region.py)：向节点 `80` 端口发送 HTTP 请求，从 `CF-RAY` 响应头取机房 IATA 代码，经 `locations.json` 映射为 ISO 3166-1 alpha-2 国家码
- 新增 [locations.json](locations.json)：IATA → 国家码映射的本地缓存，首次运行自动下载
- 新增 CIDR 数据源：拉取 `ips-v4` 网段列表，每个 `/24` 子网随机生成一个 IP（端口 `443`、地区留空），列表缓存到 `ips-v4.txt`
- 无地区节点在候选筛选前补全地区，解决 CIDR 生成 IP 没有地区信息的问题

> 本条为事后补记，对应提交 `5e244b1`（2026-07-09）。
