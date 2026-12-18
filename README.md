# Subloom

自托管的机场订阅管理与 Mihomo 配置工作台。当前已实现账号、订阅管理、节点管理、策略与分流、基础配置和生成订阅。

## 当前已实现

- **账号登录**：用户名/密码登录，PBKDF2 哈希存储密码，HttpOnly + SameSite=Strict 会话 Cookie，支持退出登录。登录后可在“设置”页面输入当前密码，修改管理员用户名或密码；保存会注销其他登录会话并轮换当前会话。
- **订阅管理**：新增、编辑、删除、单个刷新、全部刷新；页面内可设置后台“订阅定时更新”的频率。
  - 机场名、订阅链接、下载用 User-Agent：UA 预设与 SublinkPro 一致（`clash.meta`、`clash`、`v2ray`、`clash-verge/v1.5.1`），也支持直接输入自定义值；每个订阅每次拉取只发送一个 UA，留空时按 `clash.meta` 发送。升级时保存为旧默认 `clash.meta/1.19.35` 的 UA 会迁移为 `clash.meta`，其它自定义 UA 保持不变
  - 是否经代理获取订阅
  - 是否过滤非法/假节点
  - 节点去重默认开启；每个订阅仍可单独关闭，并提供行内“节点去重”按钮
  - 是否重命名节点，以及重命名模板（新默认模板为 `{airport} · {flag}{region}`）
  - 显示同步状态、节点数量、过滤非法/去重数量、真实重复提示、DNS 例外数量、最近同步时间和错误原因
  - 显示 `Subscription-Userinfo` 响应头中的已用流量、总量、到期时间和剩余天数（若机场提供）
  - “订阅定时更新”可设置关闭或 1、3、6、12、24、48、72 小时、7 天的间隔；设置保存到数据库，到期后后台同步全部订阅，并显示下次运行、最近运行与最近错误
- **节点管理**：展示整合后的节点名称、原名、协议、地区、来源机场、服务器、UDP 支持；支持关键词搜索、机场/协议/地区筛选、分页。
- **策略与分流**：策略方案以条目列表管理，点击条目进入编辑，保存后回到列表；新建方案保存后也会成为列表条目。支持原生 Mihomo 策略组（select / url-test / fallback / load-balance），节点自动筛选、嵌套策略组、内置规则集目录、自定义规则类型、RULE-SET 分流规则与校验。
  - 提供精简版 / 标准版 / 完整版三套模板；标准版与完整版都只为当前节点库中出现的香港、台湾、日本、韩国、新加坡、美国六个地区生成独立地区组，其余地区统一放入排除六个常用地区的“其他地区节点”汇总组。完整版与标准版的差异仅在服务分流的数量和详细程度（例如欧美流媒体、亚洲流媒体、Netflix、Disney+、社交、游戏、云服务、支付等更多策略组与规则）。
  - 策略组每行一个，支持拖拽调整顺序；点击“编辑”在同一个弹窗里管理成员以及这个组的规则集。
  - 内置 2300 个 MetaCubeX meta-rules-dat MRS 规则集目录，编辑策略组时可以直接搜索并添加；不再单独展示“规则集库”页面或“生成片段预览”。
- **概览**：首页汇总已添加的机场总数、节点总数、地区分布、协议分类及生成的订阅链接条目；支持刷新概览、复制链接、下载/打开 YAML。
- **基础配置**：以条目列表管理；点击条目进入编辑，保存后回到列表。新建时先打开带默认值的草稿，点击“创建并保存”后才生成条目。可按模块折叠的完整 Mihomo 顶层基础字段，覆盖常规运行、认证与局域网控制、DNS、Tun、Sniffer、GEO 下载、外部控制器、Hosts、NTP、Experimental、TLS、IPtables 以及高级入站/隧道；支持新建、编辑、保存与删除。
- **生成订阅**：按条目列表管理生成订阅；新建或点击条目在抽屉表单中编辑，保存后关闭表单并回到列表。支持复制公开订阅链接、下载/打开 YAML、删除条目；自动合并订阅提取的 DNS 例外。
- **Docker 部署**：提供多架构（amd64 / arm64）Dockerfile、Compose 与 GitHub Actions；推送到 GitHub 后自动测试并构建镜像发布到 GHCR，NAS 可直接拉取运行，无需本地构建。
- **局域网访问**：`serve.py` 默认监听 `0.0.0.0`，启动时会打印本机和局域网访问地址。

## 启动

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python serve.py --port 8787
```

启动后会打印：

```text
本机访问: http://127.0.0.1:8787/
局域网访问: http://<本机局域网 IP>:8787/
```

其他设备在同一局域网内打开局域网地址即可。当前服务是 HTTP，**仅用于可信局域网**；如果 macOS 防火墙询问是否允许 Python 接收入站连接，需要允许。

只允许本机访问可显式加 `--host 127.0.0.1`。

### 管理员账号

首次启动（数据库里还没有用户）时，管理员按以下顺序初始化：

- 用户名：`SUBLOOM_ADMIN_USER`，默认 `admin`
- 密码：`SUBLOOM_ADMIN_PASSWORD`，未设置则随机生成，并写入 `.data/initial_admin_password.txt`（权限 `0600`）

例如首次启动：

```bash
SUBLOOM_ADMIN_USER=admin SUBLOOM_ADMIN_PASSWORD='替换成你的密码' .venv/bin/python serve.py
```

之后数据库只保存密码的 PBKDF2 哈希。也可以登录后在“设置”页面内修改用户名或密码（需要输入当前密码）。如果忘记密码，可用命令行重置并注销该账号已有会话：

```bash
.venv/bin/python serve.py --reset-admin-password '新密码至少8位'
# 用户名默认 admin；如改过管理员名，加 SUBLOOM_ADMIN_USER=你的用户名
```

### 经代理获取订阅

订阅表单中的“经代理获取订阅”勾选后，抓取会使用管理员在页面“设置 → 网络代理”保存的 HTTP(S) 出站代理。有效代理按以下顺序读取：

1. 设置页面保存的代理（保存后无需重启，下一次同步立即生效）；
2. 未保存页面代理时，回退到启动参数 `--fetch-proxy http://host:port` / 环境变量 `SUBLOOM_FETCH_PROXY`；
3. 仍未配置时，回退到当前系统的 HTTP/HTTPS 代理设置（例如系统代理指向本机 Clash 的混合端口）。

支持 `http://` 或 `https://` 地址，例如 `http://192.168.1.2:7890`。设置页面可以清空已保存地址以恢复回退行为；规则集目录自动更新也会使用同一个有效代理。都不可用时，勾选了代理的订阅会标记为同步失败并显示原因。

### 规则集目录自动更新

服务启动后会在后台启动规则集目录同步线程（启动约 2 秒后尝试一次）：只通过 GitHub API 读取 `MetaCubeX/meta-rules-dat` 的 `meta` 分支下 `geo/geosite` 与 `geo/geoip` 的 `.mrs` 文件目录，将新增条目写入 SQLite、更新已有条目；不会删除旧规则集，也不会断开已有策略规则通过 `rule_set_id` 建立的引用。同步失败只记录错误，不会清空现有本地索引；下次到期会重试。

- 默认每 `86400` 秒（24 小时）检查一次；可用环境变量 `SUBLOOM_RULE_CATALOG_INTERVAL` 修改秒数，设为 `0` 关闭自动更新。
- 优先使用设置页面保存的网络代理，未保存时回退到 `--fetch-proxy` / `SUBLOOM_FETCH_PROXY`，再回退到系统代理；必须能访问 GitHub API。
- 如遇到未认证 GitHub API 限流，可设置 `SUBLOOM_GITHUB_TOKEN`（或 `GITHUB_TOKEN`）。
- 同步状态保存在 SQLite 的 `rule_catalog_sync` 表（最后尝试/成功时间、树 SHA、文件数、最近错误）；启动后的首次同步会打印“规则集目录已更新：…”或失败原因。

### 数据存储

SQLite 数据库位于 `.data/subloom.sqlite3`，数据目录权限为 `0700`；`.data/` 已加入 `.gitignore`。数据库包含订阅链接（含 token）和节点原始参数（含凭据），不会通过节点 API 返回，但备份或分享数据目录时需要按凭据对待。

## Docker 部署（NAS / 服务器）

仓库内置 GitHub Actions 自动构建流程，NAS 只需拉取已构建好的镜像，不需要在 NAS 上编译或安装 Python。

### 自动构建镜像

工作流位于 `.github/workflows/docker.yml`：

- `test` 任务：安装 Python 依赖并运行 Python 单元测试，再用 Node.js 运行 JS 测试；
- `docker` 任务：先构建 amd64 镜像并启动容器做 `/api/health` 冒烟测试，通过后再构建 `linux/amd64` 与 `linux/arm64` 多架构镜像，推送到 GitHub Container Registry（GHCR）；
- 触发条件：推送到 `main`、推送 `v*` 标签、手动 `workflow_dispatch`；Pull Request 仅验证测试与镜像构建，不推送镜像；
- 镜像名：`ghcr.io/<GitHub 用户名>/<仓库名>`，本仓库默认是 `ghcr.io/johnnyzinc/subloom`；
- `main` 分支会生成 `latest`、`main`、`sha-xxxxxxx` 标签；`v1.2.3` 标签会生成 `v1.2.3`、`1.2.3`、`sha-xxxxxxx` 等标签。

如果 GitHub 仓库名或所有者不同，修改 `docker-compose.yml` 里的默认镜像名，或者在自己的 `.env` 中设置 `SUBLOOM_IMAGE=ghcr.io/<owner>/<repo>:latest`。工作流本身会自动使用当前 `github.repository`，不需要改。

GHCR 可见性：

- 如果代码仓库和 GHCR 包都设为 **Public**，NAS 可以直接匿名拉取：
  `docker pull ghcr.io/johnnyzinc/subloom:latest`
- 如果 GHCR 包是 **Private**，先在 NAS 上用带 `read:packages` 权限的 GitHub Personal Access Token 登录：
  ```bash
  echo '<你的PAT>' | docker login ghcr.io -u <你的GitHub用户名> --password-stdin
  ```
  然后再执行 `docker compose pull`。

> 刚创建仓库后，如果没看到 GHCR 包，先完成第一次 `main` 分支推送并等 Actions 成功；仓库也需启用 Actions。新 GHCR 包默认可能沿用私有可见性，需要在 GitHub 的 Package settings 中确认可见性。

### 使用 Docker Compose 在 NAS 上部署

1. 在 NAS 上创建目录（路径按你的 NAS 习惯调整）：

   ```bash
   mkdir -p /volume1/docker/subloom
   cd /volume1/docker/subloom
   ```

2. 将仓库中的 `docker-compose.yml` 与 `.env.example` 放到该目录，并复制出 `.env`：

   ```bash
   cp .env.example .env
   ```

3. 编辑 `.env`：至少建议设置管理员密码（首次启动使用）；按需调整端口、`PUID`/`PGID`、`TZ`：

   ```dotenv
   SUBLOOM_ADMIN_USER=admin
   SUBLOOM_ADMIN_PASSWORD=替换成你的强密码
   SUBLOOM_PORT=8787
   PUID=1000
   PGID=1000
   TZ=Asia/Shanghai
   ```

   `SUBLOOM_ADMIN_PASSWORD` 只在数据库还没有管理员时用于首次创建；之后修改 `.env` 不会重置密码。如果不设置，首次启动会随机生成并保存到 `data/initial_admin_password.txt`（文件内是 `username: ...` 和 `password: ...` 两行，权限 `0600`）。

4. 拉取镜像并后台启动：

   ```bash
   docker compose pull
   docker compose up -d
   docker compose logs -f subloom
   ```

5. 浏览器访问 `http://<NAS 的局域网 IP>:8787/`。服务是 HTTP，仅建议在可信局域网内直接访问；需要外网访问时建议通过 HTTPS 反向代理。

容器相关说明：

- 数据持久化：Compose 将 `./data` 挂载到容器 `/data`，SQLite 数据库、规则集目录索引和初始密码文件都在其中；首次启动自动创建。
- 权限：容器入口脚本先以 root 准备 `/data` 权限，然后以 `PUID:PGID`（默认 `1000:1000`）运行服务进程。请把这两个值设成 NAS 上你希望拥有数据文件的用户/组。
- 容器日志和健康检查：Dockerfile 内置 `/api/health` 健康检查，`docker ps` 会显示健康状态。
- 订阅抓取代理：如订阅源需要代理，可在 `.env` 中设置 `SUBLOOM_FETCH_PROXY`；地址必须是容器内部可访问的地址（例如 NAS 的局域网 IP，而不是容器自身看到的 `127.0.0.1`）。

### 更新镜像

每次 GitHub Actions 在 `main` 上构建成功后，在 NAS 上执行：

```bash
docker compose pull
docker compose up -d
```

数据保存在 `./data`，不会因更新镜像而丢失。建议更新前备份 `./data`（包含节点凭据和订阅链接，请按敏感数据保管）。

### 重置管理员密码

```bash
docker compose stop subloom
docker compose run --rm subloom --reset-admin-password '新密码至少8位'
docker compose up -d
```

入口脚本会在未指定 `--data-dir` 时自动为一次性命令补上容器数据目录 `/data`，因此该命令操作的是已持久化的数据库。

如果在页面里改过管理员用户名，重置时请把用户名传给命令，例如在命令前加 `SUBLOOM_ADMIN_USER=新用户名`（或同步修改 `.env` 中的同名变量）。

### 本地构建（开发用）

没有等待 GitHub Actions 时也可以在本地构建调试：

```bash
docker build -t subloom:local .
docker run --rm -p 8787:8787 -v "$(pwd)/data:/data" \
  -e SUBLOOM_ADMIN_PASSWORD='替换成你的强密码' subloom:local
```

### 不要提交这些文件

`.gitignore` 已忽略 `.data/`、`data/`、`.env`、`.venv/`；Docker 构建的 `.dockerignore` 也排除了它们。请不要把真实数据库、订阅链接、管理员密码或 `SUBLOOM_GITHUB_TOKEN` 提交到 GitHub。

## 订阅同步与节点处理

每次新增或刷新订阅时，服务端会在请求线程中：

1. 使用订阅自定义的 User-Agent 抓取原始 Clash/Mihomo YAML；
2. 提取 DNS 节点域名例外并保存为 `dns_policy_json`，供后续生成配置使用；
 3. 按规则过滤非法/假节点，并在开启去重时清理推广重复项；
4. 按重命名模板生成节点名；同一订阅内模板结果重复时自动追加 `01`、`02`… 序号；
5. 将节点元数据和原始节点 JSON 写入 SQLite，并更新订阅状态。

同步失败时保留上一次成功同步的节点，只更新失败状态和错误信息。当前只支持返回完整 Clash/Mihomo YAML 且 `proxies` 内联的订阅；`proxy-providers`、Base64 等格式会给出错误提示。

### 过滤非法节点（过滤假节点）

“过滤非法节点”参考 SubStore 的 Useless Filter，但做了适配：

- 结构检查：缺少协议/服务器、端口不在 1–65535、`cipher`/`password` 含非 ASCII 字符、传输层 `Host` 头含非 ASCII 字符；
- 额外检查：`server` 指向回环或未指定地址（如 `127.0.0.1`、`localhost`、`::1`、`0.0.0.0`）；
- 推广假节点：节点名命中推广/信息词（剩余流量、重置提醒、套餐到期、官网、客服、Traffic、Expire Date 等），且其连接参数与任何真实节点都不相同、没有真实节点对应，则视为假节点删除。

注意：**复制自真实节点的推广副本不会被过滤非法节点删除，而是留给“节点去重”处理**。每个订阅可以关闭“过滤非法节点”。

### 节点去重

- 比对每个节点的完整连接参数指纹（协议、server、port、凭据、传输参数等，忽略节点显示名与 icon）；
- 如果某个指纹组里存在真实节点（名称不属于推广/信息词），则删除同指纹的推广命名副本，只保留真实节点；
- 如果多个真实节点连接参数完全相同，也按链接指纹去重：**每个重复组保留列表顺序中的第一条真实节点，删除后续重复条目**；
- 如果一组同名参数只有推广条目、没有真实节点，过滤非法节点会将其作为假节点删除；开启节点去重且关闭过滤时，重复的推广条目也会被去重清理；
- 每个订阅默认不自动去重；点击订阅列表操作栏的“节点去重”按钮或编辑订阅里的“节点去重”开关后启用，后续同步也会保持启用；
- 订阅行会显示“真实重复 N 组已去重 / 未去重”；去重报告会通过 toast 显示移除了多少个重复节点、保留多少个节点以及涉及多少组真实重复。

实测三个订阅：樱桃的 4 个推广条目复制自真实节点，节点去重移除了 4 条；赔钱的 2 个本机 `127.0.0.1:6666` 假节点被过滤非法节点移除；赔钱还有 2 组真实 Hysteria2 节点连接参数完全相同，节点去重每组保留第一条（保留“新加坡”“新加坡3”，删除“新加坡2”“新加坡4”），赔钱从 61 个节点变为 59 个。

### 套餐用量信息

抓取订阅时读取响应头 `Subscription-Userinfo`（Clash 约定，流量单位为字节）：

```text
upload=...; download=...; total=...; expire=...
```

- 已用流量：`upload + download`
- 总量：`total`
- 到期：`expire` Unix 时间戳；`expire` 为空或 0 时显示“到期时间未提供”
- 数据存入 `traffic_upload`、`traffic_download`、`traffic_total`、`traffic_expire`
- 订阅列表的“套餐与用量”列展示已用/总量、使用进度条和到期剩余天数；没有该响应头时显示“未提供套餐信息”

这些信息来自机场响应头，不是从节点名称推断的。同步失败时保留上一次成功同步的用量信息。

### 重命名模板

默认模板：

```text
{airport} · {flag}{region}
```

升级时，原先保存为旧默认值 `{airport} · {name}` 或 `{airport} · {region}` 的订阅会自动迁移到新默认模板；其它自定义模板保持不变。

可用占位符：

- `{airport}`：机场名
- `{name}`：原节点名
- `{protocol}`：代理协议，例如 `vless`
- `{flag}`：地区旗帜，例如 `🇭🇰`
- `{region}`：地区中文名，例如 `香港`
- `{region_en}`：地区英文名，例如 `Hongkong`
- `{region_code}`：地区缩写，例如 `HK`

已移除 `{index}` 占位符；旧模板如果还包含它会校验失败，请删除该 token。模板生成的节点名如果重复，会自动按组追加至少两位序号（`01`、`02`…），例如：

```text
{airport}·{flag}·{region}·{region_en}·{region_code}
→ 樱桃·🇭🇰·香港·Hongkong·HK 01
```

不重复的模板结果不会强行加序号。地区信息仍按节点原名识别；无法归类的地区显示为旗帜 `🏳️`、中文 `其他`、英文 `Other`、缩写 `OT`。编辑订阅时可直接点击模板下方的占位符标签插入到光标位置，预览区会实时显示效果。当前重名编号在同步时完成；订阅之间完全相同名称的节点仍可分别保留在节点管理中，后续生成配置时需要再统一处理或依赖模板中的 `{airport}`。

### 地区识别

地区从节点原名识别，支持常见中文名、英文名、国旗和短代码（例如 HK/JP/SG/TW/US 等）。无法归类的显示为“其他”。

## 策略与分流

“策略与分流”页面管理可复用的策略方案，每个方案包含 `proxy-groups`、`rule-providers` 引用和 `rules`：

- **策略组**：支持原生 `select`、`url-test`、`fallback`、`load-balance` 类型。
  - 可按原生 `include-all` + `filter` / `exclude-filter` / `exclude-type` 自动筛选节点；
  - 支持 `proxies` 显式引用其他策略组，以及 `DIRECT`/`REJECT` 两个特殊节点；
  - 类型参数支持 `url`、`interval`、`tolerance`、`strategy`；
  - 保存前校验重名、循环引用、引用目标不存在、节点被移除、filter 正则语法等问题。
- **一行一个策略组**：每行显示策略组名称、类型、包含的节点/策略组、应用的规则集以及“编辑”“删除”两个按钮。拖动行左侧手柄可调整策略组顺序；顺序会在保存后写入 `proxy-groups`。
- **编辑策略组弹窗分为三段**：
  - **基础数据**：组名、类型，以及该类型的健康检查参数。`url-test` / `fallback` / `load-balance` 都显示健康检查 URL 和检查间隔，`url-test` 额外显示延迟容差，`load-balance` 额外显示负载均衡策略，字段随类型切换显示。
  - **纳入的节点或者策略组**（整段默认折叠，点击摘要展开）：成员不再与节点库中的具体节点绑定，只由动态筛选、嵌套策略组和两个特殊节点构成。
    - **纳入全部节点（include-all）**：勾选后显示 `filter`、`exclude-filter`、`exclude-type` 三项（各占一行）；三项都留空等价于纳入当前全部节点，也可以按节点显示名筛选/排除。取消勾选则不纳入任何节点成员，但仍可以只使用嵌套策略组和特殊节点。
    - **嵌套策略组**：在自己的折叠面板中选择，可嵌套其他策略组形成层级；模板里的香港节点组等使用 include-all 动态规则，不包含固定节点名单。
    - **特殊节点（内置出口）**：`DIRECT` / `REJECT` 与嵌套策略组处于同一成员面板，可直接勾选。
    - 保存的节点来源始终是动态规则（`include_all`、`filter`、`exclude-filter`、`exclude-type`），不会保存具体节点 key；订阅同步后新增/改名的节点由 Mihomo 按名称重新匹配，预览数字只是基于当前节点库的即时统计。后端已禁止向策略组提交显式 `kind: node` 成员。
  - **应用的规则集**：保留原有设计。点击“编辑”后可以直接搜索全部内置规则集，点击搜索结果即可添加到该组，也可在弹窗内上移、下移或移除这个组已应用的规则集。搜索会匹配规则集名称、完整相对路径、behavior、format、说明和源 URL（输入 `category-ai-chat-!cn`、`sky`、`dell`、`deepseek` 等都能找到）；已应用的规则集也会显示为“已应用”而不隐藏。若规则集在当前方案的分流规则里完全不存在，新规则默认插入到规则列表最前方；若已在其他组使用，则添加在该组已有规则之后。取消弹窗不会写回草稿修改。模板预设组（如 AI 服务）完全一样可以继续添加任意规则集。
- **删除策略组会同步清理引用**：删除组时确认弹窗会逐项列出影响范围：具体哪几条分流规则会被删除、哪些策略组的嵌套引用会被清理，以及 `MATCH` 兜底目标会改成哪个组；确认后自动删除指向它的分流规则、其他策略组里对它的嵌套引用。点击“保存更改”后生效。
- **分流规则**：规则列表支持两种形态：`RULE-SET,<规则集 key>,<出口>` 和自定义单值规则，`MATCH` 固定末尾。每个规则卡支持修改出口、`no-resolve`、启用/停用、上移/下移和删除；在规则卡片非控件区域**长按约 0.4 秒后拖动**即可调整顺序（拖动时显示浮动卡片与插入位置指示线，拖到页面上下边缘会自动滚动，`Esc` 取消，松开鼠标后生效），上移/下移按钮保留用于逐条微调。自定义规则默认插入到规则列表最前方，保存方案后生效；顺序仍可在规则页手动调整。只有启用规则实际引用的 rule-provider 才会进入生成配置。
- **自定义规则**：规则页“添加自定义规则”可以按 Mihomo 文档选择常用单值规则类型并填写匹配内容：
  - 域名：`DOMAIN`、`DOMAIN-SUFFIX`、`DOMAIN-KEYWORD`、`DOMAIN-WILDCARD`、`DOMAIN-REGEX`、`GEOSITE`；
  - IP：`IP-CIDR`、`IP-CIDR6`、`IP-SUFFIX`、`IP-ASN`、`GEOIP`、`SRC-IP-CIDR`、`SRC-IP-SUFFIX`、`SRC-IP-ASN`、`SRC-GEOIP`；
  - 端口与入站：`DST-PORT`、`SRC-PORT`、`IN-PORT`、`IN-TYPE`、`IN-USER`、`IN-NAME`；
  - 进程与系统：`PROCESS-NAME`、`PROCESS-NAME-WILDCARD`、`PROCESS-NAME-REGEX`、`PROCESS-PATH`、`PROCESS-PATH-WILDCARD`、`PROCESS-PATH-REGEX`、`UID`、`NETWORK`、`DSCP`；
  - 外部规则集：类型选择 `RULE-SET`，填写 key、规则文件 URL、`behavior`（domain / ipcidr / classical）、`format`（mrs / yaml / text）和更新间隔；系统会先创建自定义规则集，再把引用的 `RULE-SET` 规则加入当前方案。可用来引用其他仓库的规则文件。
  - 后端会校验域名、IP 网段、端口范围、正则等格式；`GEOIP` / `GEOSITE` 需要 Mihomo 具备对应的 GeoIP / GeoSite 数据。`AND` / `OR` / `NOT`、`SUB-RULE` 等逻辑组合规则暂不在表单中支持。
- **域名测试**：“域名测试”标签页可以输入具体域名（也接受带协议的 URL）并提交，按当前策略方案——包含尚未保存的规则修改——的规则顺序模拟匹配，展示命中的规则或兜底 `MATCH`、命中规则出口的策略组，以及按默认成员顺序推导的嵌套策略路径（`select` 取第一个成员并递归进入嵌套组，`url-test` / `fallback` / `load-balance` 的最终节点由客户端运行时决定；路径终点可能是内置出口、默认节点或运行时动态选择组）。域名相关的自定义规则（`DOMAIN`、`DOMAIN-SUFFIX`、`DOMAIN-KEYWORD`、`DOMAIN-WILDCARD`、`DOMAIN-REGEX`）与 `behavior: domain` 的规则集参与判断；规则集内容由服务端下载并解析（`mrs` 使用 `zstandard` 解码，同样支持 `yaml` / `text`），在内存和 `<数据目录>/rule-cache` 中缓存 6 小时，下载使用页面保存或启动参数配置的订阅抓取代理。`IP-CIDR` / `GEOIP` / `ipcidr` 规则集、端口、进程、入站、`GEOSITE` 等仅凭域名无法确定的规则会被跳过并在结果中逐条提示，实际客户端运行时可能先命中它们；域名测试只读取当前草稿，不会修改或保存方案。
- **默认模板**：精简版、标准版、完整版。精简版不含地区组；标准版和完整版都只为当前节点库中实际出现的香港、台湾、日本、韩国、新加坡、美国六个常用地区生成独立地区组。当节点库存在这六个地区之外的节点时，标准版和完整版都会再追加一个 `🏳️ 其他地区节点` 汇总组，不会为英国、德国、法国等再单独建地区组。该组使用 `include-all: true`，`filter` 留空，用 Mihomo 的 `exclude-filter`（内部字段 `exclude_filter`）排除上述六个地区的名称/旗帜/独立代码，剩余节点自然被纳入。所有地区组排在策略组列表末尾。两个版本的区别在于服务分流：完整版额外提供 Gemini、社交、欧美/亚洲流媒体细分、Netflix、Disney+、游戏、云服务、支付、教育等更多策略组及对应规则。升级时已有的完整版方案也会自动移除六个常用地区之外的独立地区组；如某条自定义规则曾指向被移除的地区组，会改投“其他地区节点”。模板创建后即为普通可编辑方案，与模板定义脱离。
- **全量规则集索引**：从 MetaCubeX `meta-rules-dat` 的 `meta` 分支生成并内置了全量 MRS 规则集索引，共 2300 个：`geo/geosite` 下 2039 个域名规则集（`behavior: domain`）和 `geo/geoip` 下 261 个 IP 规则集（`behavior: ipcidr`），包括 `sky`、`dell`、`deepseek` 等不常见条目。索引静态保存在本地并写入 SQLite；生成配置时 `rule-providers` 仍指向 MetaCubeX 的 MRS URL，而不是在控制台保存规则文件内容。ASN 表和 geo-lite 子集未纳入这份规则集选择器。
- **key 与文件名**：不再维护人工 provider 别名，内置规则集的 `key` 直接取仓库内相对路径（去掉 `geo/` 和 `.mrs`），例如 `geosite/deepseek`、`geosite/google-gemini`、`geoip/google`。`geosite` 和 `geoip` 中存在 13 个同名 stem（如 google、telegram、netflix、private），因此需要带目录；这样也比裸文件名更明确。`name` 与 `key` 相同，不再另设显示名，分类字段也不再在界面显示。
- **behavior 与 format**：`behavior` 是 Mihomo 对规则集内容的解释方式：`domain` 匹配域名、`ipcidr` 匹配 IP 段、`classical` 匹配经典规则文本；`format` 是文件存储/编码格式：`mrs` 为编译后的紧凑二进制，`yaml` 或 `text` 为文本格式（MetaCubeX 仓库的 `.list` 就是纯文本列表，对应 Mihomo 的 `text`）。全量内置目录统一选用 `mrs`；界面中只以“域名规则 / IP 规则”等中文标签提示，不再展示分类（category）字段。

策略方案不包含 DNS、Tun、端口等全局参数；这些由“基础配置”维护，“生成订阅”负责组合节点范围、策略方案与基础配置。

## 概览

首页“概览”通过现有接口汇总全部数据：

- **统计卡片**：机场总数（含同步状态摘要）、节点总数、覆盖地区数及代表地区、协议种类及主要协议。
- **地区分布**：按节点库中的 `region` 统计，从高到低展示数量、占比与条形，使用地区旗帜标识。
- **协议分类**：按节点 `protocol` 统计数量与占比。
- **生成的订阅链接**：列出每个生成订阅的名称、说明、节点来源数量、绑定的策略方案/基础配置和订阅链接，支持复制链接、下载 YAML、打开 YAML，以及跳转到“生成订阅”管理。
- 页头提供“刷新概览”；任一接口失败时显示加载错误并提供重试。

## 基础配置

“基础配置”页面维护可复用的 Mihomo 顶层配置片段，不包含节点、策略组、规则集或分流规则。

- **常规运行**：`mixed-port`、`port`、`socks-port`、`redir-port`、`tproxy-port`、`allow-lan`、`bind-address`、`mode`、`log-level`、`ipv6`、`unified-delay`、`tcp-concurrent`、`profile.store-selected`、`profile.store-fake-ip`、`interface-name`、`routing-mark`、`find-process-mode`、`keep-alive-*`、`disable-keep-alive`、`inbound-tfo`、`inbound-mptcp`。
- **认证与局域网访问控制**：`authentication`、`skip-auth-prefixes`、`lan-allowed-ips`、`lan-disallowed-ips`；只作用于 HTTP / SOCKS / mixed 代理端口。
- **DNS**：`enable`、`prefer-h3`、`ipv6`、`ipv6-timeout`、`use-hosts`、`use-system-hosts`、`respect-rules`、`enhanced-mode`、`fake-ip-range`、`fake-ip-range6`、`fake-ip-filter`、`fake-ip-filter-mode`、`fake-ip-disable-mapping`、`fake-ip-ttl`、`default-nameserver`、`nameserver`、`fallback`、`fallback-filter`、`fallback-lazy-query`、`listen`、`listen-routing-mark`、`cache-algorithm`、`cache-max-size`、`nameserver-policy`、`proxy-server-nameserver`、`proxy-server-nameserver-policy`、`direct-nameserver`、`direct-nameserver-follow-policy`。两个 policy 仍用每行 `域名=DNS1,DNS2` 编辑；`fake-ip-filter` 在 `rule` 模式下填写路由规则。
- **Tun**：基础字段、`stack`（system / gvisor / mixed / mips）、`dns-mode`、`dns-hijack`、`device`、`gso`、`gso-max-size`、`inet6-address`、`auto-redirect` 及标记、`iproute2-*`、`route-address*`、`include/exclude-interface`、UID / UID range / 端口 / Android user / package / MAC 过滤、`endpoint-independent-nat`、`udp-timeout`、`icmp-timeout`、`congestion-controller`、旧版路由字段、macOS `recvmsgx`/`sendmsgx` 等。
- **Sniffer**：`enable`、`force-dns-mapping`、`parse-pure-ip`、全局 `override-destination`、HTTP / TLS / QUIC 各自的端口与 `override-destination`、`force-domain`、`skip-domain`、`skip-src-address`、`skip-dst-address`，以及旧版 `sniffing`、`port-whitelist`。
- **GEO 数据与外部下载**：`geodata-mode`、`geodata-loader`、`geosite-matcher`、`geo-auto-update`、`geo-update-interval`、`geox-url`、`global-ua`、`etag-support`。
- **外部控制器与面板**：`external-controller`、`secret`、`external-controller-tls`、`external-controller-unix`/`pipe`、CORS、`external-ui*`、`external-doh-server`；地址留空时不生成控制器字段。
- **其他顶层模块**：`hosts`、`ntp`、`experimental`、`tls`、`iptables`、`advanced` 中的 `ss-config`、`vmess-config`、`tuic-server`、`listeners`、`tunnels`、`sub-rules`、`clash-for-android` 与已弃用的 `global-client-fingerprint`。

页面支持多个命名条目，并按模块折叠：DNS、Tun、Sniffer、NTP、IPtables 有启用开关，关闭时自动收起且不显示子字段；启用后可手动折叠/展开。其余低频模块也支持折叠。`tuic-server`、`listeners`、`tunnels`、`sub-rules` 使用 YAML/JSON 文本编辑并用安全解析器读取；列表类字段按每行一项填写，保存时解析为数组；端口列表支持逗号、空格或换行分隔以及端口范围。后端校验端口、数字范围、CIDR、IP/MAC、域名、范围字符串、Mihomo 枚举、URL、Hosts 映射和高级 YAML 结构等。

默认提供一个“默认配置”：`mixed-port: 7890`、`mode: rule`、`log-level: info`、fake-ip DNS（阿里 / 腾讯 DoH）；`port` / `socks-port` 默认 0（不启用），Tun、Sniffer、NTP 默认关闭。Windows/macOS 启用 TUN 通常需要管理员权限，因此不会默认开启。

生成订阅时，空字符串、空数组、空对象会被视为“未填写”并省略，不会写入 YAML，因此不会用空值覆盖 Mihomo 自带的默认项。例如 `fake-ip-filter` 留空时不会输出，内核会使用自带的 Windows 联网检测例外。布尔值 `false` 不是空值，会按字段原意保留；数值 `0` 仍按字段含义处理（如端口 0 表示不启用，`cache-max-size: 0` 等价于内核默认 4096）。代价是界面上的空列表无法表达“显式清空一个内核默认非空的列表”；需要覆盖默认项时应至少填写实际条目。

`base_configs.to_mihomo_config()` 负责把基础配置转成 Mihomo 顶层字段，但不生成 `proxies`、`proxy-groups`、`rule-providers`、`rules`；`proxy-providers` 也仍属于尚未实现的独立代理集合能力，不在基础配置页内。

## 生成订阅

“生成订阅”页面按条目列表展示可命名的发布条目：

- 点击页头“新建生成订阅”打开抽屉表单；填写名称、说明，选择策略方案、基础配置和节点来源后点击“创建生成订阅”，保存成功会关闭表单，新条目出现在列表中；
- 点击条目主体或键盘聚焦后按 Enter / 空格打开编辑抽屉；可修改名称、说明、绑定与节点来源，保存成功后关闭抽屉并刷新条目；编辑已有条目时，抽屉底部还会异步显示服务器已保存配置的节点/规则统计与完整 YAML 预览；
- 条目卡片提供复制链接、下载 YAML、打开 YAML；删除操作位于编辑抽屉底部并带确认提示；
- 选择一个或多个订阅来源；生成时读取这些订阅当前的全部节点；
- 绑定一个策略方案和一个基础配置；
- 对 YAML 1.1/1.2 可能被解读为数字的字符串自动加引号，例如 REALITY 的 `short-id` 值 `4711e3` 会输出为 `short-id: '4711e3'`，避免被 Mihomo 的 YAML 解析器当成科学计数法数字；
- 组装完整 Mihomo YAML：基础配置顶层字段 + `proxies` + `proxy-groups` + `rule-providers` + `rules`（含 MATCH）；
- 只写入启用的规则与实际引用的 rule-provider；
- 将基础配置里的手动 `proxy-server-nameserver-policy` 与所选订阅的 `dns_policy_json` 合并；同一域名解析器不一致时报冲突并停止生成；
- 为每个发布条目生成不可预测的 token 和公开订阅链接 `/sub/<token>`；链接在每次请求时读取最新节点/策略/基础配置，不需要重新保存即可跟进订阅同步；
- 页面提供复制链接、下载 YAML、打开 YAML；`/sub/<token>` 不需要登录，`?download=1` 作为附件下载。

订阅 token 等同于节点配置的访问凭据，链接会暴露节点连接信息，请不要公开分享。删除发布条目后旧链接返回 404。策略方案或基础配置仍被生成订阅引用时，不能直接删除。

## 当前目录

```text
console/                  控制台静态前端（HTML/CSS/ESM）
  index.html
  styles.css
  app.js
  api.js
  base-config-schema.js
  vendor/                 前端 YAML 解析库
subloom_console/          Python 后端包
  auth.py                 密码哈希与会话
  db.py                   SQLite 初始化和连接
  fetcher.py              服务端订阅抓取（UA、代理、重定向校验）
  nodes.py                非法节点过滤、节点去重、重命名、地区识别
  policy_catalog.py       内置规则集目录、服务组模块和三套策略模板
  policies.py             策略方案、策略组、规则集校验、解析与 YAML 预览
  base_configs.py         基础配置条目校验、CRUD 与 Mihomo 顶层片段转换
  deliveries.py           生成订阅 CRUD、完整配置构建与公开 token 解析
  rule_catalog_sync.py     定期从 MetaCubeX 刷新规则集目录索引
  meta_rules_index.json   内置的全量 MRS 规则集路径索引（离线回退）
  subscriptions.py        订阅 CRUD 与同步服务
  server.py               HTTP API 与静态资源托管
serve.py                  启动入口
.github/workflows/        GitHub Actions（测试 + GHCR 自动构建）
Dockerfile                Docker 镜像构建
docker-entrypoint.py      容器入口：准备 /data 权限并降权运行
docker-compose.yml        拉取 GHCR 镜像的 NAS / 服务器 Compose
.env.example              Compose 环境变量示例
.dockerignore             Docker 构建上下文排除规则
.data/                    SQLite 数据库（不提交）
data/                     Docker Compose 数据目录（不提交）
web/                      上一版静态配置生成器原型（不再是主入口）
extract_subscription.py   旧版命令行 DNS 提取器
tests/                    Python 单元测试
tests-js/                 JS 单元测试
```

## API 概览

除健康检查与登录外，接口均要求会话 Cookie：

- `GET /api/health`
- `POST /api/auth/login` / `POST /api/auth/logout` / `GET /api/auth/me`
- `GET /api/meta`
- `GET /api/subscriptions` / `POST /api/subscriptions`
- `PUT /api/subscriptions/:id` / `DELETE /api/subscriptions/:id`
- `POST /api/subscriptions/:id/sync` / `POST /api/subscriptions/sync-all`
- `POST /api/subscriptions/:id/dedupe`
- `GET /api/nodes`
- `GET /api/policies` / `POST /api/policies`
- `GET /api/policies/:id` / `PUT /api/policies/:id` / `DELETE /api/policies/:id`
- `GET /api/policy-templates`
- `GET /api/rule-sets` / `POST /api/rule-sets` / `DELETE /api/rule-sets/:id`
- `GET /api/base-configs` / `POST /api/base-configs`
- `GET /api/base-configs/:id` / `PUT /api/base-configs/:id` / `DELETE /api/base-configs/:id`
- `GET /api/deliveries` / `POST /api/deliveries`
- `GET /api/deliveries/:id` / `PUT /api/deliveries/:id` / `DELETE /api/deliveries/:id`
- `GET /api/deliveries/:id/preview`
- `GET /sub/:token`（无需登录；`?download=1` 附件下载）

API 返回的节点数据只包括名称、协议、地区、来源机场、服务器、端口、UDP 标记和用于策略成员引用的 key，不包含密码、UUID 等原始凭据。策略预览只返回生成的 YAML 片段，不返回节点原始凭据。

## 测试

```bash
.venv/bin/python -m unittest discover -s tests -v
node --test tests-js/*.test.mjs
```

## 后续阶段

- 策略增强：rule-provider 文件自托管/定时更新、逻辑规则与高级规则文本、节点/域名命中测试、relay 链式代理
- 账号与安全增强：界面内修改密码、CSRF 细节加固、HTTPS 反代部署说明
- 订阅自动定时刷新

## 旧版原型

`web/`、`extract_subscription.py` 与 `tests-js/` 是上一阶段验证 DNS 例外提取和单页 YAML 生成的原型，保留用于后续复用配置构建与 DNS 处理逻辑；当前 `serve.py` 已切换到 `console/` 控制台。
