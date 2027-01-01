# Open Opportunity Index

查找比赛、资助、黑客松与征集公告。逐项核对来源原文、采集时间与风险提示。费用未说明时按未知处理，奖金池也可能覆盖多个奖项。报名截止时间请以主办方为准。

[浏览公告](https://styayur.github.io/OPin/) · [数据集](docs/data/opportunities.json) · [RSS](https://styayur.github.io/OPin/feed.xml) · [日历](https://styayur.github.io/OPin/calendar.ics) · [English](README.md)

## Empiria · v0.10.1

[设计与数据指南](DISCOVERY.md#empiria-v0101) · [变更记录](CHANGELOG.md) · [最新稳定版](https://github.com/styayur/OPin/releases/latest) · [OpenAPI](docs/api/v1/openapi.json) · [来源健康](docs/api/v1/health.json) · [覆盖率](docs/api/v1/metrics.json)

选择“可决策机会”，只保留已核实开放、至少一项必要资格有有效官方依据且能够比对的公告。继续筛选个人申请、本科生路径、费用、资助或材料。申请入口指向项目方的页面或表单，须自行确认名额。详见[可决策统计](docs/api/v1/actionability.json)和 [OCB v2 核验范围](benchmarks/ocb/v2/METHOD.md)。

首页区分确认开放、待核实线索与历史届次。按学科、申请主体或资助筛选，可保留条件未知的记录，最多同时比较三项。打开详情核对日期、限制、费用、资助和官方依据。“已知必要条件符合”只涵盖已核对的条件，具体项目可能另有要求。

个人资料、收藏、已保存搜索和申请时间轴均在浏览器本地处理。资料可选填、导出或删除。“复制链接”只分享公开编号。“搜索与导出”可下载筛选后的快照。另保留[经典视图](docs/classic.html)和 [Horizon 数据集](docs/data/opportunities.json)。

需要固定快照时，请在[发行列表](https://github.com/styayur/OPin/releases)中选择已发布的版本，下载数据包和校验表。[Cognition v0.10.0](https://github.com/styayur/OPin/releases/tag/v0.10.0) 发布时还没有上文介绍的 Empiria 筛选功能。[线上索引](https://styayur.github.io/OPin/api/v1/index.json)、[RSS](https://styayur.github.io/OPin/api/v1/feed.xml) 和[日历](https://styayur.github.io/OPin/api/v1/calendar.ics)独立滚动更新。使用前请核对观察时间与到期时间。开发分支可能包含尚未随稳定版发布的变更。

从仓库根目录运行 `uv sync --locked --extra dev`，再试用 `uv run opindex search --flag actionable --flag individual --limit 5`。只读 MCP 使用 `uv run opindex mcp`。Pages 提供静态文件。参阅[语义规范](docs/api/v1/semantics-schema.json)、[OCB v1](benchmarks/ocb/METHOD.md) 和 [定时刷新与恢复](DISCOVERY.md#生产刷新与恢复)。Python 测试还需要 Node.js 来比对浏览器资格规则。

## 公开摘录范围

网页、订阅和公开数据使用来源编号、类别与精确截止日期组合简述。公开导出移除原文摘要、版权条款及其摘录，分类、费用和奖项证据仅保留来源等元数据。完整条件请到原公告核对。本地采集库仍保留原始观察。资格说明、字段复核及日期和开放状态所依赖的证据仍涉及原发布者内容，不能把整个数据集视作可自由再分发的语料。

## 本地检查

使用 Python 3.12–3.15 与 uv。在仓库根目录完成安装后，下列检查无需访问公告来源。

```powershell
uv sync --locked --extra dev
uv run opindex init
uv run opindex status
uv run opindex sources list
uv run opindex sources check --offline
uv run python -m pytest
```

去掉 `--offline` 会访问获准的公告来源。加上 `--notes` 会写入或覆盖 `sources/policies/<id>.json`，提交前请检查变更。在线采集和预览命令见[英文指南](README.md#collect-and-preview)。

## 收录边界

经典来源见[登记表](sources/registry.json)，新接入的数据源见[结构化来源登记表](sources/aperture.json)。两者均标注审核方式。提取值附原文依据，证据缺失或冲突时隔离记录。新克隆不包含第三方网页快照，需完成获准的在线采集后才能重建完整索引。请勿用空数据库覆盖已发布目录。

客户端仅访问获准主机的 HTTPS 443 端口，限制请求频率与响应大小，遇到访问限制或验证页面即停止。静态门户无账户、跟踪或第三方脚本，Pages 只能用 HTML 元标签提供部分安全策略。参阅[安全说明](SECURITY.md)和[收录方法](docs/method.html)。

代码采用 [AGPL-3.0-only](LICENSE)，原始公告权利归各发布者所有。数据集的 license 字段使用 NOASSERTION，未向第三方公告统一授予许可。逐条核对 source.canonical_url 和 verification.field_evidence。未能确认转载权的内容只引用原始链接，不得作为开放语料再发布。
