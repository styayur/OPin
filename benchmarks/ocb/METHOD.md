# OCB v1 · OPin Cognition Benchmark

OCB 用固定公告核对字段、时点、证据、跨届去重和已知资格条件。所有画像都是合成的。题集与生产目录分开存放，评分程序只读输入。另见[数据设计](../../DISCOVERY.md)与[变更记录](../../CHANGELOG.md)。

[OCB v2 的离线复验与抽样边界](v2/METHOD.md)单独说明。两个版本保留各自的输入、分母和结果。

## 离线复验

在仓库根目录使用已按锁文件安装的开发环境，保留 [v0.9.1 的 Git 对象](https://github.com/styayur/OPin/tree/583e680074a6bcb81015f479228062a3ff383bb6)。浅克隆需要另行取得该提交。工作文件放到新的临时目录。以下命令假定当前目录下尚无同名输出。

~~~shell
git archive --format=zip --output=OCB-input.zip 583e680074a6bcb81015f479228062a3ff383bb6 docs/api/v1/observations.json docs/data/opportunities.json docs/data/status.json
python -m zipfile -e OCB-input.zip OCB-input
python -m tools.ocb --baseline OCB-input/docs --out OCB-input/report.json --gate
python -m pytest tests/test_ocb.py
~~~

[标签读取器](../../tools/ocb_cases.py)核验固定输入、盲标和题集的 SHA-256，CSV 统一使用 LF。评分没有下载、改写标签或重置证据时间的路径。JSON 的 `evaluated_at` 是字段测试时钟，资格测试逐题指定历史或过期时刻。v0.9.1 的已发布索引、实时页面和新版投影都不参与生成参考答案。评分在同一固定原料上运行当前待测版本的 `derive`、`describe`、`decide` 和 `consolidate`。

## 样本与核验层级

共 1,878 条真实公告，11 个来源，1,854 条英文、24 条中文。以公告元数据主语言分层。每一届会议或独立申请轮次单独计数。来源标识、官方项目网址或旧版稳定 ID 用于关联，重复键会终止测试。各层分开报告。人工签署核验数为 0。

| 分层 | 公告数 | 核验来源与边界 |
|---|---:|---|
| upstream_yaml | 992 | 直接读取 [CCFDDL 固定版](https://github.com/ccfddl/ccf-deadlines/tree/d8c34bbb1f62458250f96b9b3601d7e58296b5f4/conference)的 387 份含目标届次的 YAML，覆盖 2025–2028 全部目标届次和 10 个方向。独立标签与采集端 JSON 回执逐一比对。属于上游聚合数据核验，未逐个复核会议主办方官网。 |
| agent_review | 9 | 独立代理核对 [CERN 七项原始链接及定位](../../sources/veritas.json)的日内瓦截止日期，并对照 [OIST 学期表](https://www.oist.jp/admissions/research-internship/apply-research-internship)的春秋两轮申请截止和项目起止。 |
| receipt_cells | 853 | 在[固定回执](https://github.com/styayur/OPin/blob/583e680074a6bcb81015f479228062a3ff383bb6/docs/api/v1/observations.json)上独立解释原字段。包含 Simpler Grants 500、UKRI 126、Erasmus Mundus 189、Rocket Lab 34、Simbe Robotics 4。测量从保留字段到投影的转换，无法覆盖网络、HTML 解析漏行和未保留的限制。 |
| legacy_recheck | 24 | [既有盲标](../../tests/blind.csv)中三个中文来源的全部原可发布样本。按申报、提名、活动结束及月精度区别日期。历史标签在早期开发中已使用。独立代理另查阅八份留存征稿原页的费用语境，以原公告链接和编号定位。 |

[会议标签](v1/conferences.csv)保留相对 YAML 路径与 edition ID。原始轮次按公告顺序排列，缺值保持 TBD。日历选取基准日及之后的最近一轮，若已全部过去则取最后一轮。时间只核对到日，[上游规则](https://github.com/ccfddl/ccf-deadlines/blob/d8c34bbb1f62458250f96b9b3601d7e58296b5f4/README.md)允许默认时钟与时区。CCFDDL © 2021 遵循 [MIT 原文](../../docs/ccfddl-license.md)，其他上游各自保留权利。无需转载原始正文。

如需复核会议标签，下载 [GitHub 固定提交 ZIP](https://api.github.com/repos/ccfddl/ccf-deadlines/zipball/d8c34bbb1f62458250f96b9b3601d7e58296b5f4) 为 `upstream.zip`，用隔离环境生成独立副本。生产和日常评分不依赖 PyYAML。此命令只接受固定提交的公开归档，拒绝覆盖已有输出。

~~~shell
uv run --isolated --no-project --with PyYAML==6.0.3 python -m tools.ocb_reference upstream.zip rebuilt.csv
git diff --no-index --exit-code benchmarks/ocb/v1/conferences.csv rebuilt.csv
~~~

去重以 [v0.9.0](https://github.com/styayur/OPin/blob/9f1b536254c6b4f24d896140ad832d3376737a61/docs/api/v1/observations.json) 同源回执为第二次观测。两批相同的 989 行只存一份，通过旧时间、摘要及三条新增键的差量还原旧页，校验规范 JSON 摘要。正例为跨快照同届 989 对，反例为同一上游会议文件中的不同届次 846 对。该指标仅覆盖此关联范围。

## 资格与反例

[真实条件题](v1/decisions.json)包含 12 份真实公告与 48 次合成画像判断。独立代理在首次评分前按官方条件锁定预期。在读取固定输入时，只对该快照保留的条件下结论。多条画像共用同一规则，统计上存在关联。此组规模不足以证明整个机会库的误放率低于 1%。

- [CERN](../../sources/veritas.json) 的 Profile / Eligibility 逐项复核博士限制、国籍限制与有效时间。采用历史有效时刻和过期时刻。
- [电子学会承办单位资格](https://www.cie.org.cn/list_43/17104.html)、[会士提名](https://www.cie.org.cn/list_43/17107.html)和[全国高校在校生征稿](https://www.chinawriter.com.cn/n1/2026/0821/c403988-40783999.html)核对申请主体、提名、学籍与全日制要求。
- [Erasmus Mundus 项目通则](https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters)的 What you need 用于项目 101325330 的学位及等同资格路径。项目单独设置的附加条件仍需核实。
- [OIST](https://www.oist.jp/admissions/research-internship/apply-research-internship) 的 Eligibility 用于 2027 秋研究实习。旧回执保留学历路径，原公告另有在读者母校许可、学科适配等条件。判断与截止状态分开。

[逻辑向量](v1/synthetic.json)另有 48 例，覆盖条件、替代、豁免、排除、冲突、证据时钟、地区、提名和项目开始时年龄。[语义边界](v1/extraction.json)另有 14 例，覆盖费用、贷款、奖金池、资助、材料、活动模式、日期精度及双语学科。两组均独立统计，禁止混入真实公告分母。

## 指标解释

各指标给出分子 n、分母 d 和比值。分母为零时比值为 null，分母小于 30 时标记 low_support。按来源、语言、类型与核验层级查看明细。字段准确率按明确标注的槽位逐项计数，空值一致也计正确。精确率和召回率仅统计标注范围内的非空阳性值，错误的非空值同时造成误报和漏报。F1 分子为两倍正确阳性数，分母为预测与参考阳性数之和。多标签类型只核对指定目标标签是否出现。

证据对应率核对来源、同一行、观察时间与页面摘要，旧版条目核对标题证据的来源链接。明确资格结论另核对在期证据与逐项依据。没有保留全文的条目无法独立恢复已失效的原网页。误放率的分母为明确不符合，误排率的分母为已知条件符合。另列所有不应放行的情形。未知保留率覆盖部分符合与信息不足。可判断率只计已知条件符合和明确不符合两类。

首次资格评测命中 47/48。会士提名缺失曾返回未知，修复后相同题集为 48/48，属于回归结果。字段回放仍有两次漏提。旧 [17101](https://www.cie.org.cn/list_43/17101.html) 失联后无法安全发布旧截止日期，[40698949](https://www.chinawriter.com.cn/n1/2026/0410/c403988-40698949.html) 的免费说明未进入旧版结构化证据。两项均计入分母。完整字段结果与罕见类别见生成的 report.json。OCB 的 PASS 仅表示本项离线门禁通过。
