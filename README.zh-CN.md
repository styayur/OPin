# Open Opportunity Index

查找比赛、资助、黑客松与征集公告。逐项核对来源原文、采集时间与风险提示。费用未说明时按未知处理，奖金池也可能覆盖多个奖项。报名截止时间请以主办方为准。

[浏览公告](https://styayur.github.io/OPin/) · [数据集](docs/data/opportunities.json) · [RSS](https://styayur.github.io/OPin/feed.xml) · [日历](https://styayur.github.io/OPin/calendar.ics) · [English](README.md)

[Horizon 开发接入指南](DISCOVERY.md) · [数据集规范](docs/data/dataset-v1-schema.json) · [快照质量](docs/data/quality.json)

## Compass 开发预览

[开发指南](DISCOVERY.md)介绍自愿填写的本地资格资料和保存搜索。匹配仅供参考，请核对官方条件。资料不会写入网址，普通搜索词可能出现在分享链接中。另见[变更记录](CHANGELOG.md)。

## Discovery v0.2.0-rc.1 候选版

开发分支默认展示开放及即将开放的机会。切换状态可查看历史与未知记录。筛选条件保存在网址中。
收藏只保存在本机浏览器，可导出 JSON 备份。界面支持中英文与浅色、深色和系统主题，公告保留来源链接。
切换数据库前请阅读[数据接口与部署说明](DISCOVERY.md)和[变更记录](CHANGELOG.md)。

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

仅抓取[已登记并通过审核的来源](sources/registry.json)。新增五个来源标记为自动审核。提取值附原文依据，证据缺失或冲突时隔离记录。新克隆不包含第三方网页快照，需完成获准的在线采集后才能重建完整索引。请勿用空数据库覆盖已发布目录。

客户端仅访问获准主机的 HTTPS 443 端口，限制请求频率与响应大小，遇到访问限制或验证页面即停止。静态门户无账户、跟踪或第三方脚本，Pages 只能用 HTML 元标签提供部分安全策略。参阅[安全说明](SECURITY.md)和[收录方法](docs/method.html)。

代码采用 [AGPL-3.0-only](LICENSE)，原始公告权利归各发布者所有。数据集的 license 字段使用 NOASSERTION，未向第三方公告统一授予许可。逐条核对 source.canonical_url 和 verification.field_evidence。未能确认转载权的内容只引用原始链接，不得作为开放语料再发布。
