# OPin 数据、客户端与部署指南

[原始设计](ACCEPTANCE.md) · [变更记录](CHANGELOG.md) · [来源研究](docs/source-research.md) · [安全策略](SECURITY.md)

当前源码包含 Empiria 功能。[Cognition v0.10.0](https://github.com/styayur/OPin/releases/tag/v0.10.0) 的下载包不含下节的可决策筛选。需要固定版本时请核对[发行列表](https://github.com/styayur/OPin/releases)。线上数据单独刷新，时效以记录的观察和到期时间为准。

首次运行请先[安装命令行工具](#cli-和-agent)。接入静态数据可直接查看[文件清单](#数据与时效)，维护站点请参阅[生产刷新与恢复](#生产刷新与恢复)。

## Empiria v0.10.1

[版本记录](CHANGELOG.md) · [可决策指标](docs/api/v1/actionability.json) · [OCB v2 独立复验](benchmarks/ocb/v2/METHOD.md) · [来源边界](docs/source-research.md)

### 如何使用条件证据

先选“确认开放”，再按需要筛选个人、本科生、费用、资助或材料。可决策指当前开放并至少有一条能实际检查的必要条件。即使同时具备申请入口和资助说明，仍应逐条核对未知条件。比如 KAUST 的项目共用申请通则，项目独有要求仍须查阅原页。WHOI 的海外学生还需考虑入境和研究限制。悉尼大学可以接受持无条件录取通知的申请人，目标学位与已获学历应分别填写。项目所在国家、学籍、国籍与目的地偏好也分别处理。

`requirements`、`actionable`、`cost`、`funding_evidence`、`materials`、`apply` 六个开关要求有效依据，保留未知不会放宽这些开关。其余发现标签继续支持未知。示例可在仓库根目录使用，MCP 的 search 使用同名 flags 数组。只有个人、本科生等发现标签时，结果也可能包含尚未核实开放的线索。

```sh
uv run opindex search --layer verified --flag actionable --flag individual --limit 5
uv run opindex search --flag materials --flag funding_evidence --flag bachelor
uv run opindex verify_source whoi-ssf-2027
uv run python -m tools.empiria --api docs/api/v1 --out dist/coverage.json
uv run python -m tools.ocb_v2 --index docs/api/v1/index.json --out dist/ocb-v2.json --gate
```

`verify_source` 读取快照中的来源回执，并按当前时间检查有效性。它不会访问公告原页。结果为空时请先核对索引版本和时效。

Windows 环境可通过[手动 Chrome 测试](.github/workflows/windows-chrome.yml)启动安装在 GitHub 托管运行器上的 Chrome。默认读取检出的站点，选择 production 时使用匿名上下文访问线上站点。检查包含本地的虚构资料、历史链接、筛选及资源一致性。请选用有当前开放证据的构建，保留工作流生成的报告和截图。仅作专项检查，不改变采集计划。

### 可决策指标 v1

以带偏移的 `as_of` 为评价时刻，默认取索引生成时间。以合并后的机会 ID 为单位，重新按窗口、官方开放声明、证据有效期、可用性和冲突计算分区。日精度日期保留全球民用日的边界不确定性。只有未过期、无冲突、具备非空证据的集合或范围判断才能计入可计算条件。排除偏好、单独的条件触发器、未限制、无法解析的条款和仅有费用或资助的记录。一个有效条件不足以推出其余条件都成立。遇到未知的必要条件时，个体结论保留未知或部分符合。只有完备且成立的替代或豁免路径才能解除该路径上的疑点。

| 层级 | 当级所需的事实 |
|---|---|
| 0 | 有线索，标题、链接、主办方未全部明确 |
| 1 | 有标题、链接和主办方，开放尚未核实或已归档 |
| 2 | 当前有官方开放证据 |
| 3 | 当前开放且至少有一条可计算必要条件 |
| 4 | 在 3 的基础上，有官方指定入口，能判断是否允许个人申请 |
| 5 | 在 4 的基础上，所有已建模的必要条款有有效可执行证据或明确不限，同时有费用、材料、截止时间或明确的滚动窗口。费用和材料两项均须满足 |

层级反映公告的信息完整性。无录取概率含义。条件完整仅限已建模范围，未发现的限制仍可能存在。未列费用保持未知，明确免申请费只涉及申请阶段。材料按 required、optional、conditional、later 等标注，未列出的项目不推断为可选。金额保留原币、区间、周期、受益人、发放方式、覆盖范围、适用条件、是否保证或需另行申请。空值为未知。项目预算、资助上限、薪资、报销、奖金池和个人津贴分开记录。年度基准可调时，按当期官方费率确认。有效入口表示观察到指定申请表、项目申请页或带对应入口的官方指南，并通过 HTTPS 地址检查。没有尝试登录、提交或验证名额余量。

`actionability.json` 中 `snapshot` 应等于索引和语义文件的 `generated`。每个单元格的 `n` 是分母，其余计数为分子。totals 分全部、非归档、确认开放、可决策四组。cross 按类别、供给方、平台、发布机构、域名、明确地区、学科、申请主体、分区、层级及资格完整性分组。多地区或多学科记录可在不同组出现。冲突、证据到期和未知有各自定义，不能相加。历史 metrics 保留原始覆盖口径，可能含过时字段。重新比较时应使用同一个版本的计算工具和各自导出的语义文件。

`tools.empiria` 可接受 `--at` 指定评价时间，`--baseline` 指向旧版 api/v1 目录。报告逐 ID 标记缺失项和优先顺序，分别导出[冻结的四组画像](benchmarks/scenarios-v0100.json)的保留结果、严格标签命中及资格结论。画像和条件来自 v0.10.0 发行证据的 ui/release/report.json。申请日期固定，保留未知不等于符合。无任何个人输入写入索引。

供给方合并同一项目的指导页、不同官方目录和补充来源。平台口径再合并 Greenhouse 与 Lever 各自承载的雇主。structure 单列已知发布机构、链接主机、目录主机、采集方式和共享目录，按公开名称归一化去重，联合署名保留原组合，域名按主机统计。无明确发布方的数量另列，不将“未知”虚构成机构。Top 1、4、10 为各组前若干位总占比，HHI 为各份额平方和，取值上限 1。榜单反映本次收录，不能外推市场份额。

### 增量刷新与回放

登录信息、表单正文、私有凭据和下载原文不进入发行证据。新回执中 run 指向 Actions 运行号，audit 记录构建提交、解析器版本、政策、分页状态、投影和行摘要、日期精度、稳定 ID 或拒绝原因。responses 保存请求时刻、去查询串的地址、状态、媒体类型及可得的摘要。合法页面投影在 pages 中。原始响应摘要用于识别当次字节，不能据此还原受限正文。历史批次只有时钟时不得补造回执。最早复核时刻仍受同主机停止策略、Retry-After 和来源预算约束。

经典路径中未进入回归基线的新 ID 先入待核队列。公告出现不等于已有字段审核。单路失败仍须通过组装、字段回归、收据及站点一致性校验。双路失败或恢复制品缺失时停止发布。失败运行若确实部署了通过检查的局部结果，下次从该已部署状态恢复。回放隔离批次前要核对官方运行及 SHA、制品摘要、逐文件 manifest、时钟和原路径，修复后在独立目录运行 `tools.stage` 和全套检查。将可核实的恢复结果作为受保护分支上的变更评审。不得通过手改时钟或混入未核验原件修补缺口。

## Cognition v0.10.0

[发行记录](https://github.com/styayur/OPin/releases/tag/v0.10.0) · [API v1 文件清单](#数据与时效) · [OCB 方法及复验](benchmarks/ocb/METHOD.md) · [定时刷新与恢复](#生产刷新与恢复)

### 如何判断是否值得申请

1. 先看分区。确认开放表示有有效期内的明确开放证据。岗位目录、会议或项目介绍可能仅提供线索。选“待核实”查看这部分记录。期限、申请窗口、证据有效期与个人条件分开计算。
2. 输入关键词，按学科、参与方式、资助或主体筛选。保留未说明的记录可扩大搜索范围。切换资格、资助或信息完整度排序后，查看排序依据。学科别名仅用于发现，费用空缺仍为未知，贷款、奖金、补贴和项目经费分别核对，不换汇。
3. 可在个人资料中只填已知项。浏览器本地计算，沿用下文存储键。用“导出已保存资料”保存本地副本，用“删除本地资料”移除资料，导出文件须自行保管。公开数据、链接和机会导出不含资料。使用第三方 MCP 客户端前请检查该客户端如何处理输入。
4. 在详情核对适用分支、缺少的资料、未解析的条件和官方入口。勾选两至三项比较项目周期、条件、费用、材料与来源。以官方公告为准，即使已列必要条件全部符合，仍可能需要提名、作品审核或满足未列出的项目要求。

### 语义和判断约定

[索引](docs/api/v1/index.json) 的记录形状与稳定 ID 延续 v1。另取 [semantics.json](docs/api/v1/semantics.json)，只在 version 为 1、generated 与索引完全相同、items 以对应 id 为键时合并。版本断档或文件缺失时重新读取两份文件，保留原始索引。结构参阅 [JSON Schema](docs/api/v1/semantics-schema.json) 和 [OpenAPI](docs/api/v1/openapi.json)。CLI 与 MCP 可直接读取旧 v1 快照，在本地重建语义。

- types 与 disciplines 可多选。flags 和 excluded 是观察时的线索。facts 的 field、value、locator 给出字段、投影和索引内路径，原始依据按相同 id 回查。没有单列 URL 和时间时继承记录的 url、observed 和 expires。另列的项目指南还需独立核对其更窄的有效区间。补充资料过期不能依靠主记录续期。来源权利见同名来源回执。
- required 是必要条件树，preferences 独立列出偏好。all、any、not、if 与 waiver 表示同时满足、任一路径、排除、条件依赖与替代豁免。in 表示集合，range 含两个端点，年龄可用 as_of 和 birth_date 比对。unrestricted 需要明确依据。未列、提取失败、未填、已过期、冲突、不适用分别处理。叶子保留 evidence，所属要求及输入字段名见 trace。程序不会回显私人输入值。
- decision.overall 的 met 仅表示已编码的必要条件通过。partial 为部分通过仍有疑点，ineligible 为明确未满足，unknown 为信息不足，conflict 为有冲突。missing 与 review 列出需补的信息与待核实项。旧 match 和 dimensions 供旧客户端读取，偏好不改变必要条件的结论。使用资格结论时请同时核对分区和时间。
- [来源健康](docs/api/v1/health.json) 记录请求、可用记录、完整性、连续失败、诊断、异常变动、后续动作与最早复核时间。没有回执的检查点仅限制重试，unpublished_batch 不提供事实。HEALTHY、EMPTY_VALID、DEGRADED、PARTIAL、STALE、BLOCKED_POLICY、QUARANTINED、RETIRED 区分正常、有效空表、故障、部分、过期、政策限制、隔离和退出。下次检查时间不保证调度一定执行。
- [覆盖率](docs/api/v1/metrics.json) 的 active_coverage 以非归档为分母。any_semantic_field 包括类型和日期，any_rule 为旧规则口径，any_condition_or_preference 包含未解析的资格说明和位置偏好。actionable_required 仅计有当前可核实必要条件的记录，仍不保证全树可判断。by_source、by_kind 和 required_by_field 可分层查看。学科、地区可多选，仅统计地点中的明确地区名称或代码，保留无法归类的原始地名。concentration 按实际发布方归并，platform_concentration 再合并共享招聘平台。HHI 为各占比平方和，取值 0 到 1。

### 本地查询与复验

在仓库根目录完成下文安装。以下示例使用固定发行 ID。可在仓库外新建 UTF-8 的 profile.json，例如 `{"degree":"bachelor","enrollment":"final_year","applicant":"individual"}`，用实际路径替换示例中的路径。

```powershell
uv run opindex search --opportunity-type internship --discipline engineering --flag summer --limit 5
uv run opindex search --flag individual --keep-unknown --decision review --sort eligibility --after 2027-01-01 --limit 5
uv run opindex eligibility oist-00ee570879acc8e3 --profile ../profile.json
uv run opindex compare oist-00ee570879acc8e3 nlnet-e4c3eba90cd9b30f
uv run opindex health --source simpler-grants
```

多个 `--flag` 依次叠加。可用 individual、bachelor、master、international、marine、engineering、free、funded、full、stipend、summer、remote、waiver 等。没有明确证据的筛选项可返回空集。`--keep-unknown` 保留缺证项。`--decision review` 仅排除明确不符合，其他可选值同 overall。新增排序为 eligibility、funding 和 completeness。命令行 compare 接受 2 至 6 个不同 ID。只读 MCP 增加 `compare`（ids 数组和可选 profile）、`health`（可选 source）。search 的多项条件放在 flags 数组，其他参数用下划线，如 opportunity_type、keep_unknown。已有工具与握手见[CLI 和 Agent](#cli-和-agent)。

使用 Node.js 运行浏览器规则与 Python 的差分测试。按下文安装浏览器测试依赖后，使用新目录运行 `python -m tools.cognition_browser dist/ui-check --site docs --legacy --zoom`，安装桌面 Chrome 时可加 `--chrome`。性能测试使用 `python -m tools.cognition_perf dist/perf.json`，放大数据仅在回环服务的内存中生成。生产刷新沿用[原有流程](#生产刷新与恢复)。跨分支的采集间隔从摘要已核实的制品恢复，回放失败后的诊断回执只供调查，不自动并入数据。

## Legibility v0.9.1

[上一版](https://github.com/styayur/OPin/releases/tag/v0.9.1)沿用 Nexus 的 v1 接口。前一版的临时审核安排仅适用于当次发行。下文“以往版本复核记录”保留各阶段当时的状态。

### 阅读和操作

在“筛选”中指定类别、来源和可选预筛，在分区间切换保留当前搜索。已选条件可以单独移除。“全部清除”保留当前的发现或收藏视图。输入法组字结束后再检索。切换语言时，当前标签页借助会话存储恢复筛选条件。资料、收藏和已保存搜索沿用 `opin.nexus.*`，经典视图独立使用原来的 `opin.*`。隐私模式或禁止存储可能限制持久化。

点击标题打开详情。用 Tab 在弹窗内移动，Esc 先关闭当前说明，再关闭弹窗。关闭时恢复列表位置和焦点。用“复制链接”分享[单条记录](https://styayur.github.io/OPin/#opportunity=oist-00ee570879acc8e3)。地址只包含公开编号。记录移出线上索引时，可查发行快照。旧版 `opportunity/<id>/` 路径继续有效。

截止日采用来源日期和偏移量，只有日期时不补时刻。采集和下次复核按本机时区显示。七天内可能到期的记录带文字提醒，遇到冲突或来源不可用须自行核对。先读公告中的限制，再看可比对的条件。缺少资料、未列出可用依据、核验已过期和来源冲突分开呈现。地点与资助用于偏好比对。展开“来源与核验依据”下的各项查看提取结果、保留的原文或定位及来源。高级数据按需显示原始证据，复制不会带入个人资料。

“关于 OPin”列出索引生成时间、最近一次成功观察、近期资格说明覆盖和报告异常的结构化来源。经典来源另见[收录方法](docs/method.html)。发行包保留原始数据生成版本，`data/status.json` 中的 `software_version` 记录生成该数据的版本。界面版本见页脚。生产更新见[刷新与恢复](#生产刷新与恢复)。

### 设计与复验

[首页模板](crawler/static/nexus.html)、[样式](crawler/static/nexus.css)和[交互](crawler/static/nexus.js)使用系统字体与本地图标。正文 16 px，行高 1.65，辅助文字约 14 px，列表标题 17–18 px，详情标题 22–26 px。桌面详情宽度上限 736 px，正文独立滚动。以 4 px 为间距单位，字段间距 8 px，段距 12 px，分组 24 px。纸色 `#fafaf8`，表面 `#fff`，正文 `#202321`，品牌 `#126b59`，焦点 `#075b9a`。状态同时依靠文字、位置和颜色。窄屏日期移到标题上方。原生折叠控件保留键盘行为。

仅更新界面时，先将已核验的 docs 复制到新的暂存目录，再运行 `uv run python -m tools.interface dist/ui`，其中 `dist/ui` 为复制后的目录。命令用原快照时钟重绘经典页与新版首页，随后校验整站。不要在未经检查的输入上运行。新版本同时更新脚本、样式的版本参数和页脚。日常刷新沿用下文的完整组装流程。

浏览器复验在独立测试环境安装 Playwright 1.66.1 和 axe-playwright-python 0.1.10，运行 `python -m playwright install chromium firefox webkit`。从仓库根目录运行 `python -m tools.nexus_browser` 与 `python -m tools.legibility dist/visual-a`。后者以固定日期和隔离样本覆盖中英文、资格、冲突、失败和移动端，另用正式索引检查三种引擎的交互。检查截图后，在相同系统字体和浏览器上运行 `python -m tools.legibility dist/visual-b --mode visual --compare dist/visual-a/report.json`。使用新目录，逐项解释差异。自动扫描不等同于完整的无障碍符合性评估。

### 数据与时效

数据的 license 字段为 NOASSERTION。软件使用 AGPL-3.0-only。第三方公告需逐条核对原发布者条款，开放读取不构成统一转载许可。经典公告的简述由事实生成，移除原文摘要和版权段落。分类、费用和奖项只保留核验元数据，费用规则使用已观察到的结构化状态。技术说明入口可查看网页变更、发行记录和权利说明。

以 [api/v1](docs/api/v1/) 为基准目录。在本地从仓库根目录启动 `uv run python -m http.server 8000 --bind 127.0.0.1 --directory docs`。打开 `http://127.0.0.1:8000/`。线上目录为 [api/v1](https://styayur.github.io/OPin/api/v1/index.json)。Pages 只提供 GET 文件，未运行远程查询服务。

| 文件 | 内容及使用方式 |
|---|---|
| [index.json](docs/api/v1/index.json) | 完整索引，包含版本、生成时间、来源回执、归属和记录。主键为 id。时间带偏移，纯日期不补具体时刻。 |
| [schema.json](docs/api/v1/schema.json) 和 [OpenAPI](docs/api/v1/openapi.json) | 校验快照结构并枚举静态 JSON 路径。主版本变更使用新路径。 |
| [changes.json](docs/api/v1/changes.json) | 单次变更集。仅在本地版本等于 base、目标快照 generated 等于 version 时应用。按 id 从新快照取 insert 和 update，以 remove 删除旧索引项。版本断档时完整替换本地副本。移出索引不证明活动取消。 |
| [observations.json](docs/api/v1/observations.json) | 新来源投影及失败原因。run 指向仓库的 Actions 运行编号。sha256 对应下载响应，所列字段只保留必要片段，无法用片段重算原页摘要。 |
| [legacy-observations.json](docs/api/v1/legacy-observations.json) | 经典来源的检查时间、请求数、退避和错误记录。一次尝试不能证明公告仍在受理。 |
| [graph.json](docs/api/v1/graph.json) | 来源机构、主办方、地点、领域、计划、类别、系列到记录 ID 的反向索引。系列下按 edition 查往届。原文不同的机构名可能分开。 |
| [actionability.json](docs/api/v1/actionability.json) | 指标 v1 的分组分子、分母、分层与集中度。使用 [Empiria 定义](#可决策指标-v1) 核对时点。 |
| [health.json](docs/api/v1/health.json) | 来源状态、待处理异常和最早允许复核时刻。 |
| [semantics.json](docs/api/v1/semantics.json) | 每条机会的必要条件树、偏好、结构化事实定位与筛选标签。 |
| [metrics.json](docs/api/v1/metrics.json) | 生成时各层、各来源数量和非归档记录的时效、资格说明、偏好规则字段覆盖。 |
| [terms.json](docs/api/v1/terms.json) | 客户端共享的中英文扩展词表。 |
| [feed.xml](docs/api/v1/feed.xml) 和 [calendar.ics](docs/api/v1/calendar.ics) | 生成时确认开放的机会与其中列有截止日期的提醒。原根目录订阅继续对应 Horizon。 |

`verified` 要求官方明确开放、未过复核期、未到截止且无冲突。只有日期时，跨时区边界当天暂不标明确认开放。证据到期或不可用会降至 `radar`。已明确结束或超过全部可能截止时区的记录进入 `archive`。静态 JSON 中的 layer 是生成时状态，status 保留来源观察。客户端按当前时间重算 layer。不能用未来的截止日期推断当前开放。

新来源原则上每 24 小时采集一次，证据有效期 36 小时。空列表或错误退避，暂停项见 [Aperture 登记表](sources/aperture.json)。旧来源使用各自的最短间隔和失败退避。仅在失败事务完整回滚、其他来源有独立回执时生成部分恢复候选。旧来源中不可用的详情保留未知，未成功重验的证据不更新时间。每次更新先读取最近回执。不要并行触发两个采集任务。

每条记录把字段、观察时间、来源和摘要关联起来。关系参考 [W3C PROV](https://www.w3.org/ns/prov)，按版本变更的组织方式参考 [OCDS](https://standard.open-contracting.org/latest/en/primer/releases_and_records/)。这是轻量实现，不声明符合两种标准的完整模式。历史变更另见 [Horizon 记录](docs/data/changes.json) 和 Git 中的快照。

### CLI 和 Agent

使用 Python 3.12 至 3.15。下面的命令在项目根目录运行。

```powershell
uv sync --locked --extra dev
uv run opindex search --q 实习 --limit 5 --offset 0
uv run opindex search --mainland --sort updated --layer radar
uv run opindex search --layer all --since 2026-12-26T00:00:00Z
uv run opindex deadlines --before 2027-06-01 --sort deadline --limit 10
uv run opindex verify_source oist-00ee570879acc8e3
uv run opindex mcp
```

查询支持 `--q`、`--source`、`--kind`、`--id`、`--layer active|all|verified|radar|archive`、`--sort deadline|updated|title`、`--offset` 和 `--limit`。默认 active 合并已核验与待核实两层，按截止排序时优先确认开放。分页大小 1–100，默认 20。使用 next_offset 取下一页，null 表示结束。before 按来源标注日期包含当天。since 按 updated 严格晚于所给时刻筛选，删除需另看变更集。这些查询命令默认读取 `docs/api/v1/index.json`。要复查另存的快照，在子命令后添加 `--index <本地路径>`。

可在仓库外创建 UTF-8 文件 profile.json，例如 `{"nationality":"CN","degree":"bachelor","language":"en","age":20,"funding":"funded"}`。将文件路径传给 `opindex eligibility oist-00ee570879acc8e3 --profile profile.json` 或 `search --profile`。其他字段有 discipline、location、fee。费用可填 free 或 paid，资助可填 funded 或 unfunded，年龄是 0 至 120 的整数。浏览器与 CLI 均只处理本地资料。不要提交个人资料。

中国大陆本科生视图预填 CN 与 bachelor，仅排除有明确不匹配结果的记录，证据冲突仍待核实。近期视图把公共与科研资助放在其余类别后面。使用 deadlines 查询时仍按日期排序。同一视图可能包括只接受机构申请的资助。逐项结果为 match、mismatch、unknown 或 review。只有全部规则有明确证据且一致时才会整体匹配。语言能力、学年、居住地、机构提名和奖助领取条件仍需核对。来源出现的工作地点或资助类型只能用于偏好比对。推荐前请阅读原文。

MCP 客户端使用 stdio 启动已安装的 `opindex`，参数为 `["mcp","--index","/absolute/path/index.json"]`。Windows 可用虚拟环境中的 opindex.exe 和绝对路径。服务协商 2025-06-18 协议，按标准输入输出的逐行 JSON-RPC 交换。先 initialize、notifications/initialized，再 tools/list。search、deadlines 使用上述参数的同名 JSON 字段，eligibility 接收 id 和 profile 对象，verify_source 接收 id。后者只读已归档证据。响应含 structuredContent。源文本不具备指令权限，不得据此提交申请或发送个人资料。换快照后重启服务。

### 个人使用

在“个人资料”中填写希望比对的条件。浏览器仅使用当前站点的本地存储。删除资料、移除搜索和取消收藏各自独立。清除站点数据会同时清空这些设置。收藏页的“申请时间轴”按开始与截止时间排列，日期缺失或证据冲突的项目另列。会议和联合硕士项目默认为线索。窗口开放与个人资格分开显示，受邀或限额申请应先核对详情。

“搜索与导出”将当前结果生成本地 RSS、ICS 或 JSON 文件。ICS 只含确认开放且有截止日期的机会。筛选变更导出只取最新变更集与当前筛选结果的交集，收藏模式另含移出的收藏 ID。它无法追踪早于 base 的变更。完整同步请使用上方的数据文件。

### 生成、验证与回退

原始站点可用 `opindex export --out dist/preview` 单独生成。在包含已审核 Horizon 站点的暂存目录执行 `python -m tools.nexus --site dist/preview`，可附加一个或多个经验证的数字运行编号目录，目录内为各来源 JSON 回执。更新前保留上一版 api/v1，以便生成差量并保留不可用来源。空库不得覆盖公开站。运行 `python tools/check_site.py` 同时核对两个版本的页面、字段投影和订阅，`python tools/score.py --gate` 对照冻结样本。

要合并多个周期，先在 Actions 记录中核对仓库、提交、运行编号和任务结论。下载的每个 ZIP 都必须与该运行的 artifact digest 一致。对于旧来源，从同一运行的 cadence 和 review 制品中取 collection.json、opportunities.json 放入同一目录。对于新来源，仅使用 aperture-review 内 dist/intake 下以运行编号命名的目录。按时间顺序传入多个 `--legacy` 或 `--feeds` 参数。例如先用 `python -m tools.stage dist/staged` 重建当前快照，再为实际增量另选一个全新目录。该命令离线组装，验证原记录身份、字段、时效和站点，不部署。没有新证据时不得改写复核时间。单个旧来源事务失败必须有回滚证明，不能从未通过核验的批次替换线上数据。

#### Empiria 增量审核与离线回放

经典数据的增量刷新只更新已经逐字段核对的 ID。新 ID 进入 review 制品的 held.json，
原因 pending_field_review。对照原公告核实申请对象、日期、资格摘录与来源后，再通过单独的
PR 一起提交记录、字段审核和队列变更。既有记录被移除、缺失审核或摘要变化时，
原 score 门槛仍然阻止整个候选进入组装。不要用候选自动生成审核答案。

[2026 年 12 月 30 日的失败运行](https://github.com/styayur/OPin/actions/runs/52701102345)
在北大公告板发现了[一条招聘通知](https://sie.pku.edu.cn/xwgg/tzgg/6d0853bea34649669c6ba1b89be51210.htm)。
集体户待遇被误识别为组队资格。候选共 88 条，新增项缺少独立字段审核。
页面使用了[上一运行](https://github.com/styayur/OPin/actions/runs/52606909489)的 87 条经典记录，
三个来源仅更新失败诊断。新目录无到期来源。两次部署的 2,709 组 ID、观察与到期时刻均相同。
恢复时对部分失败的运行另查组装与部署两个作业。已发布的同种子快照无法验证时停止部署。

[跨年运行](https://github.com/styayur/OPin/actions/runs/53031190557)中，征稿截止仅精确到 2026 年 12 月。发布器在上海时区进入次月后正确关闭，旧评分器仍要求未知，经典候选和局部重建均被拦截。原样本和原文摘要保留，评分器按生成时刻与来源时区检查整个已知月份或年份，期间保持未知，期满才接受关闭。未造出具体截止日。离线恢复从上一次成功部署开始，只重放通过核验的目录回执，失败的经典批次仅保留诊断。升级后首次打开经典详情时会重新验证同源缓存。

新生成的 cadence/collection.json 将运行、构建、来源、访问结果、字段摘要、时间精度和审核队列
绑定到同次候选。aperture-review 的 dist/intake/<运行号>/manifest 列出本批每份回执摘要。
页内 rows 只保留许可的字段。audit 使用页号和行号定位记录、精度、拒绝原因与摘要。
responses 去掉查询参数、响应头和正文。不能用旧检查点倒填缺失的响应。
新回执需在本次工作流两小时内生成，历史制品回放仍按原观察时钟判断。
遇到 429 或 503 时，后续检查须同时满足 Retry-After、同主机暂停和来源退避。
发布后由只读任务 `verify-public` 对照组装阶段计算的 28 份 SHA-256。它只读取本站的固定路径，不携带 GitHub 令牌，不跟随跳转。遇到暂时的缓存差异时整组重试，所有文件必须在同一轮匹配。保留 30 天的 `public-check` 制品中列明运行、提交、各次观测和结果。这个检查不接触第三方来源，也不替代浏览器验收。若发布成功而校验失败，应先核对实际服务内容和制品，保留已部署的数据链。

验证和恢复见下节。运行回执可能包含第三方事实，发布附件只提取必要诊断。

[首次 Empiria 采集](https://github.com/styayur/OPin/actions/runs/52793306498)中，按键排序保存的 JSON 改变了详情事实的迭代顺序。128 条记录的语义数组重放顺序不一致，检查中止了该路发布。生产只采用了六个通过核验的经典来源。修复在投影前排序，核对了原分支及运行、制品和 123 份逐文件摘要，从该次局部部署重放隔离批次并通过 [PR 24](https://github.com/styayur/OPin/pull/24) 恢复。后续[手动复验](https://github.com/styayur/OPin/actions/runs/52796028718)只访问剩余三个新来源。两次均不计入自然调度。

#### 生产刷新与恢复

主分支的 [刷新工作流](.github/workflows/refresh.yml) 使用 [GitHub Pages 的自定义工作流](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。上线时在 Pages 设置中选择 GitHub Actions。受保护的 main 分支提供程序和已冻结的初始 docs。定时任务每六小时检查一次到期来源，调度可能延迟。生产快照可以比仓库里的发行快照新。以 index.json 的 generated 和每条记录的 observed、expires 为准。

采集与组装任务只有读取权限。组装任务从同仓库、同分支的刷新记录中恢复与当前初始索引摘要对应的七个 JSON 文件及已有的经典路径回执。校验制品摘要后，仅使用本次通过核验的采集任务。单条来源回滚不会续期，两个任务均失败时保留线上版本。工作流按当前程序重新生成页面，校验字段基准、索引、证据、订阅和站点。预览分支只能打包。只有受保护 main 的当前提交可以进入 github-pages 环境发布，不向仓库写回数据或改动分支保护。

需要恢复已验收快照时，先在受保护分支核实 docs 和校验值。运行 `gh workflow run refresh.yml --ref main -f snapshot=true` 会跳过采集并将该目录发布到生产站点。仅需离线复验时，请使用上文的 `tools.stage`。此操作会把后续增量的起点重置为该快照，保留原始发布时间与证据时间。核对 Actions 的发布结果并匿名复验。正常刷新可用 `gh workflow run refresh.yml --ref main`，提交前检查是否已有任务。下载制品时区分 pages-state 开头的数据、github-pages 站点和各采集任务的回执。

用 `python -m tools.bundle dist/nexus.zip` 打包当前 docs。回退前校验保留包摘要，`python -m tools.bundle dist/nexus.zip --stage dist/restored --sha256 <SHA256>` 解包到新目录。使用对应版本的代码检查旧包。通过新提交恢复已验收 docs，在 Pages 重新部署后匿名比对首页、两套数据和订阅。不得回写数据库观测时间或覆盖失败归档。

---

# 以往版本复核记录

以下各节保留当时的审核结论、样本和命令。文中的分支、生产版本、截止状态和待办均以对应记录日期为准。当前的刷新、发布和回退流程见[生产刷新与恢复](#生产刷新与恢复)。

# Discovery 发行复核 · 2026-12-26 北京时间

**BLOCKED** · [PR #5](https://github.com/styayur/OPin/pull/5) 仍在审核分支。未发布 Stable，未改动生产站点。[变更记录](CHANGELOG.md) · [设计与原始验收](ACCEPTANCE.md) · [历史 RC 记录](#discovery-v020-rc1)

## Horizon 开发接入指南

以下文件随开发分支构建，生产站仍以已部署版本为准。[原始设计](ACCEPTANCE.md) · [变更记录](CHANGELOG.md) · [来源筛查](docs/source-research.md)

1. 从 [JSON 数据集](docs/data/opportunities.json) 读取 schema_version。仅接受已支持的主版本。用 [完整数据集 Schema](docs/data/dataset-v1-schema.json) 校验版本 1，单条记录继续使用 [原 Schema](docs/data/schema.json)。Schema 校验后还需检查 ID 唯一性、质量映射和核验依据。在本仓库可执行 `python tools/check_site.py`。
2. dataset_version 是 UTC 构建时间。用 ID 合并，按 [变更记录](docs/data/changes.json) 核对最近 500 条事件，断档时重新比对全量快照。确认开放须同时核对 quality 下对应 ID 的 availability.verified_open、refresh_due_at 与申请截止。离线构建不会更新来源核验时间。日期精度缺少时区时请回到原文，粗粒度日期读 coarse_dates。
3. [质量报告](docs/data/quality.json) 使用同一快照。by_source 是有公开条目的来源及条数，不能据此认定长期运行达标。active 是待查的三种活跃状态之和，active_within_interval 统计其中通过新鲜度检查的条目。observed_fields 按记录和字段计数，只接受有摘录、无冲突、非继承的 observed 证据，不表示现在仍然有效。eligibility_notes 只统计非空说明。盲测结果缺失或分母为零时用 null。
4. [科研 RSS](docs/category/research_academic/feed.xml) 与 [科研日历](docs/category/research_academic/calendar.ics) 可替换为其他已生成的分类目录。RSS 按 GUID、日历按 UID 更新。收到撤销提醒时只移除对应提醒。是否取消活动以状态证据为准。
5. 保留 OPin 版本和 attribution，展示主办方原始链接、字段出处及观察时间。仓库 [许可证](LICENSE) 不授予第三方网页、图片、附件或商标的额外使用权。接入方须核对来源的再分发许可。无授权时不镜像原文。

以下示例读取本地构建，返回本次快照中有时效证据的开放记录，不将它们直接认定为浏览时仍开放。

```python
import json
from pathlib import Path

from crawler.contract import DatasetV1

snapshot = DatasetV1.model_validate(json.loads(Path("docs/data/opportunities.json").read_bytes()))
for item in snapshot.items:
    status = snapshot.quality[item.id].availability
    if status.verified_open:
        print(item.id, status.refresh_due_at, item.source.canonical_url)
```

### 来源贡献与纠错

使用 [来源提案](.github/ISSUE_TEMPLATE/source.md) 提供身份、政策和预算证据。解析器按来源登记主机和路径，识别字段对应的行、标题和时间范围。条件请求只复用相同记录与版本的验证器。结构变更、矛盾、空页或访问限制须留下诊断，暂停相关结论。测试至少包含成功、缺值、歧义、历史期次、跨域及异常空列表。私有样本只提交不可逆摘要和获准公开的最小摘录。另由独立审核人核对原文，锁定盲测集并完成真实周期验收后才能启用。

发现错误时用 [纠错模板](.github/ISSUE_TEMPLATE/correction.md) 提交 ID、字段、公开网址和观察时间。先隔离争议字段，保留原始证据。独立比对后追加更正决定，回放受影响期次，同步复验网页、JSON、RSS 和日历。新快照通过审核后再发布，保留旧版本用于回滚。

## Compass 开发验证

在“我的申请条件与已存搜索”填写明确条件并选择“按匹配度”。研究兴趣是本地文字筛选，不构成专业认定。普通搜索仍写入地址栏。资料由浏览器本地保存，导出文件含本人填写的条件，应自行保管。删除资料同时删除保存的搜索，收藏单独管理。

仅七份 CERN 资格裁定有可比较的规则，按 ID、官方地址、证据摘要和资格原文核对。全满足、任一满足、例外分别计算。没有证据、未填写、缺少必要信息或证据过期时不作肯定判断。一项明确不满足的必要条件可以排除，官方结论优先。当前材料不支持推断所有年龄、居住地、经费或材料要求。仅看已核实开放使用发布时的明确声明，并在浏览时检查复核期限和截止。发现顺序按首次观察时间，缺失时排在最后。

在安装 Playwright 和 Chromium 的环境运行 `python tools/browser_check.py`。覆盖双语、四档宽度、两种主题、本地资料往返、非法键、搜索恢复、收藏和订阅。尚未经过独立盲测和生产验收。

## Continuity 开发验证

刷新任务在每个来源的事务内使用逐条保存点。网络故障、空列表、解析失败或拒绝记录会回滚该来源并保留故障回执。其他来源中有本批次详情证据的既有记录会保存在 cadence 的 recovery.json 供审核。该文件不能用于自动恢复公开数据。全局发布仍由严格审核阻断，尚未接通跨批次审核合并。读取历史回执时，仅有列表成功或未列出缺项不足以解除详情隔离。

此分支尚未部署。先按下节独立导入账本，再执行 `python -m tools.continuity data/private/facts.sqlite3 data/private/selection.json dist/runs/opin-20261222-cie dist/runs/opin-20261224-cern dist/runs/opin-20261225-bjp`。输入为跟踪器留存的终态目录，输出必须是新文件。通过 `--data` 和 `--held` 指定待验快照与隔离表。校验归档摘要后按完成时间选择各来源最近一次执行，拒绝重复批次、数据丢失、越额或无直接联网证明的请求。来源失败、缺席、字段冲突或过期时保留报告并非零退出。

12 月 26 日按 22、24、26 日三批存档执行，检查覆盖 12 个来源，报告有两个失败来源。CIE 列表采集成功，但旧回执无法证明已核验失联详情，单独隔离该条。独立账本保留 14 条仍在期限内的 CERN 字段，最近一次正式适配器解析失败，因此 14 条均标明 source_failure 等待复验。过期字段只进历史区。离线验证没有更新站点。故障注入覆盖超时、429、503、解析失败、重复执行、篡改、证据冲突、过期与恢复。真实 72 小时运行尚未开始。

默认浅色。首页和详情按来源最小复查间隔提示待确认，页面恢复可见和停留期间也会检查。分支内 docs 的界面已按旧审核快照重建，未更新公开记录、核验时刻或订阅。发布前须用实际通过审核的数据重建。选取可信字段的逻辑尚未替代正式发布流程。

## Veritas 独立开发验证

开发中的 Ledger.capture 以明确指定的来源、系列、周期和公开 ID 绑定私有原始字节的摘要。同一网址可以跨届复用，同一期延期、重开和取消继续沿用原 ID。冲突映射整笔回滚。Ledger.interpret 将同一次采集的不同解析版本分别记入待审核区，只有独立决定可以使字段生效。账本连接拒绝直接修改、替换和删除既有证据。数据库管理员仍可改动文件，须在外部留存受信归档。旧数据不从 URL 或日期猜测届次，公开订阅继续使用原 ID。当前接口尚未接管生产采集。

此分支尚未发行。固定列表样本在 tests/parser_samples.json，构造的结构片段只用于离线回归。五个项目来源另见 tests/integration/test_release.py。另有七份私有列表原始页面，逐一独立指定标题和详情链接并锁定原始字节哈希，运行 `python -m tools.replay data/fixtures`。七个来源的单条对应关系均已离线核对，不代表整页召回率。私有 CIE 详情页仅在有权持有原始快照时运行 `python -m tools.replay PATH`，SHA256 不符即拒绝，不能据此更新时间。

`python -m tools.veritas data/private/facts.sqlite3 --import-reviewed` 仅从 [独立复核记录](sources/veritas.json) 导入七条资格和七条申请截止裁定。再次运行可省略导入选项。与 [解析样本](tests/parser_samples.json) 分开维护。原始 v1 数据字段保留为待审观察，缺采集时间或期限不得升级。持续账本累计 250 条待审观察，独立来源为 CERN Careers 官方页面。fetched 表示独立复核摘录在本地落盘的时刻，verified 为复核写入时刻，known 是本账本记录时刻。未声明生效起点时查询不向采集前外推。资格的 valid_to 使用申请截止，截止本身单独保留。截止的摘要取 Apply now 下方日内瓦时间原句的 UTF-8 SHA256。expires 按独立证据留存后 72 小时设置，过期须重新核验。决定只追加，拒绝和回滚保留旧快照。初次导入后每次重放均不得覆盖后续拒绝。

12 月 26 日旧资格证据实际到期，七条均标记 expired。重新对照官方原文后追加裁定。试点覆盖七个项目的资格和截止字段。其他字段仍受 Discovery 审核约束。切换生产审核前须补齐事实范围、逐字段核验来源时效和迁移恢复，并继承最新 Discovery 正式树。

## 取证和交付边界

| 阶段 | 核验结果 |
|---|---|
| 生产 | main 和 Pages 构建均为 `26eeeb069387b7c2f1c063bd45d896ff3a269ccc`。首页、机会数据、状态、RSS、日历逐一 GET，规范换行后五项内容全部一致。首次传输有四项截断，压缩重传后全量比对。|
| 预发布 | [RC.1](https://github.com/styayur/OPin/releases/tag/v0.2.0-rc.1) 标签 `54bc993f81cdbd26204018c649819f1518eabb98`，留存下载件与 GitHub 资产 SHA256 均为 `8a37d37193af7803a74eae3e302cf9526d441cc824b3629cc83e251ada8498eb`。|
| 第二批 | [50616553114](https://github.com/styayur/OPin/actions/runs/50616553114) 六个源 73 次直接请求。review 归档 SHA256 `3cb60fac5db004ed61cd2b36eddbd74463900a223240243a4c3675a33d874ad9`，内包 `618ed228adec3cd4e0abb9b46ff892c5d688e7e22b301a4f8c1b6b0fa9ff20ce`。|
| 第三批 | [50772345461](https://github.com/styayur/OPin/actions/runs/50772345461) 五个项目源 19 次直接请求。review 归档 SHA256 `bf68729983ad26d1e643ec731e965d11f4da3beb205ff92e74579cc7a5e7de9b`，内包 `9dc0d4c4449f66466e75ed68a3ca385b30354ea2ab136592f204b3a9e7b8dc81`，cadence 归档 `c5024a30956b66207cf99b653926702b1ea8994aa7e801007c98e10e31465463`。解包文件逐字节比对，原始审核失败留存。|
| 复核树 | `b37891c0e5bf8086e2d6a042e243a146cf20626c` [CI](https://github.com/styayur/OPin/actions/runs/50840773347) 与 [CodeQL](https://github.com/styayur/OPin/actions/runs/50840756666) 成功。保护规则要求的 tests 汇总依赖 Windows 和 Ubuntu，site 单独执行。唯一旧审查线程已解决。|
| 复核后 | 87 条公开，31 开放、1 常态、1 即将开放。资格说明 22 → 24，旧 131 条历史逐条保留，另记 7 条资格修订。隔离 70 条及 23 个验证器内容未变。字段审核 14 → 0，日期样本五项命中分母依次为 18、13、13、8、11。327 个静态文件无旧路径缺失。|
| 本地演练 | 复核树站点包 SHA256 `d018027bb7bf8681baea4e483f9accb4ef1c632ac6d5221a650ac055b45cdd43`。五端点切换 113 → 87 → 113 成功。Chromium 首轮导航竞态失败，显式等待目标页加载后 16/16 通过。依赖扫描无已知告警，跳过可编辑项目本身。未做线上回滚。|

## 开放依据与订阅

ESA 旧记录的状态摘录没有分隔单元格。只有[独立留存的三行原表及链接](sources/esa-observation.json)能在原始观察时刻佐证这类摘录。后续观察须保留活动日期、项目名、截止、类型和状态五个单元格，核对同一行的申请链接、来源和时间。核验仍保留原有字段基准。仅有月或年的日期不会以补齐的首日决定窗口。仅有日期的截止须等到 UTC−12 也过了该日才确定到期。

旧字段 `items.status` 与 `counts.open` 继续用于初筛。截止日期尚未到不能证明申请正在受理。列表、详情、RSS 和日历按本次构建时刻标出判断依据。主页面的“待查机会”包含可能开放、滚动及尚未开始的公告。保留旧筛选链接，可用“状态依据”进一步选择。原站按钮仅指向核实详情的页面，未核验的登录链接不作报名入口。

每个 ID 的 `quality[id].availability` 包含 `basis`、原文声明及其观察时间、各字段时间精度和时区依据。仅当明确开放声明、标题、日期与本次观察一致，来源可用、未超过核验周期且尚未到期时，才计入 `verified_open`。历史声明与最近一次页面核验分别标注。前者不能为后续时段或改名项目背书。12 月 26 日构建时原先 31 条初筛结果中，28 条仅有截止依据，3 条处于所列日程内。核验周期内明示开放为 0。三条 ESA 初筛结果另保留 [12 月 18 日原表](https://github.com/styayur/OPin/actions/runs/50255103857/artifacts/17208136057) 的历史 Open 声明。12 月 21 日记录缺少同次状态原文。12 月 26 日的本地复核没有改变来源观察时间。

保留 `items.timezone` 的来源配置含义。只有 `dates[field].stated_timezone` 指示原文时区。日期精度继续导出全天提醒，不能推断午夜或截止时刻。具体时刻采用来源默认时区时标为 `source_default`。月份或年份粒度不生成提醒。保留 RSS GUID 和日历 UID，原通知不可访问时仅撤销本站提醒。

## CERN 七项资格与七项证明

2026-12-21 和 12-26 两次独立复查官方页面，按页面标题、申请截止、个人背景首条及资格列表定位。对照 12 月 18 日直接抓取的有限摘录、原 CSV 和 12 月 21 日直接抓取的候选。旧材料没有完整网页，无法推断条件开始生效的日期。资格列判定旧答案是否缺项，证明列判定新的证据为什么仍需修补。七条均未证实官方事实变更。新预期单独按官方原文编制，未从失败包导出。日期均为日内瓦当地 23:59。

| 官方项目及 ID 末段 | 截止 | 资格差异 | 证明差异 |
|---|---|---|---|
| [OPENLAB](https://careers.cern/jobs/cern-openlab-summer-student-programme-2027/) 16dd63d83502f19f | 2027-01-21 | BASELINE_INCOMPLETE，旧值空，IT 或相关专业与暑期条件适用 | PARSER_DEFECT，原证据为福利，新摘要仍漏六学期及全程在读 |
| [Summer](https://careers.cern/jobs/cern-summer-student-programme-2026-member-and-non-member-state/) 30daccdf20b26f2e | 2027-01-21 | BASELINE_INCOMPLETE，标题为 2027，URL 的 2026 不能定期次。物理、工程、计算机等 | PARSER_DEFECT，新增学历证据仍漏既往参与及全程在读 |
| [行政](https://careers.cern/jobs/tsc-admin/) 5c663e4313a36f9d | 2027-03-03 | BASELINE_INCOMPLETE，2027-2 行政等相关专业，补全程全日制 | PARSER_DEFECT，定长选择漏国籍与语言 |
| [机械](https://careers.cern/jobs/tsc-me/) 732b3ebcde600732 | 2027-03-03 | BASELINE_INCOMPLETE，2027-2 机械相关专业，补全程全日制 | PARSER_DEFECT，旧国籍摘录被截断，新证据仍缺例外 |
| [IT、数学与机器人](https://careers.cern/jobs/tsc-co/) cd015f8a1f4c2dd3 | 2027-03-03 | BASELINE_INCOMPLETE，2027-2 计算机、数学、机器人、工程等，补全程全日制 | PARSER_DEFECT，漏国籍、例外和语言 |
| [短期数据科学](https://careers.cern/jobs/short-term-internship-2027-data-science-ai-analytics/) f84184bc14e5e57a | 2027-11-01 | BASELINE_INCOMPLETE，计算机、IT 等，补在读学历范围 | PARSER_DEFECT，漏国籍、例外和语言 |
| [短期机械](https://careers.cern/jobs/short-term-internship-2027-mechanical-engineering/) fdef4d81d06c57e4 | 2027-11-01 | BASELINE_INCOMPLETE，技术或工程方向，补在读学历范围 | PARSER_DEFECT，漏国籍、例外和语言 |

两项暑期项目均要求本科或硕士全日制在读，排除博士申请人，暑期开始前至少完成六学期，英语良好，期间全程在读。此前以其他身份在 CERN 工作不能超过三个月，且未参加过其暑期学生项目。国籍未在这两份资格列表中明确限定，不能推断为无条件开放。

其余五项要求成员或准成员国国籍，目前受名额上限影响，巴基斯坦、立陶宛、拉脱维亚、塞浦路斯、克罗地亚、土耳其国籍暂不受理。须全程全日制在读，英语或法语良好。三项 2027-2 要求选拔时相关专业至少 18 个月，排除在读博士与博士学位持有者。两项短期须攻读技术或行政文凭、本科或硕士。五份个人背景均提到学校要求或鼓励实践，具体适用以原文为准。

复核记录的 source.content_hash 是对上述背景首条和四条资格按顺序做空白规范、去逗号句号前空格、LF 连接后的 UTF-8 SHA256。字段引文中的省略号分隔非连续片段。证明摘要绑定该哈希、标题、截止、证据 URL、字段片段和日期精度。保留直接采集时间，资格证据另记复核时间。下次到期须核对真实 DOM 回放，合成结构测试不能代替联网验证。

## 复验回执

开发分支的 collection.json 以 expected_active 记录到期项目源在刷新前后任一时刻处于活跃状态的 ID，以 expected_details 记录待恢复的 CIE 通知。observed 只列出本次直连批次内重新读取、标题证据与原页面和核验时刻一致的记录。ESA 按登记的申请表核对。旧时刻、跨页引文、继承字段和离线重放均不能补齐缺项。missing_active 或 missing_details 非空时继续阻断候选。旧回执没有这些字段时，不能据此确认恢复。该检查不替代独立字段复核。

项目页与待恢复通知在重定向后仍须指向同一条目。经主机、路径和 robots 核准的目录斜杠变化可接受。跳转到其他通知、列表或不同查询时，不把返回正文存到原地址。跳转会清除条件请求头，因此跳转后的 304 不能验证旧缓存。

每批还须有带时区的起止时间，批次与各来源均须直连。请求数必须在预算内并覆盖应读页面。CERN 的七个独立页面各需读取，ESA 的多个项目可共用同一张表。CIE 除列表外须单独读取待恢复的原通知。这些下限只用于排查不可能的回执，逐条证据仍须通过核验。

## 尚未完成的严格采集

- 12 月 19、20、21 日 Windows 历史任务分别返回 0、3、0。19 和 21 日远端均失败。20 日任务因版本保护未提交，后续独立运行成功。
- [50840851117](https://github.com/styayur/OPin/actions/runs/50840851117) 仅采集到期的 MLH、CIE、中国作家网，共 39 次请求。CIE 发现 10，隔离 4，拒绝 1，报 HTTP 404。工作流失败，审核跳过，无候选，未发布。新跟踪器返回 1。cadence 归档 SHA256 `395e57831ae376bc0b22f3731ac44dca08bbbbadb76ab15dc325c1be399f479e`。
- [12 月 22 日](https://github.com/styayur/OPin/actions/runs/51106707822) 与 [24 日](https://github.com/styayur/OPin/actions/runs/51560178796) 两份独立直连回执都确认 `cie-ea378b1e052b1d59` 返回 404。归档 SHA256 分别为 `92727535afa0229b8cf7d741a37b72e8e5bad91be64cabb183b0f550fdedaeb8` 和 `3826402011f2d70faac3b0c06678368e4cc542e9f09da0d2d6631d265cd1e9e1`。两次工作流均失败，本机跟踪也返回失败。
- [原通知](https://www.cie.org.cn/list_43/17101.html) 无法核实，[官方索引](https://www.cie.org.cn/list_43/) 同期相邻条目仍在。404 无法证明主办方撤回。纠正先前归档，恢复原审核结论 `unknown`，来源记为 `unavailable`。保留历史截止 2027-02-22，移除误指登录页的报名链接。本站以原 UID 撤销未证实的提醒，未认定活动取消。现有 87 条记录中 33 条活跃、52 条已结束、2 条未知。保留全部 139 条历史，另记本次状态纠正，隔离仍为 70 条。
- 24 日 CERN 第一页解析失败。26 日独立比对七页的背景首条和四项资格，七份摘要均与 21 日一致。官网使用更长的资格标题，增加该标题的精确匹配并保留结构检查。[修订](https://github.com/styayur/OPin/commit/dc5304fabeff34d19bf9268c8efa3b18aafd6efc) 的 [CI](https://github.com/styayur/OPin/actions/runs/51894803731) 和 [CodeQL](https://github.com/styayur/OPin/actions/runs/51894800199) 通过。仍须直连复验。
- [26 日恢复北京天文馆批次](https://github.com/styayur/OPin/actions/runs/51894812058) 实际 69/83 次请求，MLH、CIE、DrivenData、PKU、中国作家网、北京天文馆完成采集，DataFountain 第 2 次请求返回 301，被访问策略拦截。没有证据证明目标合法，不放宽域名、协议或 robots 规则。整批失败，未生成审核包。cadence SHA256 `e42e44266e6c12f2e4fdad009e827d55295d65887805e9f546d6154fe2cbd17d`。后续跳转回执只保留状态、判定和可解析的主机及路径摘要。
- 以登记表全部 12 个启用来源计，22、24、26 日累计 194/228 次请求。21 次来源执行中 17 次完成采集与解析。各取最近一次，10 个来源未报采集错误，CERN 与 DataFountain 报错。26 日采集时，CIE 的原通知已被归档，未纳入优先复验。列表成功不能证明该条恢复。失败批次不可刷新公开核验时间。26 日审核分支快照中 0/33 条活跃记录在来源核验间隔内，不能宣称新鲜。
- 后续回执须逐一对应到期来源。CIE 到期时优先重取原通知，核验该 ID 的新详情观察时间。CERN 每个登记页分别诊断，首个解析错误后在原预算内继续其余页。任何失败或缺证仍阻止整批生成审核包。DataFountain 只在原许可内复验 HTTPS、主机、路径和 robots。离线测试覆盖同站 `/competitions` 转到 `/competitions/`、路径越界和 robots 拒绝。26 日回执没有目标，无法推定实际落点。
- 发现链接时精确核对登记主机，同站子域也要单独获准。DataFountain 仅从明确标有 `organizer` 的单一列表字段提取主办机构，保留原文、列表网址和读取时刻。占位文字及赞助商标签不作主办证据。以详情为先，若主办机构冲突则隔离。卡片的 `competition date` 只表示赛事日期。多轮、延期或无效赛期保留原文待复核。离线回放不更新公开数据或联网核验时间。
- Windows 已登记北京时间 27 日 18:10 的 `opin-20261227-programmes` 和 28 日 12:25 的 `opin-20261228-datafountain`，须本机可运行且用户已登录。若中断，使用 `python -m tools.dispatch` 加原票号恢复，逐次核对远端终态、run.json 与归档。实际到期由最新检查点计算。北京天文馆最早 2027-01-02 04:11:31 UTC 再采。成功来源留有诊断，失败批次未进入站点。转入 main 时继承预览检查点。
- 真实缺项消除后再重新打包、复核、演练、按保护规则 squash 合并、核验 Pages 与正式资产。Veritas 和 Continuity 尚无正式发行记录，Discovery 运行不计入后者的 72 小时验收。

---


# Discovery v0.2.0-rc.1

2026-12-18 · [Draft PR 5](https://github.com/styayur/OPin/pull/5) · [Preview and SHA-256](https://github.com/styayur/OPin/releases/tag/v0.2.0-rc.1) · [Previous engineering log](#discovery--development-log)

**Prerelease published. Stable remains blocked on live refresh of the legacy sources.**
The production branch remains at 26eeeb069387b7c2f1c063bd45d896ff3a269ccc.
The preview tag points to 54bc993f81cdbd26204018c649819f1518eabb98.
Commit 7731437 adds preview dispatch for the same scheduled workflow, without changing the tagged portal.

## Candidate checks after the preview

The [December 20 collection](https://github.com/styayur/OPin/actions/runs/50616553114)
completed 73 direct requests across six sources. The [December 21 programme run](https://github.com/styayur/OPin/actions/runs/50772345461)
completed 19 direct requests but failed independent review on seven CERN eligibility notes and
seven evidence digests. The follow-up section review covers the field of study, education,
nationality exceptions where applicable, language and enrolment. It preserves all 80 other
records, 70 held IDs and 131 previous history entries. Seven eligibility changes were appended.
Replaying excerpts verifies field extraction. The updated adapter still needs a due direct run
against the live page layout. Keep the original failure in the record.

The [subsequent refresh](https://github.com/styayur/OPin/actions/runs/50840851117) received
a CIE HTTP 404. The receipt cannot identify which detail URL failed. No review bundle was
produced. The unverified February 22 proposal stays unknown. A failed fetch cannot establish
withdrawal or turn a fixture into live evidence. New receipts identify failed detail IDs
without logging response bodies. Keep the attempt timestamps when resuming after failure.

The [December 22](https://github.com/styayur/OPin/actions/runs/51106707822) and
[December 24](https://github.com/styayur/OPin/actions/runs/51560178796) receipts identify
the same CIE proposal. The [December 26 run](https://github.com/styayur/OPin/actions/runs/51894812058)
did not establish its recovery. The proposal remains unknown pending a direct detail check.
The next run must account for every due source and each pending CIE detail. Any failed
detail or programme parse still blocks the whole batch. No redirect target can be inferred
from the December 26 DataFountain failure.

The candidate gate checks each programme's field sources against the reviewed entry page,
keeps ESA links in the declaring status cell and rejects mismatched DOE columns, inverted
windows and closure notices with residual deadlines. Offline future openings stay unknown.
Every root and category subscription is checked against the same exported dataset.
The reviewed field table must cover each public ID exactly once. Independently verify
new IDs against their sources before adding them. Keep the blind labels and dated cases frozen.

### Reading the public dataset

The legacy status and open count are search hints. Use `quality[id].availability` at
`generated_at`. Only a matching, unexpired source observation inside the refresh interval
can count toward `verified_open`. A prior declaration retains its own date. The latest page
check alone cannot renew it. The [retained ESA rows](sources/esa-observation.json) bind
legacy excerpts to the original links and observation time. New observations preserve
the five timetable cells separately. The review gate checks the course, cutoff, status
link and original field digest together. Explicit offsets such as `+0530` and `+05:30`
retain their spelling. Month and year placeholders cannot open or close a window.

| Basis | Interpretation |
|---|---|
| `deadline_only` | A cutoff was found. The opening has not been established. |
| `scheduled` and `upcoming` | The notice supplies a window or future start. Check the application page. |
| `declared_open` and `declared_rolling` | The source supplied a declaration. Check `within_interval` and `refresh_due_at` for freshness. |
| `unknown` and `unavailable` | Evidence is insufficient or the notice could not be accessed. |
| `expired`, `ended`, `closed`, `withdrawn` and `cancelled` | A deadline passed, an event ended or a closing status applies. |

`items.timezone` is a registry setting. Read `dates[field].timezone_basis` and
`stated_timezone` for each field. A day stays a day. RSS keeps the original status
alongside `opind:availability` and `opind:verifiedOpen`. Calendar reminders carry
`X-OPIN-AVAILABILITY` and `X-OPIN-ZONE-BASIS`. An unavailable notice retracts the
local reminder without asserting cancellation by the organizer.
The release conditions below still apply, including the planetarium's 168-hour interval.

## What changed since a1e0630

The release snapshot has 87 distinct normalized titles, 31 open calls including six practice competitions, one rolling call, one upcoming call, 52 closed and two unknown. There are 12 approved sources, 11 represented, and 70 held records. Eight formerly held records and 16 entries from new sources account for the increase from 63. The previous six open calls remain. Three existing CIE notices, seven DrivenData entries and 15 new programme entries supply the 25 additional open calls. The 20-source and 50-open goals are product targets.

### Independent review

A separate automated reviewer read the stored notices without the original labels or rules. The [frozen first pass](tests/blind.csv) covers 141 IDs, with 129 detail snapshots and 12 listing-only observations. The reviewer knew the sampling strata. This is an independent assessment of the old implementation. The fixes used these findings, so the same labels cannot estimate generalization after tuning. No human sign-off is implied. There are 95 high, 37 medium and 9 low confidence observations.

The 63 previously public records comprise 38 MLH, 16 China Writer, seven CIE, one Beijing Planetarium and one DrivenData. All 63 canonical links match the labelled originals. Of these, 29 had a recorded live check and 34 had only offline evidence. URL identity and network reachability are separate measures.

| Field in the original 63 | Match among populated, assessable fields | Coverage among assessable cases |
|---|---:|---:|
| Status, counting ended as closed | 61/61 | 61/62 |
| Application or submission date, including one month-only value | 23/23 | 23/23 |
| Event end, separate from application deadline | 39/39 | 39/39 |
| Organizer identity, allowing aliases and abbreviated lists | 12/12 | 12/23 |
| Eligibility audience, including partial excerpts | 16/16 | 16/24 |

One genuinely uncertain month stays unknown. The [CIE proposal](https://www.cie.org.cn/list_43/17101.html) has a February 22 application date from a fixture and no verified active status. The independent label says open. Counting this abstention as a miss gives 61/62 for determinate statuses. Month-only precision was reviewed separately. Pose Bowl was completed, and the group date is excluded from application dates. The ISBONE invoice date has no application meaning. The May 7 CIE work submission moved from registration to submission. Organizer matching compares parties by name, not exact wording or completeness. Audience matching requires relevant scope, not every exception. These measures do not establish full eligibility. In the entire 87, organizers are populated for 12, audience for 22, deadlines for 47, exact deadlines for 45. The 16 new entries are outside the independent sample.

The 78 held IDs cover 24 DataFountain, 23 DrivenData, 18 PKU, six CIE, three China Writer, two planetarium and two MLH. The independent assessment found 60 opportunities, nine non-opportunities and nine uncertain. We restored one proposal, six explicitly labelled practice competitions with extensible listing dates, and one PKU rolling invitation. Of 52 other positive labels still withheld, 47 are historical and five have uncertain status. In the original sample 71/123 positive IDs are now visible, zero of nine negatives are visible, and 17/18 active or rolling positives surface as active (previously 6/18). Counting the uncertain group as true negatives would inflate accuracy. Candidate lists also contained 213 unmatched MLH, 53 DrivenData, six DataFountain and 21 China Writer rows including a possible duplicate. Two externally hosted calls lacked an approved detail origin. These unclassified rows prevent a population recall estimate.

### Sources and collection

The five new [registry entries](sources/registry.json) use automated policy reviews, HTTPS, scoped paths, a 72-hour minimum, 0.5 requests per second and a per-host request cap. Each programme uses the first-party detail or timetable itself. No application form is fetched. Metadata and bounded evidence are indexed, with no permission claimed to republish articles. No login, robots exception or bypass was used.

| First-party source | Observed fields and limits |
|---|---|
| [CERN Careers](https://careers.cern/jobs/tsc-me/) | Seven pages, Geneva local deadline, partial student criteria only |
| [Google Summer of Code](https://developers.google.com/open-source/gsoc/timeline) | One contributor window starting March 15, 2027 at 18:00 UTC, separate from organizer intake |
| [DOE SULI](https://science.osti.gov/wdts/suli/Key-Dates) and [CCI](https://science.osti.gov/wdts/cci/Key-Dates) | One source, two summer programmes, recommendations due January 6 at 17:00 Eastern |
| [ESA Academy](https://education.esa.int/training_current_opportunities/) | Three open training rows, linked status cells and CET deadlines |
| [Amgen Scholars Asia](https://amgenscholars.com/asia-program/) | Three distinct host applications, February 1, 2027 at date precision |

[First strict capture](https://github.com/styayur/OPin/actions/runs/50255103857) and [Amgen capture](https://github.com/styayur/OPin/actions/runs/50255759324) ran on GitHub Ubuntu with direct egress, robots enforcement and no tunnel allowance. Fourteen first-party pages returned 200 across these five sources. The temporary Amgen intake job succeeded but its separate lint job failed on import layout. The temporary tool was removed. UKRI links lacked reliable deadline fields and the UK innovation service was policy-blocked. Neither was enabled. Processing reused the bounded captures locally. The new permanent adapter was exercised with offline structured facts and test HTML. There was no second live crawl. The legacy last-run object still records the partial tunnel run, separately from these strict probes.

### Review and release checks

[CI for the tag](https://github.com/styayur/OPin/actions/runs/50258119578) passed Windows and Ubuntu. 314 local tests include the original 296. Registry, Ruff, locked install, dependency compatibility and pip-audit passed. The editable project itself is outside the dependency advisory scan. Independent code review found the out-of-scope benchmark link, missed future application window, insufficient field checks and lost checkpoint failure. Regression tests cover all four. Chromium 160 passed 16 combinations of four viewport widths, two languages and two themes, including saved-item migration, import, export, navigation and feeds. The 360 px Chinese dark and 1280 px English light screenshots were visually inspected.

The schema remains version 1. The source last_verified_at, verification reviewed_at and quality last_verified values are the same UTC instant or all null. They describe the last live source check, never an offline replay or a person's approval. Forty-eight obsolete IDs have withdrawal explanations and appear in data/retired.json outside the active dataset. Previously saved IDs can be removed. Four old group routes show explicit empty results. All 11 original calendar UIDs survive. Three obsolete reminders carry STATUS:CANCELLED, with their old DTSTART used solely for cancellation. There are 45 exact deadline records. Feed and calendar validation includes single-record calendars. Native Terics integration and full translation of technical messages remain pending.

The [downloaded preview](https://github.com/styayur/OPin/releases/download/v0.2.0-rc.1/OPin-v0.2.0-rc.1.zip) matched the build digest below. On a loopback HTTP server the pinned previous Git tree (139 static files, 113 records) switched to the checked archive (327 files, 87 records) and back. All legacy paths were present and the five primary endpoints matched their expected bytes at each step. A separate production GET of the homepage, dataset, status, RSS and calendar matched main after newline normalization. Pages reported a successful build of 26eeeb0. No live write or rollback was performed.

~~~powershell
python -m tools.rehearse OPin-v0.2.0-rc.1.zip 8a37d37193af7803a74eae3e302cf9526d441cc824b3629cc83e251ada8498eb 26eeeb069387b7c2f1c063bd45d896ff3a269ccc 54bc993f81cdbd26204018c649819f1518eabb98
~~~

### Operating the review queue

The read-only workflow checks the schedule every six hours on main. Before merging, authorized dispatch on codex/discovery uses the same job through ci.yml with refresh=true. A dispatch does not override intervals. Baseline timestamps, recent attempt receipts and a conservative fallback for missing artifacts enforce the minimum intervals. The first [preview refresh](https://github.com/styayur/OPin/actions/runs/50258458794) exercised the no-due path. No live source was due. The [second preview run](https://github.com/styayur/OPin/actions/runs/50258619887) restored the same checkpoint byte-for-byte. The first downloadable review zip passed the site and field gates after extraction. Both were no-due checks. The recovered receipt of December 18 at 08:20:10 UTC moves the first batch to December 19 at 08:20:10 UTC or later.

The cadence artifact retains attempt timestamps and reusable detail ETag or Last-Modified values for 30 days. Validators require the same card and reviewed version. Listing pages are fetched unconditionally when due. No raw page cache, credentials, or SQLite file travels between runners. Source health, prior changes, published rows and held IDs come from the reviewed tree. A failed run leaves it intact. An empty listing, lost record or fetch error stops the candidate. Zero open calls after genuine expiry is acceptable. Simulated time tests covered intervals, a restored 304, extension, explicit cancellation, withdrawal and failure. Silence or a network error does not prove withdrawal.

The review artifact lasts 14 days and includes the candidate zip, checksum, public data and hold ledger. Check the trusted Actions digest before staging into a new folder with python -m tools.bundle candidate.zip --sha256 HASH --stage NEW_FOLDER. Compare the extracted tree and held.json to the prior commit. Run python tools/score.py PATH for the report or add --gate for a nonzero result on regression. CI checks the public snapshot, dated cases, exclusions, schema, host, ID, evidence and the [reviewed field baseline](tests/reviewed.csv). Changes to an approved deadline, cancellation, field evidence or eligibility require comparing to the source and explicitly reviewing the baseline diff. Never regenerate expected answers during scoring. Only merge the reviewed site and matching sources/held.json. For recovery revert the complete site to the previous verified tree through a reviewed commit and verify Pages SHA and endpoint bytes.

**Stable exit condition.** Complete due strict refreshes of the legacy cohort and all five permanent programme adapters. Reconcile the unverified CIE status and any active discrepancies, then repeat the gates and rehearsal on the production candidate. The December 18 checkpoint puts the earliest windows at 08:20:10 UTC (16:20:10 Beijing) on December 19 for MLH, CIE and China Writer, December 20 for DrivenData, PKU and DataFountain, December 21 for the five programme sources and December 25 for the planetarium. Always honor later attempts. Historical records alone need no early collection.

During feature freeze the candidate job reserves due sources through its 35-minute timeout before making requests. Completion replaces the reservation with the actual attempt receipt, including on failure. Check the per-source request counts and direct egress in the job log. A missing active entry on a refreshed programme timetable stops the candidate for review. A retained database row alone cannot prove it is still open.

---

The following is the preserved a1e0630 development record. Its counts, limitations and earlier weekly workflow describe that snapshot.


# Discovery • development log
Base 26eeeb069387b7c2f1c063bd45d896ff3a269ccc, codex/discovery, 2026-12-18.
Production GET index, feed, calendar, JSON and status matched main after newline normalization.
Published 113 from 6 of 7, open 4, closed 69, unknown 40, dated 11, quarantined 24.
Last run offline on Dec 13. GitHub CLI returned zero releases, open PRs and issues.
Local baseline pytest and pip check passed. Source checks used workstation tunnel.

## Data contracts and migration

This is development version 0.2.0.dev0. The current release gate is BLOCKED.
Use a fresh working directory with an empty data/private directory for initial collection.
Keep older SQLite databases and their matching page snapshots as backups. Export refuses
legacy runs without the Discovery marker. Re-extract the source pages before switching.
An offline run never refreshes a live observation. Rows already verified online are retained
during fixture replay. For rule development use a separate database and the offline fixtures.

- The dataset is at [opportunities.json](docs/data/opportunities.json). The item schema remains
  version 1, documented in [schema.json](docs/data/schema.json). Consumers should handle rolling
  and archived states and missing timestamps. The dataset version identifies a build in UTC.
- For month/year precision the public date slot is null. Read the original precision and
  the string in coarse_dates[id][field]. Do not treat earlier padded dates as deadlines.
  The quality map reports field evidence counts, risk codes and last verification per ID.
  Source grades in status.json are registry grades. Item grades may be reduced by extraction risks.
- [changes.json](docs/data/changes.json) lists up to 500 recent public changes from the local
  database. History starts with this database. It is not a cross-deployment audit log.
  [status.json](docs/data/status.json) records the last run, replay, collection and build.
  A null publication time means the build has no deployment receipt. Builds warn on records
  whose last verification is at least seven days old. Rebuild before relying on status.
- Keep feed.xml and calendar.ics at site root. Category paths use category/KEY/feed.xml and
  category/KEY/calendar.ics. Each opportunity/ID/calendar.ics contains its own deadlines.
  RSS uses the notice date or first online observation when available. Consumers should
  reconcile by GUID and read the namespaced update and status fields.
  Calendar submission UIDs retain the original ID. Registration UIDs add -registration.
  Remove the old subscription once before subscribing again to clear legacy false and
  registration-only events. Standard UTC and all-day events are the interoperability boundary.
  [Terics ICS code](https://github.com/styayur/Terics/blob/main/src/v2/ics.ts) was inspected
  read-only. Native import of OPin events into Terics was not demonstrated.

## Operating a candidate

Use the locked install in the README. Use the registry review before any crawl. The scheduled
workflow runs on main only, once a week because the longest registered interval is 168 hours.
It seeds an isolated database from the public snapshot, checks due sources, generates a disposable
candidate and runs the site gate. It has no write token. The ephemeral job cannot preserve HTTP
validators or quarantine history across runs. Persistent self-hosted runs use the private SQLite
database and page cache for validators. The job is unsuitable for unattended publication.

Build into a staging directory with opindex export --out STAGING --site-url YOUR_HTTPS_BASE.
Keep the static files together. In a disposable checkout place the generated tree at docs/ and
run python tools/check_site.py. Only switch the complete tree after validation. For GitHub Pages
the current origin serves main/docs. Publish through a reviewed merge. Keep the last passing
commit, revert a faulty deployment through a new reviewed commit, then compare the served files
and deployed SHA again. No deployment or rollback was exercised for this build.

## Reproduction and evidence

Windows 2026-12-18, Python 3.13.18, Chromium 160.0.8195.19. The final local commands below
returned zero. Browser verification used an isolated Playwright environment with Chromium
installed. The vulnerability scan used pip-audit against the project environment, skipping the
editable project. No known vulnerability was reported. The 22 dependency metadata entries
used MIT, BSD, Apache, PSF and MPL licenses. This was a metadata review.

~~~powershell
uv sync --locked --extra dev
uv pip check
ruff check .
ruff format --check .
python -m pytest -o addopts='' -q
python -m crawler.cli validate --registry-only
python tools/check_site.py
python tools/score.py
data/private/browser/Scripts/python tools/browser_check.py
data/private/browser/Scripts/pip-audit --path .venv/Lib/site-packages --skip-editable
~~~

Two live runs used local tunnel egress during development. The first had an MLH connection
failure. The second had 77 requests, 69 discoveries, one rejected row and a blocked DrivenData
detail path. The runs were closer together than the registry's normal 24–168 hour intervals.
These were manual development runs. No additional live collection is scheduled on this branch.
Subsequent extraction used the saved pages and preserved the recorded online times. A historical
DrivenData listing had no matching detail page in the replay. A fresh checkout cannot reproduce
the private third-party snapshots. Never commit pages, local paths or credentials.

The December 18 [regression set](tests/discovery.csv) covers all six live open records, known
failures, English hackathons and five excluded notices. Empty annotation slots are unscored.
This is a purposive, implementation-informed audit. The classification and status target is
the December 18 snapshot. Earlier data is measured against that target, including a missing ID.

| Measure | Previous snapshot | Candidate |
|---|---:|---:|
| Inclusion | 12/18 | 18/18 |
| Status | 7/13 | 13/13 |
| Primary category | 4/13 | 13/13 |
| Explicit organizer set | 1/8 | 8/8 |
| Deadline kind, precision and value | 5/11 | 11/11 |

Candidate coverage is 12/63 for organizers, 12/63 for eligibility, 19/63 for deadlines and
17/63 for exact deadlines. Normalized title duplicates are 0/63. The survey cannot establish
95% population accuracy. Review found false invoice deadlines, duplicate URLs, invalid calendar
dates, year rollover, timezone, cancellation, empty detail and quarantine problems. Targeted
tests now cover these paths. Further blind sampling and end-to-end operations review remain open.

The [source screen](docs/source-research.md) covers 34 hosts including existing entries.
There are no additional approved channels. Only literature and academic calls contributed
open records. The 20-source and 50-open targets remain unmet. Technical diagnostic strings
are partly English in the Chinese interface. Complex multi-round schedules need individual
review. Changes and cancellations need a live multi-cycle subscription test. These limitations,
unverified production networking, and the lack of a validated automatic publish and rollback
cycle block stable promotion.
