# Cloudflare IP 优选工具

异步 Cloudflare CDN 节点测速工具。先用 TCP 延迟筛掉不可达节点，再用 curl 实测下载带宽，最后按「带宽 + 延迟」综合评分挑出各地区的优质节点。结果可推送到 edgetunnel KV、Cloudflare DNS A 记录和 GitHub 仓库。

## 工作流程

```
拉取数据源 → TCP 延迟测试 → 地区发现 → 下载速度测试 → 综合评分 → 写入结果 → 推送
```

| 阶段 | 模块 | 做什么 |
|------|------|--------|
| 1. 拉取数据源 | [src/sources.py](src/sources.py) | 远程源 + CIDR 源 + 本地文件合并去重，丢弃地区令牌非法的节点 |
| 2. TCP 延迟测试 | [src/tcp.py](src/tcp.py)、[src/region.py](src/region.py) | asyncio 并发建连测延迟，每个地区保留延迟最低的 `TOP_PER_REGION` 个候选；随后对无地区节点做 CF-RAY 地区发现 |
| 3. 下载速度测试 | [src/speed.py](src/speed.py)、[src/score.py](src/score.py) | curl 子进程下载 20MB 测速文件，再计算综合评分 |
| 4. 写入结果 | [src/output.py](src/output.py) | `full_ips.txt`（全部）+ `best_ips.txt`（各地区精选） |
| 之后（可选） | [push_proxyip.py](push_proxyip.py)、[push_dns.py](push_dns.py)、[push_github.py](push_github.py) | 推送到 edgetunnel KV / Cloudflare DNS / GitHub，默认全部关闭 |

控制台里地区发现单独打印为 `[地区发现]`，不带阶段编号。

## 安装

```bash
pip install -r requirements.txt
```

- Python 3.11+（依赖 `tomllib`）
- 系统 `curl`（速度测试依赖）
- `git`（仅 GitHub 推送需要）

## 使用

```bash
cp config.example.toml config.toml   # 首次使用，按需修改
python main.py
```

三个推送脚本也可以单独运行：

```bash
python push_proxyip.py   # 推送到 edgetunnel KV
python push_dns.py       # 推送到 Cloudflare DNS
python push_github.py    # 同步到 GitHub
```

`config.toml` 已在 `.gitignore` 中排除，请勿提交含 Token 的配置。

## 机制说明

### 地区发现（CF-RAY）

远程数据源直接给出地区，但 CIDR 源生成的 IP 没有地区信息。这些节点在进入速度测试前会被逐个探测：

1. 向节点 `80` 端口发送 `GET /` 请求；
2. 从响应头 `CF-RAY` 中取最后一段，即机房 IATA 代码（如 `HKG`）；
3. 用 [locations.json](locations.json) 把 IATA 映射成两位国家码（`HKG` → `HK`）。

结果有三种：映射成功则补全地区；拿到 IATA 但映射表里没有、或响应里根本没有 `CF-RAY` 头，节点会被**直接剔除**（避免占用测速名额）；TCP 连接失败的节点保留原样（地区为空），也不会进入 `best_ips.txt`。

### 综合评分

评分公式（[src/score.py](src/score.py) 是项目内唯一实现）：

```
Score = α × 速度得分 + (1 - α) × 延迟得分
```

- **速度得分** `= (V - Vmin) / (Vmax - Vmin) × 100`，按**当前批次**归一化。因此同一节点在不同批次会得到不同分数，跨批次比较没有意义；全批同速时统一给 50 分。
- **延迟得分** `= Lmin / L × 100`，延迟越低分越高；延迟缺失或为 0 时给 0 分。
- **α** 即 `[score] SPEED_WEIGHT`，默认 `0.7`，延迟权重为 `1 - α`。

### 两套评分配置

| 配置节 | 作用范围 | 未配置时 |
|--------|----------|----------|
| `[score]` | `best_ips.txt` 精选与 `full_ips.txt` 打分 | 使用代码默认值 |
| `[dns]` 的 `SPEED_WEIGHT` / `MIN_SCORE` | 仅 DNS 推送的筛选与排序 | 回退到 `[score]` 的同名配置 |

也就是说，调整 DNS 推送的门槛不会影响 `best_ips.txt`。

### 结果文件格式

`full_ips.txt` 与 `best_ips.txt` 每行一个节点：

```
1.2.3.4:443#HK [高速 50.0ms | 100.0Mbps | 评分85.2]
1.2.3.5:443#HK [80.0ms | 2.5Mbps | 评分40.1]
```

中括号内依次是延迟、带宽、评分。带宽达到 `[speed] MIN_MBPS` 时，延迟前会显示「高速」。在 `[output]` 中设置 `PREFIX = "自用"` 后，上面两行会变为：

```
1.2.3.4:443#HK [自用 高速 50.0ms | 100.0Mbps | 评分85.2]
1.2.3.5:443#HK [自用 80.0ms | 2.5Mbps | 评分40.1]
```

前缀只影响显示，不改变评分和 DNS 筛选，也不会加到手动追加的地址上。`#` 后为空的节点来自 CIDR 源且地区发现失败，不会被选入 `best_ips.txt`。

## 配置

所有配置在 `config.toml` 中，模板见 [config.example.toml](config.example.toml)。下表列出的是**代码默认值**。

### 数据源

```toml
[app]
INPUT_FILE = "ips.txt"

[[ADDITIONAL_SOURCES]]
url = "https://zip.cm.edu.kg/all.txt"
enabled = true
```

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `[app] INPUT_FILE` | 本地节点池，与远程源合并去重。**只读**，程序不会写入 | `ips.txt` |
| `ADDITIONAL_SOURCES[].url` | 远程数据源地址 | |
| `ADDITIONAL_SOURCES[].enabled` | 是否启用该源 | `true` |

节点格式 `IP:Port#Region`。`Region` 必须是两位 ISO 3166-1 alpha-2 国家码；`Unknown`、`N/A`、`-` 之类的令牌会在拉取阶段被丢弃，并在控制台打印统计。CIDR 源生成的节点地区为空，由地区发现补全。

此外内置一个 CIDR 数据源（`https://www.baipiao.eu.org/cloudflare/ips-v4`），对每个 `/24` 子网随机生成一个 IP，无需配置。

### TCP 测试 `[tcp]`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `TIMEOUT` | 连接超时（秒） | `1.5` |
| `WORKERS` | 并发数 | `500` |
| `TOP_PER_REGION` | 每个地区保留的候选数（按延迟升序） | `10` |

### 速度测试 `[speed]`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `TIMEOUT` | curl 下载超时（秒） | `6.0` |
| `PROCESS_BUFFER` | curl 进程额外缓冲（秒），防止进程卡死 | `8.0` |
| `WORKERS` | 并发测速数 | `16` |
| `MIN_MBPS` | 达到此带宽标记「高速」 | `10.0` |

测速通过 `curl --resolve` 把 `speed.cloudflare.com` 解析到目标 IP，下载 20MB 数据。

### 输出 `[output]`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `PREFIX` | 完整与精选结果方括号内的前缀。去除首尾空白，换行转为空格，留空不显示 | `""` |
| `FULL_FILE` | 完整结果 | `full_ips.txt` |
| `BEST_FILE` | 各地区精选结果 | `best_ips.txt` |
| `EXTRA_FILE` | 额外地址文件，内容追加到精选结果末尾 | `add.txt` |

### 评分 `[score]`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `SPEED_WEIGHT` | 带宽权重，延迟权重为 `1 - SPEED_WEIGHT` | `0.7` |
| `MIN_SCORE` | 评分低于此值不进入 `best_ips.txt`；设为 `0` 则不过滤 | `0.0` |

### 地区筛选 `[regions]`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `LIST` | 参与精选的地区代码 | `["HK","JP","KR","US","TW"]` |
| `MAX_PER_REGION` | 每个地区最多保留数量（按评分降序） | `5` |

### 数据源拉取 `[fetch]`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `MAX_RETRIES` | 最大重试次数 | `3` |
| `RETRY_DELAY` | 重试间隔（秒） | `3` |
| `TIMEOUT` | HTTP 响应超时（秒） | `10` |
| `CONNECT_TIMEOUT` | HTTP 连接超时（秒） | `5` |

### 推送到 edgetunnel KV `[push]`

把结果写入 [edgetunnel](https://github.com/cmliu/edgetunnel) 的 KV 键 `ADD.txt`。

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `ENABLED` | 是否启用 | `false` |
| `ACCOUNT_ID` | Cloudflare Account ID | |
| `API_TOKEN` | API Token（需 KV:Edit 权限） | |
| `KV_NAMESPACE_ID` | KV 命名空间 ID | |
| `INPUT_FILE` | 推送源文件 | `best_ips.txt` |
| `EXTRA_ENABLED` | 是否合并额外地址文件 | `false` |
| `EXTRA_FILE` | 额外地址文件路径 | `add.txt` |

### 推送到 Cloudflare DNS `[dns]`

从 `full_ips.txt` 中筛选节点，批量替换指定域名的 A 记录，实现 DNS 层负载均衡。

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `ENABLED` | 是否启用 | `false` |
| `ZONE_ID` | Zone ID | |
| `API_TOKEN` | API Token（需 DNS:Edit 权限） | |
| `RECORD_NAME` | 记录名，如 `proxy.example.com` | |
| `TTL` | TTL（秒） | `120` |
| `PROXIED` | 是否开启橙色云朵 | `false` |
| `TARGET_COUNT` | A 记录数量上限 | `15` |
| `BLOCKED_REGIONS` | 地区列表 | `[]` |
| `REGIONS_WHITELIST` | `true` 白名单 / `false` 黑名单 | `false` |
| `MAX_RETRIES` | 最大重试次数 | `5` |
| `RETRY_DELAY` | 重试间隔（秒） | `10` |
| `PING_CHECK` | 推送前做 ping 可达性检查 | `true` |
| `PING_TIMEOUT` | ping 超时（秒） | `2.0` |
| `PING_WORKERS` | ping 并发数 | `50` |
| `SPEED_WEIGHT` | DNS 推送独立带宽权重 | 回退 `[score]` |
| `MIN_SCORE` | DNS 推送独立评分阈值 | 回退 `[score]` |

筛选顺序：仅保留 `443` 端口 → 地区过滤 → ping 检查 → 评分排序与阈值 → 取前 `TARGET_COUNT` 个。选中的节点会写入 `dns_ips.txt`。

### 推送到 GitHub `[github]`

把 `best_ips.txt` 和 `dns_ips.txt` 同步到指定仓库（`git clone` / `commit` / `push`）。

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `ENABLED` | 是否启用 | `false` |
| `REPO` | 仓库地址（HTTPS） | |
| `BRANCH` | 目标分支 | `main` |
| `WORKDIR` | 本地克隆目录 | `.github-sync` |
| `MESSAGE` | 提交信息 | `Update IP results` |
| `TOKEN` | GitHub Token | |
| `PROXY` | 代理地址（http/https/socks5） | |
| `FALLBACK_NO_PROXY` | 代理失败时尝试直连 | `true` |
| `TIMEOUT` | git 命令超时（秒） | `180.0` |

> `config.example.toml` 中的取值与本表略有出入（例如地区列表列了 10 个、`[dns] TARGET_COUNT = 3`、`[github] TIMEOUT = 30`、`[push] EXTRA_ENABLED = true`），以模板注释为准。

## 项目结构

```
├── main.py              # 入口，4 阶段流水线
├── push_proxyip.py      # 推送到 edgetunnel KV
├── push_dns.py          # 推送到 Cloudflare DNS
├── push_github.py       # 同步到 GitHub 仓库
├── config.example.toml  # 配置模板
├── requirements.txt
├── src/
│   ├── config.py        # TOML → dataclass
│   ├── models.py        # Node / TcpResult / SpeedResult
│   ├── parser.py        # 节点行解析
│   ├── sources.py       # 数据源拉取、合并、去重、地区令牌校验
│   ├── tcp.py           # TCP 延迟测试 + 候选筛选
│   ├── region.py        # CF-RAY 地区发现
│   ├── speed.py         # curl 下载测速
│   ├── score.py         # 综合评分（唯一实现）
│   └── output.py        # 结果写入 + 统计摘要
├── full_ips.txt         # 完整结果（运行后生成）
├── best_ips.txt         # 各地区精选（运行后生成）
├── dns_ips.txt          # DNS 推送选中的节点（运行后生成）
├── add.txt              # 额外地址，追加到 best_ips.txt
├── ips.txt              # 可选的本地节点池（只读）
├── ips-v4.txt           # CIDR 数据源本地缓存
└── locations.json       # IATA → 国家码映射缓存
```

## 缓存文件

| 文件 | 来源 | 刷新策略 |
|------|------|----------|
| `ips-v4.txt` | `https://www.baipiao.eu.org/cloudflare/ips-v4` | 存在即不再下载，需更新时删除该文件 |
| `locations.json` | `https://www.baipiao.eu.org/cloudflare/locations` | 同上 |

两个缓存都不会自动过期，长期使用建议定期删除以拉取最新数据。
