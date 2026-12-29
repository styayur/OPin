# Open Opportunity Index

查找比赛、资助、黑客松与征集公告。逐项核对来源原文、采集时间与风险提示。费用未说明时按未知处理，奖金池也可能覆盖多个奖项。报名截止时间请以主办方为准。

[浏览公告](https://styayur.github.io/OPin/) · [数据集](docs/data/opportunities.json) · [RSS](https://styayur.github.io/OPin/feed.xml) · [日历](https://styayur.github.io/OPin/calendar.ics) · [English](README.md)

## Legibility Stable · v0.9.1

[设计与数据指南](DISCOVERY.md) · [变更记录](CHANGELOG.md) · [发行快照](docs/api/v1/index.json) · [OpenAPI](docs/api/v1/openapi.json) · [覆盖率](docs/api/v1/metrics.json)

[Legibility v0.9.1](https://github.com/styayur/OPin/releases/tag/v0.9.1) 已正式发行。[线上索引](https://styayur.github.io/OPin/api/v1/index.json)、[RSS](https://styayur.github.io/OPin/api/v1/feed.xml) 和[日历](https://styayur.github.io/OPin/api/v1/calendar.ics) 会随核验滚动更新，可能比发行包新。使用前请核对观测时间与到期时间。

首页区分时效内明确开放的机会、待核实线索与历史届次。中英文检索、收藏、保存搜索和自愿填写的资格资料均在浏览器本地处理。缺证条件保留未知。收藏页提供申请时间轴。按筛选结果导出的 RSS、ICS、JSON 和变更集是本地快照。另保留[经典视图](docs/classic.html)和 [Horizon 数据集](docs/data/opportunities.json)。

点击标题可核对截止时间、申请限制和逐项来源依据。待核实条件合并显示。“复制链接”只分享记录编号。“搜索与导出”集中管理已保存的查询与下载。参阅[阅读指南](DISCOVERY.md#legibility-v091)了解时间精度、来源核验和本地资料。

从仓库根目录运行 `uv sync --locked --extra dev`，再试用 `uv run opindex search --q 实习 --limit 5`。只读 MCP 使用 `uv run opindex mcp`。Pages 提供静态文件，查询和匹配由客户端执行。参阅 [Pages 定时刷新与快照恢复](DISCOVERY.md#生产刷新与恢复)。

## 公开摘录范围

网页、订阅和公开数据使用来源编号、类别与精确截止日期组合简述。公开导出移除原文摘要、版权条款及其摘录，分类、费用和奖项证据仅保留来源等元数据。完整条件请到原公告核对。本地采集库仍保留原始观察。资格说明、字段复核及日期和开放状态所依赖的证据仍涉及原发布者内容，不能把整个数据集视作可自由再分发的语料。

## 本地检查

使用 Python 3.12–3.15 与 uv。在仓库根目录完成安装后，下列检查无需访问公告来源。

```powershell
uv sync --extra dev
uv run opindex init
uv run opindex status
uv run opindex sources check --offline
uv run python -m pytest
```

## 收录边界

经典来源见[登记表](sources/registry.json)，新接入的数据源见[结构化来源登记表](sources/aperture.json)。两者均标注审核方式。提取值附原文依据，证据缺失或冲突时隔离记录。新克隆不包含第三方网页快照，需完成获准的在线采集后才能重建完整索引。请勿用空数据库覆盖已发布目录。

客户端仅访问获准主机的 HTTPS 443 端口，限制请求频率与响应大小，遇到访问限制或验证页面即停止。静态门户无账户、跟踪或第三方脚本，Pages 只能用 HTML 元标签提供部分安全策略。参阅[安全说明](SECURITY.md)和[收录方法](docs/method.html)。

代码采用 [AGPL-3.0-only](LICENSE)，原始公告权利归各发布者所有。数据集的 license 字段使用 NOASSERTION，未向第三方公告统一授予许可。逐条核对 source.canonical_url 和 verification.field_evidence。未能确认转载权的内容只引用原始链接，不得作为开放语料再发布。
