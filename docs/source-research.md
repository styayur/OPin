# Empiria 来源评估 · 2026-12-30

本节记录程序和代理对公开网页的定向核查。对照索引生成于 2026-12-30 07:14:45 UTC，包含 2,709 条去重记录。[研究矩阵](../sources/research-empiria.json)保存索引 SHA-256、研究请求时钟、HTTP 结果、正文摘要散列和美国资助项目的限定事实。它与[正式来源登记](../sources/aperture.json)、[生产健康状态](api/v1/health.json)和 OCB 独立评测分开。没有人工签署。

- 16:16–16:37 UTC 定向核查覆盖 94 个主机，234 次请求尝试，含 100 次 robots 请求。首批六个站点各重复一次政策检查，后续已去重。共有 168 次 HTTP 200、9 次代理拒绝和 1 次超时，其余为跳转或其他状态。访问结果只代表当时的研究环境。
- 仅检查官方公共页面和静态指向。机器人规则未允许、类型不明、跳转待核或请求被拒时停止该路径。不登录、不上传材料、不提交申请。正文和联系人信息不对外发布。页面标题和日期只作发现依据。
- 正式采集独立检查访问策略、主机预算、精确路径、条款及回执。登记只限定可采范围，实际收录取决于直连结果。研究时钟和抽样不能更新生产记录或延长证据时效。

## 本轮接入和已有来源深化

| 官方证据 | 已实现的核验和剩余限制 |
|---|---|
| [KAUST 招生](https://admissions.kaust.edu.sa/study/internships)与[项目目录](https://admissions.kaust.edu.sa/internship/search) | 当次目录 125 个项目，按项目 URL 区分，适用同一套 VSRP 条款。每人同时只能提交一份。全年接受申请，申请费为零，月津贴 USD 1,000，并提供住宿和往返机票。非四分制成绩、毕业一年内例外、语言豁免及申请次数仍需核实。抽查了[电池材料](https://admissions.kaust.edu.sa/internship/search/project/machine-learning-for-new-solid-state-battery-materials-discovery-)、[渔业评估](https://admissions.kaust.edu.sa/internship/search/project/upscaling-marine-fisheries-stock-assessment-in-the-red-sea)、[氨氢燃烧](https://admissions.kaust.edu.sa/internship/search/project/computational-modeling-of-ammonia-hydrogen-combustion-stability)三个项目页的申请按钮。总则与项目页最短时长分别为两个月和三个月，须逐项核实。不能将共享条件计作 125 份独立评测。 |
| [WHOI 2027 暑研](https://www.whoi.edu/what-we-do/educate/undergraduate-programs/summer-student-fellowship/)、[招生页](https://www.whoi.edu/what-we-do/educate/undergraduate-programs/summer-student-fellowship/ssf-admissions/)与[FAQ](https://www.whoi.edu/what-we-do/educate/undergraduate-programs/summer-student-fellowship/ssf-faqs/) | 三页共同核实开放、学业阶段、资格和资助，截止为 2027-02-01 23:59 EST。申请需简历、非正式成绩单和两封推荐信，获奖后需正式成绩单。另须答五道研究陈述短题，每题最多 200 词，可再加一名推荐人。这两项补查事实分别要求当批有对应证据。旧回执仅在招生页与已核对原件的 SHA-256 完全一致时附加，沿用原始有效期。[备选课题](https://www.whoi.edu/what-we-do/educate/undergraduate-programs/summer-student-fellowship/2027-potential-projects/)共用一个申请流程，按一个机会记录。 |
| [香港大学暑研](https://gradsch.hku.hk/news_and_events/news_and_future_events/summer-research-programme-2027) | 2027-01-04 10:00 至 02-03 17:00 香港时间。申请费 HKD 300，不退。完成课程后可获 HKD 10,000，金额受预算审批影响。保留低年级例外和未考语言即可递交的说明。须在窗口内重见当届证据后才能升级。 |
| [OIST 申请](https://www.oist.jp/admissions/research-internship/apply-research-internship)与[资助](https://www.oist.jp/admissions/research-internship/program-description) | 2027 秋期在 10 月开始，申请费 JPY 5,000。每工作日 JPY 2,400 津贴、往返机票和住宿来自项目说明。日期表和按钮不能单独确认当期开放。 |
| [NLnet 本轮公告](https://nlnet.nl/news/2026/20261103-call.html)及[申请表](https://nlnet.nl/propose/) | 本轮截止 2027-01-03 12:00 CET。申请页须同时提供本轮征集、日期和递交信息。初次项目 EUR 5,000–50,000 是申请额。单列开源许可、项目说明、预算、申请人类型和[维护范围](https://nlnet.nl/funding/faq/)。 |
| [UKRI 目录](https://www.ukri.org/opportunity/)、[国际大洋钻探](https://www.ukri.org/opportunity/uk-international-ocean-drilling-programme-moratorium-awards/)和[MRC](https://www.ukri.org/opportunity/mrc-research-grant-applicant-led/) | 离线核查 11 页中 110 个条目，38 项可识别明确必要条件。只对单条完整语句支持的受邀或英国合格研究机构限制生成条件。机构所在地不能推出申请人国籍。项目上限、总预算、个人津贴分别处理。按 [UKRI 使用条款](https://www.ukri.org/about-us/terms-of-use/)标注归属。 |
| [东京大学 Amgen](https://www.u-tokyo.ac.jp/en/prospective-students/amgen_program.html)与[悉尼大学铜基材料](https://www.sydney.edu.au/scholarships/b/scholarship-in-novel-high-performance-copper-based-materials-.html)、[能量采集](https://www.sydney.edu.au/scholarships/b/thales-scholarship-of-energy-harvesting.html) | 另批登记的院校证据，见登记表中的政策和时间。前者绑定既有 2027 ID，保留返校和英语授课证明的条件。后两项按研究型学位、录取或就读条件、导师要求及各自的滚动日期表核实。目标学位和申请人已取得的资格分开。 |

## 暑校补查

本轮另行抽查 [Utrecht Summer School](https://utrechtsummerschool.nl/) 143 门课程中的三门。S17 Python 有早鸟开放说明，T15 责任 AI 对学生和新校友的优惠有条件，T17 数字孪生要求技术背景与动机信，但不同栏目的授课日互相矛盾。课程各自可选，共用申请与付款流程。目录另有明确关闭项目，不推断整批开放。这三项仍需逐项建模费用和条件、核查日期并登记定向采集权利。[LSE](https://www.lse.ac.uk/) 网站条款第 9.3 节限制深链，未纳入定向采集。以上研究不进入生产计数。

## 中文官方公告

[大连海事大学](https://www.dlmu.edu.cn/wzsy/hzjl.htm)及[大连理工大学国际处](https://dutdice.dlut.edu.cn/)的 robots 检查均为 404，公开公告返回 HTML。未获得整页转载授权。只登记四个明确的公告 URL，按学校署名，保留条款事实。程序要求标题、发文日和规范化公告正文的 SHA-256 一致。变更须复评，不访问附件、校内系统或第三方表单。三份大工公告共用一个主机预算，独立计时。校内限定、年度冲突或缺乏开放声明的记录保留在待核实层。

| 公告和发布日期 | 资格、费用、时间与处理 |
|---|---|
| [大连海事大学海事管理硕士](https://www.dlmu.edu.cn/info/1665/212808.htm) · 2026-11-17 | 2027-05-05 截止，本科学历及学士学位，或专科加无限航区船长或轮机长证及相应资历。四种英语成绩路径，要求两年内官方送分。报名费 200、学费 115,000、教材 5,000、全年住宿 2,400，均为人民币。未证实受理起点。 |
| [伍斯特学院暑课](https://dutdice.dlut.edu.cn/info/1007/22290.htm) · 2026-12-17 | 2027-03-30 截止。本校在读本科生或研究生，还需校内申请。两周套餐 GBP 4,430，可优惠至 3,930。往返、签证、保险等自理。全球招生说明不能替代本校通道要求。 |
| [莫斯科与圣彼得堡互换奖学金](https://dutdice.dlut.edu.cn/info/1007/22280.htm) · 2026-12-17 | 校内 2026-12-21 至 2027-01-05，国家平台另有 2027-01-05 至 01-16 的窗口。校方推荐函日期却为 2026-01-18，保留冲突，未推改年份。博士、访学路径共用校内通知。 |
| [亚琛 4+2 培养](https://dutdice.dlut.edu.cn/info/1007/22010.htm) · 2026-11-23 | 已启动校际报名，2027 提前批于 2026-12-31 截止。本科在线课 EUR 9,500、两年硕士 EUR 24,000、培训管理 CNY 38,000。申请时可走口试替代，硕士录取须另满足语言和结课要求。 |

| 其他官方入口 | 研究结论和未接入原因 |
|---|---|
| [国家留学基金委](https://www.csc.edu.cn/)与[中国科协](https://www.cast.org.cn/) | 基金委政策请求返回 HTML，未继续采集。可从上述大工通知确认校内通道，国家级细则待核。科协首页可读，[科创公告栏目](https://www.cast.org.cn/xs/TZGG/index.html)在本次静态结果中未提供可用条目。 |
| [中国造船工程学会](https://www.csname.org.cn/)、[中国海洋学会](https://www.cso.org.cn/)与[中国航海学会公告](https://www.cinnet.cn/zh-hans/notes1) | 前两站政策检查为 503。航海学会可见标准立项和征求意见，船舶自动驾驶比赛为结项报道，未证实当届学生报名。 |
| [机械工程学会](https://www.cmes.org/notice/010c5f85554e440e99d702008b58a26f.html)、[中国金属学会](https://www.csm.org.cn/col/col6291/art/2026/art_a2c7fffaba614ded893020a092878872.html)与[工程实践竞赛](https://www.gcxl.edu.cn/) | 机械赛 2026 年 3–11 月分赛道限额，学校报名。冶金赛可个人或至多四人组队，校方须盖章，创意赛报名已在 4 月结束。工程实践赛事旧站未给出新一届有效窗口。 |
| [武汉理工大学国际教育](https://www.whut.edu.cn/guojijiaoyu/gjjyxm/)与[学术交流](https://www.whut.edu.cn/hezuojiaoliu/xsjl/) | 静态项目栏未返回当届招生，学术交流可见 2023 年讲座。国际处和教务处政策检查为 503。 |
| [上海交大暑研见习](https://jwc.sjtu.edu.cn/info/1258/125971.htm)与[哈尔滨工程大学](https://www.hrbeu.edu.cn/) | 交大 2026 年公告面向校内科研单位征集低年级见习岗，未证明对外开放。哈工程国际处及启航网的政策检查为 503。 |
| [华中科技大学国际交流](https://www.hust.edu.cn/hzjl/gjjl.htm)与[浙江大学](https://www.zju.edu.cn/) | 华科国际处及本科生交流平台政策检查为 503。浙大首页静态 HTML 未见合格的当届窗口，部门候选主机访问受研究环境限制。 |
| [天津大学夏令营](https://www.tju.edu.cn/zsjy/xly.htm)与[海洋学院](https://www.tju.edu.cn/info/1044/1231.htm) | [建筑学院 2026 级夏令营](https://arch.tju.edu.cn/info/1165/5151.htm)实际发文于 2025-06-27。环境学院链接返回 404。海洋学院介绍往年交流经历，不能证明新一届招募。 |
| [西工大境外毕设](https://guoji.nwpu.edu.cn/info/1030/10043.htm)与[冬令营](https://guoji.nwpu.edu.cn/info/1030/10013.htm) | 2027 届本科毕业设计限本校，院系统一于 2026-12-31 报送。冬令营虽有每人 CNY 10,000 的一次性资助，报名在 2026-12-06 已截止。 |

## 美国资助公告与其他既有来源

[公开检索页](https://simpler.grants.gov/search)给出申请人类型的筛选汇总，不能分配到每个项目。保持原有每批最多 20 个目录页和每两秒最多一次请求。额外的定向研究没有新建生产详情轮询任务。

- 从对照索引选择 13 条学生、科研和海洋等公告，逐条核对 UUID、标题、主管单位、资助编号和截止日期。检查资格栏和附加条款，5 条面向机构，3 条限本人提交，3 条可含个人，2 条仍需另核正式申请主体。逐行金额为项目授予上下限，不能一律视作个人补助。保留官网所示跳转地址，未登录或尝试提交。样本为定向选择，比例不能外推。
- [REU](https://simpler.grants.gov/opportunity/19553c47-f333-4b57-b6c3-74f38305903f)描述站点负责人要求，学生另向站点申请。[S-STEM](https://simpler.grants.gov/opportunity/521e78f6-0598-41f6-bebd-6b6c086adb20)面向高校。[数学博士后](https://simpler.grants.gov/opportunity/793e4716-44ff-4f29-9a06-326f00e9bae9)由本人申请，另有美国身份和博士学位窗口。[兼捕减量工程](https://simpler.grants.gov/opportunity/9bffe3e0-30da-4eab-ae75-ee47e29fca88)和[蓝鳍金枪鱼研究](https://simpler.grants.gov/opportunity/9e1fb21e-b96a-4daf-a0ad-0b3b2f53cbbe)列个人路径，联邦机构、境外组织限制须分项核实。
- [Simpler API 导出](https://wiki.simpler.grants.gov/product/api/extracts.md)需密钥，接口路径的访问政策也有限制。[Grants.gov XML](https://www.grants.gov/xml-extract)的下载主机拒绝政策请求，未取文件。传统详情只见脚本外壳。NIH 政策请求及 NSF 的补充详情响应被拒，均停止。
- [Erasmus Mundus](https://www.eacea.ec.europa.eu/scholarships/erasmus-mundus-catalogue_en)对照索引有 189 条待核实。已保留已毕业、最后学年且入读前毕业或受认可等效资历的备选路径，缺逐课程当届报名和奖学金证据。[CERN](https://careers.cern/)的 7 条待核实记录不随招聘网页存在而升级。另批检查的 SmartRecruiters 接口及 EURAXESS 搜索路径受政策限制。
- [Greenhouse](https://developers.greenhouse.io/job-board.html)和 [Lever](https://github.com/lever/postings-api)沿用单位职位板，目录不能单独支持应聘国籍、学位、费用或实时开放。暂停的主机不转用其他路径。未通过新增商业职位板扩大规模。[CCFDDL](https://github.com/ccfddl/ccf-deadlines)按 [MIT 许可](ccfddl-license.md)提供截稿线索，140 条待核实、852 条存档，不能确认投稿或个人参赛窗口。

## 国际项目与海洋工程

| 入口 | 截至本次核查的限制 |
|---|---|
| [DAAD](https://www.daad.de/)、[EPFL](https://www.epfl.ch/)和 [ETH](https://inf.ethz.ch/) | 政策入口分别跳转、返回 HTML 及附带 Retry-After。没有取得本批可核实的项目详情，不宣称主机不可用。 |
| [Max Planck 生物物理实习](https://www.pks.mpg.de/de/biophys-internship)、[UBC 统计暑研](https://www.stat.ubc.ca/summer-undergraduate-research) | 前者虽保留开放用语，截止为 2026-11-29。后者说明 2027 项目待发布，NSERC、SURE 和 WLURA 资格须分开。 |
| [A*STAR](https://www.a-star.edu.sg/)、[NUS](https://ims.nus.edu.sg/)、[NTU](https://www.ntu.edu.sg/) | 前两项分别遇到 308 和政策请求超时。NTU Global Connect 公布 2027-01-15 至 02-15 的申请期及 SGD 5,000。依据网站条款只列首页，不深链或定期采集。 |
| [HKUST](https://summercampus.hkust.edu.hk/summer-school-ug-application)与[CUHK](https://www.summer.cuhk.edu.hk/surp/) | HKUST 2027 面向在海外非中国院校就读的全日制本科生，学校属性不能改为国籍要求。通常需完成两年学习，另有例外。未获提名者仍需学校签署认可表。CUHK 政策请求 503。 |
| [东京大学 UTRIP](https://www.s.u-tokyo.ac.jp/en/utrip/apply-now/index.html)与 [POSTECH](https://ir.postech.ac.kr/) | 前者要求在日本境外就读且暑研后返校，2026-12-25 已截止。后者入口跳转，未确认外校国际生资格。 |
| [NASA 实习](https://www.nasa.gov/learning-resources/internship-programs/) | OSTEM 和 Pathways 列美国公民要求，2027 暑期截止日不代表其他身份也可参与。 |
| [IMO](https://www.imo.org/)、[SNAME](https://sname.org/scholarships)、[RINA](https://www.rina.org.uk/)和 [DNV](https://www.dnv.com/) | IMO 政策请求跳转。SNAME 本科奖学金列 6 月 1 日但缺年度，细则链接跳转。RINA 声明 30 秒爬取间隔，研究客户端未继续请求。DNV 招聘入口跳转。 |
| [密歇根大学船海研究](https://name.engin.umich.edu/research/)、[美国海军学院](https://www.usna.edu/NAOE/index.php)与 [Marine Energy Wales](https://www.marineenergywales.co.uk/) | 可确认研究方向、实验室或行业活动，未据此核实本届开放实习。MARIN 和南安普顿大学所查候选路径返回 404。 |
| [ABB](https://www.abb.com/)、[Wärtsilä](https://www.wartsila.com/)、[ASME](https://www.asme.org/conferences-events/competitions)和 [SAE](https://www.sae.org/) | 两个设备企业候选路径为 404，不能据此否定其他官方渠道。ASME 目录列设计与增材制造赛，详情静态内容缺当期规则。SAE 活动入口为 202。 |

在仓库根目录用项目 Python 执行下列离线检查，输入可以换成任意同版索引。输出列出快照时间、SHA-256、13 项定向检索的逐项 ID、并集去重数、层级和已审美国项目的重合 ID。只有原研究环境留有私有响应时才能另作美国详情重放，普通检查的重放数为零。

    uv run python tools/source_research.py docs/api/v1/index.json

先看输出中的 `baseline`。为 `true` 时，输入文件的 SHA-256 与本次研究使用的索引一致。为 `false` 时，`maritime_search` 仍给出所选快照的结果，请按其中的 `as_of`、`denominator` 和 `matches` 解读。换用更新的索引后，命中数可能与下文不同。

检索限标题、学科和项目名，统一字符宽度、大小写和连字符。覆盖轮机工程、船舶工程、海洋工程、船舶推进、海事技术、船舶设计、近海工程、航运脱碳、可持续航运、海洋机器人、海洋能、船用机械与热能工程。对照索引匹配 3/2,709，分别为 Erasmus 海岸与海洋工程硕士、船舶工程实习和热工实习，均待核实。宽口径的海洋科学或机构名称不能直接计作轮机工程岗位。该检索不修改产品的分类或资格。

## 四个固定场景的官网抽核

下列材料用于解释固定画像的限制，不计作线上查询命中。真实候选数、保留未知和严格命中须在同一指定索引及评价时间另算。

| 场景 | 当次官网证据与排除原因 |
|---|---|
| A · 中国大陆轮机本科生 | WHOI 在本轮开放，供住宿，每周 USD 743，旅补最高 USD 740。建议 5 月末至 6 月中到达，持续 10–12 周，日期须与导师协商。国际参与须核实签证、出行和研究安全限制，校方另列 14% 扣税。开始前须完成大三课程且未毕业，不能由本科学历直接推知。海洋工程方向和 KAUST 燃烧课题也不自动等于轮机方向。 |
| B · 材料本科生 | [RoboBoat 2027](https://roboboat.org/programs/2027/)团队至少三人，全日制学生占比至少 75%，报名费 USD 1,500。2026-12-01 报名结束，2027-01-13 为后续交件。上述冶金赛也缺本届国际个人通道。 |
| C · 独立维护者 | NLnet 接受个人和改进项目，纯维护不合格。[OTF 可持续基金](https://www.opentech.fund/funds/free-and-open-source-software-sustainability-fund/)明确停收。[Sovereign Tech Fund](https://www.sovereign.tech/programs/fund)可支持维护，成本须超过 EUR 50,000，另有合同签署权、项目历史、生态依赖及重复公共资助限制，未证实本轮个人通道。[Outreachy](https://www.outreachy.org/docs/applicant/)为有日程限制的实习。 |
| D · 海外英语授课学生 | [Schwarzman](https://www.schwarzmanscholars.org/admissions/)上届已关，下一轮全球申请期为 2027 年 4–9 月。本科主要授课语言为英语至少两年，或硕士及以上英语学习至少两年，可豁免考试。画像未给出年数。[Gates Cambridge FAQ](https://www.gatescambridge.org/apply/frequently-asked-questions/)明确奖学金自身无英语分数门槛，但入学另核。[时间表](https://www.gatescambridge.org/apply/timeline/)中相应课程通常于 2026-12-08 或 2027-01-06 截止，还要遵守可能更早的课程申请日。 |

## 补充核查与正式回放

下列检查与上方 94 主机的研究批次分开。原始页面不进入公开附件。受保护主线在每次采集前对登记路径单独核对 robots，保留最少的条件事实、机构归属与官网链接。

- [东京大学 Amgen 2027](https://www.u-tokyo.ac.jp/en/prospective-students/amgen_program.html) 的主办校指南与原项目页按原 ID、学校和届次绑定。校方给出日本时间 2027 年 2 月 1 日 15 时截止。要求亚洲高校在读本科生，完成一年级课程、项目后仍有学期、英语能力及可接受的授课语言证明需要分别核实。280,000 日元补助附参与条件，保险须自理。遵守[校方使用条件](https://www.u-tokyo.ac.jp/en/general/site_policy.html)。
- 悉尼大学两份工程研究奖学金的开放及截止栏均明确为持续接受申请，且分别链接到对应表单。[铜基材料](https://www.sydney.edu.au/scholarships/b/scholarship-in-novel-high-performance-copper-based-materials-.html)面向研究型硕士或博士，涉及荣誉学位、同等学历和获批境外起读的例外。[能量采集](https://www.sydney.edu.au/scholarships/b/thales-scholarship-of-energy-harvesting.html)要求博士方向，并在申请前联系导师。页面摘要所列 35,950 澳元与可按年调整的 RTP 条款分开，年度 5,000 澳元运营费用需凭票报销。两项均要求相应的无条件录取或在读身份，导师提名属于评选阶段。只索引事实及地址，保留[学校版权](https://www.sydney.edu.au/disclaimer.html)，不访问表单。
- 悉尼大学[海洋机器人奖学金](https://www.sydney.edu.au/scholarships/b/postgraduate-research-scholarship-in-marine-robotics.html)仍见于目录，详情已于 2025 年 3 月 31 日截止。[储氢合金](https://www.sydney.edu.au/scholarships/b/embrittlement-tolerant-alloys.html)和[低排放建筑传热](https://www.sydney.edu.au/scholarships/b/postgraduate-research-scholarship-in-heat-and-mass-transfer.html)的历史窗口也已结束。均未作为新增机会。昆士兰大学和墨尔本大学的公开检索入口不足以逐项确认资格和可再用范围。
- [首次采集](https://github.com/styayur/OPin/actions/runs/52793306498)命中了全部 38 个待核目录，共得到 189 条有效记录。因证据排序差异先隔离，经摘要和回放核验后合入。六个经典来源按各自时钟更新。[后续运行](https://github.com/styayur/OPin/actions/runs/52796028718)只轮询了大连海事、大连理工和悉尼大学三个到期来源，两次均由工作流手动触发。
- 公开目录的可决策项目没有覆盖全部现实条件。KAUST 各项目有单独的申请路径，共用同一份 VSRP 通则。UKRI 的复合机构条款和部分邀请制资助仍需逐项核实。与第三方平台共用目录的雇主按平台另行合并。详见[定义和复验步骤](../DISCOVERY.md#empiria-v0101)。

# Cognition 来源评估 · 2026-12-29

每个候选分别检查发布者、当届入口、采集权限及可发布字段。仅在[登记表](../sources/aperture.json)内的精确端点允许定期访问。登记不代表已有有效记录。实际请求仍先校验 robots，失败时保留上次证据及其原时间。以下判断由代理复核，无人工签署。参见[数据指南](../DISCOVERY.md)、[来源健康](api/v1/health.json)和[变更记录](../CHANGELOG.md)。

## 纳入范围

- [Greenhouse 公开岗位接口](https://docs.greenhouse.io/job-board.html)使用招聘方独立发布的目录。保留岗位编号、标题、原位置和官方入口。逐个雇主的样例链接登记在 board_review。仅有列表记录的岗位列入待核实。业务、设计类实习不会因发布者涉及海洋或航空而自动带上工程学科标签。[Lever](https://github.com/lever/postings-api) 的访问策略受阻时暂停同一主机，未访问的目录不计入贡献。
- [Mozilla 2027 Fellowship](https://www.mozillafoundation.org/en/what-we-do/grantmaking/fellowship/2027-call-for-applications/) 使用[网站许可](https://www.mozillafoundation.org/en/meet-mozilla/website-licensing/)，仅提取申请轮次及独立方向的补贴和项目预算。首轮已结束，后续受邀提交不得算作新开放机会。
- [OIST 项目说明](https://www.oist.jp/admissions/research-internship/program-description)只提供住宿、交通、津贴等补充证据。[NLnet 总则](https://nlnet.nl/foundation/request/application.html)允许个人申请，[FAQ](https://nlnet.nl/funding/faq/)区分纯维护和改进。[NSF 25-514](https://www.nsf.gov/funding/opportunities/s-stem-nsf-scholarships-science-technology-engineering-mathematics/nsf25-514/solicitation)限定高校提交，按机构、项目编号和标题联合绑定。遵循 [NSF 公开材料政策](https://www.nsf.gov/policies/digital)。这些说明页不单独计为项目，不更新主公告的观察时间。正式结果取决于独立直连回执。只保留条件事实、定位和链接。
- [Grants.gov 日导出](https://www.grants.gov/xml-extract)允许导入，12 月 29 日的 ZIP 约 78.6 MB。下载主机的 robots 请求被拒，未下载。未放宽上限，未使用需要密钥的替代接口。

## 中文、工程和海事候选

| 核对入口 | 暂不纳入的原因 |
|---|---|
| [留学基金委](https://www.csc.edu.cn/)与[中国科协天津赛区](https://www.cast.org.cn/xw/dfkx/TJ/art/2026/art_da88353cacca4fdd8051ad95545b5b83.html) | 未核实新年度面向个人的统一入口。地方赛区启动报道无法证明全国报名状态。 |
| [机械工程学会](https://www.cmes.org/notice/010c5f85554e440e99d702008b58a26f.html)和[中国金属学会](https://www.csm.org.cn/col/col6291/art/2026/art_a2c7fffaba614ded893020a092878872.html) | 机械赛按赛道、学校及配额区分，冶金赛覆盖材料、能源等专业。未获得下一届分赛道条件和稳定的元数据复用依据。 |
| [中国航海学会](https://www.cinnet.cn/)与[中国造船工程学会](https://www.csname.org.cn/) | 本机首次政策请求分别返回 502 和连接失败。学会奖项及航行器分区赛不得外推为全球个人入口。 |
| [CCF](https://www.ccf.org.cn/Media_list/cacc/2026-09-28/935857.shtml)与[中国电子学会](https://www.cie.org.cn/list_43/17107.html) | CCF 区域赛需核对届次及再用边界。CIE 沿用已登记入口，会士提名与个人自行提交分别处理。 |
| [IMO](https://www.imo.org/en/ourwork/ero/pages/internship-default.aspx)、[SNAME](https://sname.org/scholarships)与[RINA 渡船设计](https://www.rina.org.uk/Fourteenth-Annual-International-Student-Design-Competition-for-Safe-Affordable-Ferries-2026-2027-2) | IMO 的 robots 跳转待核，SNAME 的[版权政策](https://sname.org/copyright-policies)及具体资助限制需逐项确认。船舶设计项目需核实承办方和组队条件。 |
| [EURAXESS 海洋博士网络](https://euraxess.ec.europa.eu/jobs/486123) | 按雇主和研究方向核对，不能把博士岗位列成本科暑期项目。未确认允许批量再发布的完整字段范围。 |

## 教育、科研与开源候选

| 核对入口 | 需要继续核实的条件 |
|---|---|
| [DAAD 南亚](https://www.daad.in/en/find-funding/cooperation-programmes-and-funding-south-asia/)、[ESA](https://www.esa.int/careers/careers/launch-your-career/entry-level-programmes/student-internships) | 未找到足以证明 WISE 本轮开放的原始申请入口。ESA 保持旧登记，硕士年级要求不能外推给本科生。 |
| [ETH Zürich](https://inf.ethz.ch/studies/summer-research-fellowship/how-to-apply.html)、[EPFL](https://www.epfl.ch/education/bachelor/enhanced-learning-programs/summer-in-the-lab-internship-program/eligibility-criteria-and-application/)、[Max Planck](https://www.pks.mpg.de/de/biophys-internship) | 逐项目核对毕业时间、校内资格和研究方向，暂无统一授权的数据接口。 |
| [KAUST](https://admissions.kaust.edu.sa/study/internships)、[NUS RIPS 2027](https://ims.nus.edu.sg/events/rips2027/)、[NTU](https://www.ntu.edu.sg/) | 常设项目与年度名额分开。须复核年级、申请人所在高校和具体授权，尤其是 NTU 使用条款。 |
| [HKUST](https://summercampus.hkust.edu.hk/summer-school-ug-application)、[HKU](https://gradsch.hku.hk/news_and_events/news_and_future_events/summer-research-programme-2027)、[CUHK](https://www.summer.cuhk.edu.hk/surp/) | HKUST 的已修学年与例外条件需保留。HKU 与 CUHK 的本机政策请求未连通。 |
| [东京大学 UTRIP](https://www.s.u-tokyo.ac.jp/en/utrip/apply-now/index.html)、[POSTECH](https://ir.postech.ac.kr/)、[UBC](https://www.stat.ubc.ca/summer-undergraduate-research)、[ANU](https://momentum.anu.edu.au/study/summerscholarships/) | UTRIP 要核实项目后返校条件。POSTECH 须区分校内和国际申请者，UBC 不同奖项需分开。东京大学和 ANU 的本机政策请求未连通。 |
| [GSoC](https://summerofcode.withgoogle.com/how-it-works/)、[Outreachy](https://www.outreachy.org/docs/applicant/)、[OSPP](https://summer-ospp.ac.cn/) | GSoC 沿用原登记。Outreachy 涉及校历所在半球与时间投入，OSPP 的政策入口跳转。旧季资料不作为新季申请依据。 |
| [Linux Foundation](https://mentorship.linuxfoundation.org/)、[CNCF](https://www.cncf.io/blog/2026/12/21/cncf-celebrates-successful-mentees-from-lfx-mentorship-2026-term-3/)、[GitHub 开源安全基金](https://github.blog/news-insights/company-news/announcing-github-secure-open-source-fund/) | LFX 导师计划、结项报道、维护者基金和企业招聘分别对待。未核实新一轮开放声明和可持续复用条件。 |

# Aperture 来源评估 · 2026-12-27

| 来源 | 实测和收录界限 |
|---|---|
| [UKRI Funding finder](https://www.ukri.org/opportunity/) | 逐行绑定标题、详情、开放状态和日期。英国时间按 Europe/London 转换。页面明确无截止时保留空值。UKRI 内容按[使用条款](https://www.ukri.org/about-us/terms-of-use/)标注归属，第三方材料另计。 |
| [Simpler.Grants.gov](https://simpler.grants.gov/search) | 限前 20 页公开目录，每两秒最多一次请求。单独保存公告编号、详情 UUID、机构、发布日期、状态和截止日期。按资助编号跨渠道去重。同名不同编号项目保留编号区别。只有同一行明确 Open 才进入时效判定，受邀和定向申请单独提示。[状态释义](https://www.grants.gov/help/search-grants/search-grants-tab)。 |
| [Erasmus Mundus](https://www.eacea.ec.europa.eu/scholarships/erasmus-mundus-catalogue_en) | 目录中只保留可唯一配对的项目名称和欧盟项目链接。另取[一般学位要求](https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters)。年级、等效学位、报名时间和奖学金名额需向项目方确认。仅入雷达。归属与许可参见[欧盟说明](https://commission.europa.eu/legal-notice_en)。 |
| [CCF-Deadlines](https://github.com/ccfddl/ccf-deadlines) | 公开数据集按[MIT 许可](ccfddl-license.md)引用。按全名、简称和年度区分届次。默认时间与多轮截稿不能作为官方确认。 |
| [OIST](https://www.oist.jp/admissions/research-internship/apply-research-internship) 和 [NLnet](https://nlnet.nl/propose/) | 仅记录申请周期、资格片段或截止日期。资格年级与欧洲关联要求需另行核实。 |
| [Greenhouse](https://developers.greenhouse.io/job-board.html) 和 [Lever](https://github.com/lever/postings-api) | 各单位公开职位板只收实习等线索。去除项目管理岗位和重复条目，无开放声明时仅入雷达。来源数按独立单位板统计，同时披露共享平台。 |
| [EU Funding & Tenders](https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/support/apis) 和 [Grants.gov](https://www.grants.gov/api/common/search2) | 仅允许官方只读搜索。首次直连 robots 环节未通过，暂停。另测 [Grants.gov RSS](https://www.grants.gov/connect/rss-feeds)，响应无法按订阅解析，未采信。若恢复，按[官方状态解释](https://grants.gov/help/search-grants/search-grants-tab)和[使用条款](https://www.grants.gov/api/terms-conditions)复核。 |
| [Eurodesk](https://eurodesk.eu/our-work/eurodesk-opportunity-finder/) 与 [SimplifyJobs](https://github.com/SimplifyJobs/Summer2027-Internships) | 适合发现项目。未确认可稳定再发布的授权和逐项官方证明，暂不导入。 |
| [GSoC](https://developers.google.com/open-source/gsoc/timeline) 与 [CERN](https://careers.cern/) | 复用原有适配器、条件证据与检查点。用实际抓取时刻判定同一轮证据。 |

详细白名单、暂停原因与采集预算在 [Aperture 登记表](../sources/aperture.json)，历史筛查结论按当时状态保留。

# Horizon 候选预筛 · 2026-12-26

以下为官方公开页面检索线索。全部保持 HOLD。没有运行采集器、登录、下载附件或扩大来源白名单。表中预算是供审核的每周期请求上限建议，包含 robots 和详情。政策、实际成本、解析稳定性、独立事实核验和多周期运行均未验收。先确认获取和字段再分发许可，再决定是否允许试采。

| P0 候选与出处 | 用途和主要风险 | 建议预算 |
|---|---|---|
| [哈尔滨工业大学赛事站](https://12umic.hit.edu.cn/2026/1215/c20012a409384/page.htm) | 机械设计、数字孪生。正式报名面向通过预报名的队伍，不能作为面向所有学生的新入口。与[首号通知](https://12umic.hit.edu.cn/2025/0321/c20012a364782/page.htm)按届次和分赛道核对。 | 3 |
| [哈尔滨工程大学](https://qihang.hrbeu.edu.cn/2026/0626/c3223a350159/page.htm) | 海洋航行器东北区域赛。不得将分区要求外推到全国，也不能将[中国海洋大学宣讲会](https://coe.ouc.edu.cn/2026/1120/c29592a542225/page.htm)当作报名。 | 2 |
| [湖南师范大学教务处](https://jwc.hunnu.edu.cn/info/1093/11074.htm) | 节能减排。校赛和省赛、国赛分开，校内推荐时间不代表全国截止。 | 2 |
| [上海交通大学教务处](https://jwc.sjtu.edu.cn/info/1258/125971.htm) | 本科科研见习。将[院系岗位页](https://cs.sjtu.edu.cn/jxsj_kcsj_sqbks.html)作为待独立审批的另一主机。 | 2 |
| [西湖大学理学院](https://science.westlake.edu.cn/newsevents/news/202601/t20260128_64481.shtml) | 物理科研实习。标题中的开放表述不能沿用到下一期。 | 2 |
| [Caltech SURF](https://sfp.caltech.edu/undergraduate-research/programs/surf) | 本科研究。[申请说明](https://sfp.caltech.edu/undergraduate-research/programs/surf/application_information)要求导师事先支持，门户入口不能单独证明资格和开放状态。 | 3 |

# Discovery candidate review • 2026-12-18

Automated pre-screen by Codex. The table records one robots request per host and at most
one HTTPS entry request, with the OPin client, local tunnel, no redirects and 0.65 requests/s
per host. A hold means no entry request after an unavailable policy, a restriction or a delay
directive. A missing file does not establish permission. Feed counts refer only to advertised
RSS and Atom links. Page titles identify responses and do not prove institutional ownership.
The registry remains the sole authority for collection. No new approval was granted.

| Candidate | Robots | Entry response | Decision |
|---|---|---|---|
| <https://www.kaggle.com/competitions> | 404 | 200 AI Competitions and Hackathons / Kaggle feeds=0 | JS shell, API rights and authentication unresolved |
| <https://devpost.com/hackathons> | 200 | 403 | Hold at access check |
| <https://summerofcode.withgoogle.com/> | 404 | 200 Home / Google Summer of Code feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://mentorship.lfx.linuxfoundation.org/> | connect | hold | Hold at access check |
| <https://www.outreachy.org/apply/> | 404 | 200 Apply to Outreachy - Outreachy feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://www.mlh.com/seasons/2027/events.md> | 200 | 200 text/markdown feeds=0 | New season, event dates alone do not establish registration |
| <https://www.drivendata.org/competitions/> | 200 | 200 Competitions feeds=0 | Existing channel, no new scope |
| <https://www.datafountain.cn/competitions> | 404 | 200 数据科学竞赛/大数据 Competitions - DataFountain feeds=0 | Existing channel, no new scope |
| <https://grand-challenge.org/challenges/> | connect | hold | Hold at access check |
| <https://www.ccf.org.cn/> | 200 | 200 feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://www.cie.org.cn/list_43/> | 200 | 200 通知公告-中国电子学会 feeds=0 | Existing channel, no new scope |
| <https://www.cmes.org/> | 200 | 302 | Hold at access check |
| <https://www.csee.org.cn/> | 404 | 200 欢迎访问中国电机工程学会门户网站 feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://www.caa.org.cn/> | 404 | 200 中国自动化学会 feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://www.csname.org.cn/> | connect | hold | Hold at access check |
| <https://www.whut.edu.cn/> | 404 | 200 武汉理工大学欢迎您 feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://sie.pku.edu.cn/xwgg/tzgg/index.htm> | 404 | 200 通知公告_北京大学创新创业学院 feeds=0 | Existing channel, no new scope |
| <https://www.nsfc.gov.cn/> | connect | hold | Hold at access check |
| <https://www.csc.edu.cn/> | 200 | 412 | Hold at access check |
| <https://www.daad.de/en/> | timeout | hold | Hold at access check |
| <https://www.european-funding-guide.eu/> | 200 | hold | Hold at access check |
| <https://www.scholarships.gc.ca/> | 404 | 302 | Hold at access check |
| <https://www.nsf.gov/funding> | 200 | 403 | Hold at access check |
| <https://www.grants.gov/> | connect | hold | Hold at access check |
| <https://www.chinawriter.com.cn/403982/403988/index.html> | 404 | 200 征文--活动--中国作家网 feeds=0 | Existing channel, no new scope |
| <https://www.bjp.org.cn/kphd/sy/list.shtml> | 404 | 200 科普活动- 北京天文馆 feeds=0 | Existing channel, no new scope |
| <https://www.namoc.org/> | connect | hold | Hold at access check |
| <https://www.cpanet.org.cn/> | 403 | hold | Hold at access check |
| <https://www.worldphoto.org/sony-world-photography-awards> | 200 | 200 Sony World Photography Awards / World Photography Organisation feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://www.artscouncil.org.uk/> | 200 | hold | Hold at access check |
| <https://www.arts.gov/grants> | 200 | hold | Hold at access check |
| <https://www.unesco.org/en> | connect | hold | Hold at access check |
| <https://www.hackerearth.com/challenges/> | 200 | 200 Compete / HackerEarth feeds=0 | Hold for identity, terms, stable detail and field review |
| <https://tianchi.aliyun.com/competition/> | 200 | 200 天池大数据竞赛_天池大赛-阿里云天池 feeds=0 | Hold for identity, terms, stable detail and field review |

Further reading used in triage

- [Outreachy applicant guide](https://www.outreachy.org/docs/applicant/) gives separate initial and final deadlines. The cited November round had passed.
- [MLH 2027](https://www.mlh.com/seasons/2027/events) advertises scheduled hackathons. Their own application windows need separate evidence.
- [World Photography Organisation](https://www.worldphoto.org/sony-world-photography-awards/student) specifies eligibility and usage rights. The index has no reviewed adapter for this submission flow.
- [Chinese Association of Automation event](https://ivfc.caa.org.cn/info/1003/1231.htm) announces stages and a final event. This separate subdomain remains outside the approved hosts.

The original review below documents earlier evidence and does not confer new approval.

# Source Research — candidate public sources

Method: direct HTTP with stdlib `urllib` (httpx/`.venv` not yet installed), UA
`OpportunityIndexBot/0.1 (+https://github.com/styayur/OPin)`, >=1.15s per host,
no proxies, no CAPTCHA/login bypass. 42 requests total. Verified 2026-12-13.

The shipped client sends a different, descriptive UA — see `crawler/brand.py` — because
this research pass happened before the collector existed.

## Summary

| id | name | entry URL | kind | robots | reachable | dates | verdict |
|---|---|---|---|---|---|---|---|
| mlh | Major League Hacking (hackathons) | https://www.mlh.com/seasons/2026/events.md | **md-feed** (P0) | 200, `Allow: /` | yes | `Jun 13 – 14, 2026` | ACCEPT |
| chinawriter | 中国作家网 征文 (essay/lit calls) | https://www.chinawriter.com.cn/403982/403988/index.html | html-list | 404 | yes | list ISO / detail 中文 | ACCEPT |
| cie | 中国电子学会 通知公告 | https://www.cie.org.cn/list_43/ | html-list | 200 `Allow: /`, `Disallow: /ad*` | yes | ISO | ACCEPT |
| pku-iie | 北京大学创新创业学院 通知公告 | https://sie.pku.edu.cn/xwgg/tzgg/index.htm | html-list | 404 | yes | ISO | ACCEPT |
| drivendata | DrivenData competitions | https://www.drivendata.org/competitions/ | html-list | 200, target paths allowed | yes | `Jan 19, 2027` + epoch attrs | ACCEPT |
| datafountain | DataFountain 竞赛 | https://www.datafountain.cn/competitions | html-list | 404 | yes | `2026.04.07` / detail 中文 | ACCEPT |
| bjp-astro | 北京天文馆 天文摄影师作品征集 | https://www.bjp.org.cn/kphd/sy/list.shtml | html-list | 404 | yes | list ISO / detail 中文 | ACCEPT (thin) |
| grand-challenge | Grand Challenge | https://grand-challenge.org/challenges/ | — | 200, `/api/` disallowed | yes | none in card | REJECT |
| devpost / ccf / namoc / lsc / tianchi / hackerearth | — | — | — | — | blocked/JS | — | REJECT |

Sample detail requests for the accepted sources returned HTTP 200. MLH supplied Markdown,
while the other sources used HTML. The dates below may refer to publication, an event or a
deadline. An event date alone cannot establish an application window.

---

## 1. mlh — P0, official machine-readable export

- Listing: `GET https://www.mlh.com/seasons/2026/events.md` -> 200, `text/markdown; charset=utf-8`, 31 KB.
  The HTML page advertises it: `<link rel="alternate" type="text/markdown" href=".../events.md">`.
  robots: `User-agent: *` + `Allow: /`; disallow list covers `/account/ /auth/ /admin/ /api-ish /_/`
  only — the season page is allowed.
- Date format: English (`Jun 13 – 14, 2026`) — needs a month-name parser; no ISO.
- Listing rows are a Markdown table:

```
## Past Events

| Event | Dates | Location | Format |
| --- | --- | --- | --- |
| [HackPrix Season 3](https://www.mlh.com/events/hackprix-season-3.md) | Jun 13 – 14, 2026 | Hyderabad, Telangana | In Person |
| [Global Hack Week: Hacking for Good](https://events.mlh.io/events/14302-global-hack-week-hacking-for-good) | Jun 12 – 18, 2026 | Everywhere, Worldwide | Digital |
```

- Detail: `GET https://www.mlh.com/events/hackprix-season-3.md` -> 200, `text/markdown`, 909 B:

```
# HackPrix Season 3

- **Status:** Ended
- **Dates:** Jun 13 – 14, 2026
- **Location:** Hyderabad, Telangana
- **Format:** In Person

## Links
- [Registration and check-in on the event website](https://s3.hackprix.tech/)
- [Prizes](https://www.mlh.com/events/hackprix-season-3/prizes)
## Prize Categories
- [Best Use of Gemini API](https://www.mlh.com/events/hackprix-season-3/challenges/01953de4-...)
```

- Selector: parse `- **Key:** value` lines; `title` = `# ` heading; `apply_url` = first `## Links`
  item; note some rows link to `events.mlh.io` instead of `/events/<slug>.md`.
- Fields obtainable: title, start/end dates, location, online/in-person, status, registration URL, prize list.

## 2. chinawriter — 中国作家协会 (主管) 征文/征集 channel

- Listing: `GET https://www.chinawriter.com.cn/403982/403988/index.html` -> 200, `text/html`, 15.5 KB.
  robots.txt = 404. Pagination pattern `index2.html … index7.html`.
- Row structure — `ul.previous_list > li > span > a` + `em`:

```
<ul class="previous_list clearfix"><li><span><a href='/n1/2026/1118/c403988-40836546.html' target=_blank>“心归大理”主题征文启事</a> </span><em>2026-11-18</em></li>
<li><span><a href='/n1/2026/1118/c403988-40836321.html' target=_blank>“天平阳光杯·人民法院纪事”文学作品征文启事</a> </span><em>2026-11-18</em></li>
<li><span><a href='/n1/2026/1117/c403988-40835261.html' target=_blank>“长城诗会”全球诗歌征集启事</a> </span><em>2026-11-17</em></li>
```

- Detail: `GET https://www.chinawriter.com.cn/n1/2026/1118/c403988-40836546.html` -> 200, 24 KB.
  Title in `<title>“心归大理”主题征文启事--活动--中国作家网</title>` and `<meta name="description">`
  holds a lead paragraph. Dateline + source are server-rendered; body is inside `div.end_article`:

```
<div class="list_left">
    <div class="end_article">
来源：中国艺术报 | 2026年11月18日21:38
```

- Selectors: listing `ul.previous_list li a` (href is root-relative `/n1/...` -> prefix host);
  listing date `li > em` (ISO); detail title from `<title>` split on `--`; detail date from the
  `<em>` after `来源：` (Chinese `2026年11月18日21:38`); body `div.end_article`.
- Covers essay/literature/poetry calls; adjacent channels `403982/xxxx` cover other 活动 types.

## 3. cie — 中国电子学会 (professional association, competitions + open calls)

- Listing: `GET https://www.cie.org.cn/list_43/` -> 200, `text/html; charset=utf-8`, 12.8 KB.
  robots: `User-agent: *` / `Allow: /` / `Disallow: /ad*` — target path allowed.
- Cleanest structure found: `ul.headlines-list > li > a + span`:

```
<ul class="headlines-list">
  <li>
    <a href="https://www.cie.org.cn/list_43/17106.html">2026中国电子学会科学技术奖拟授奖名单公示</a>
    <span>2026-12-11</span>
  </li>
  <li>
    <a href="https://www.cie.org.cn/list_43/17105.html">第二十一届高校电子信息学院院长（系主任）年会暨第四届高校电子信息学科建设大会教育征文通知</a>
    <span>2026-12-11</span>
  </li>
  <li>
    <a href="https://www.cie.org.cn/list_43/17104.html">关于征集2027网络空间安全学术大会专题论坛的通知</a>
    <span>2026-12-10</span>
  </li>
```

- Detail: `GET .../list_43/17104.html` -> 200, 20.6 KB, fully server-rendered:

```
<h1 class="headlines-news-title">关于征集2027网络空间安全学术大会专题论坛的通知</h1>
<p class="headlines-news-time"><i class="icon-time"></i>2026-12-10</p>
<div class="headlines-news-content">
  <p><span ...>各专业分会、专家委员会、单位会员，各有关高校、科研院所、企事业单位：</span></p>
```

- Selectors: `h1.headlines-news-title`, `p.headlines-news-time`, body `div.headlines-news-content`.
  Bonus: `<meta name="description">` contains an auto summary. Dates ISO everywhere.
- Sibling channels: `/list_42/` 新闻资讯, `/list_249/` 时政要闻; `/about_301/` lists 大赛赛项.

## 4. pku-iie — 北京大学创新创业学院 (university 竞赛通知)

- Listing: `GET https://sie.pku.edu.cn/xwgg/tzgg/index.htm` -> 200, `text/html`, 27 KB. robots.txt = 404.
- Rows: `ul.block-list64 > li > a > span.gpArticleDate + p.gpArticleTitle`:

```
<ul class="block-list64 list-unstyled gp-clearFix gpAvgList ...">
 <li> <a class="gpTextArea" href="9be2e321938044d9b10611cee56d707a.htm" target="">
   <span class="gp-f14 gpArticleDate">2026-10-21</span>
   <p class="gp-f16 gpArticleTitle gp-ellipsis">未名科创汇｜让北大的硬科技，被世界看见（常态报名）</p> </a> </li>
 <li> <a class="gpTextArea" href="b7c04f8e57914afe996b7148e5578f90.htm" target="">
   <span class="gp-f14 gpArticleDate">2026-10-17</span>
   <p class="gp-f16 gpArticleTitle gp-ellipsis">大创计划 | 北京大学2027年大学生创新创业训练计划立项报名开启</p> </a> </li>
```

- Detail: `GET https://sie.pku.edu.cn/xwgg/tzgg/9be2e321938044d9b10611cee56d707a.htm` -> 200, 26 KB.
  Has structured meta — most valuable field set of the CN sites:

```
<meta name="ArticleTitle" content="未名科创汇｜让北大的硬科技，被世界看见（常态报名）" />
<meta name="PubDate" content="2026-10-21 10:39:00" />
<h2 class="gp-articleTitle gp-articleTitle1">
 <h3 class="gp-f24 gpFontSize" id="shareTitle">未名科创汇｜...</h3>
<span class="date"><i>|</i>日期：2026-10-21</span>
<div class="gp-article1 gp-article gp-f16"> ... body ...
```

- hrefs are relative to the listing directory. Dates ISO. CMS class prefix `gp-` recurs across
  many Chinese university sites, so selectors are likely reusable for sibling schools.

## 5. drivendata — international data/ML competitions

- Listing: `GET https://www.drivendata.org/competitions/` -> 200, 311 KB. Alpine.js is used for
  enhancement but the cards are server-rendered (298 `/competitions/` links in raw HTML).
- robots: `User-agent: *` / `Disallow: /accounts/` / `Disallow: /competitions/search/` /
  `Disallow: /*/leaderboard_partial`. `/competitions/` index and `/competitions/<id>/<slug>/`
  details are NOT disallowed.
- Rows: `div.panel-container` with machine-readable `data-*` attributes:

```
<div class=" d-flex col-md-6 col-xl-4 panel-container new-comp active-comp prize-comp"
     data-start_date="20261210" data-deadline="-120270223" data-joined="31"
     data-total_prize_purse="380000.0" data-reward_prize="1" data-status_active="1" data-difficulty_advanced="1">
  <div class="panel bg-white border rounded p-0 mb-4 overflow-hidden w-100">
    <a tabindex="-1" href="/competitions/314/data-to-discovery-propose/"
       class="image position-relative border-bottom flex-shrink-0"
       title="Data to Discovery: Advancing Space Crops &amp; Astronaut Health" ...>
      <span class="badge bg-warning text-body"><span>NEW!</span></span>
      <span class="badge bg-light text-body"><span>CONCEPT COMPETITION</span></span>
```

  Also present per card: `<span class="prize"><strong>$10,000</strong></span>`,
  `<span class="end-date">Until Jan 19, 2027</span>`.
- Detail: `GET /competitions/314/data-to-discovery-propose/` -> 200, 96 KB, `<h1>` =
  `Data to Discovery: Advancing Space Crops &amp; Astronaut Health`, 1 `.end-date`, 1 `competition-header`.
- Selectors: rows `div.panel-container` (`data-start_date`, `data-total_prize_purse`,
  `data-status_active`); title from `a.image[title]`; url `a.image[href]`; deadline `.end-date`.
  Caveat: `data-deadline` is an odd sentinel/negative value — prefer `.end-date` text. Date style:
  `Until Jan 19, 2027`.
- Secondary (weak): `https://drivendata.co/feeds/all.atom.xml` -> 200 `application/xml`, parses
  (Atom ns, 3 entries, `published`/`updated` ISO-8601 with offset). But entries are blog posts, not
  competition postings — use as a discovery lead only. `drivendata.co/robots.txt` = 404.

## 6. datafountain — 国内数据科学竞赛 (Nuxt SSR)

- Listing: `GET https://www.datafountain.cn/competitions` -> 200, 237 KB. `window.__NUXT__` exists
  but the visible rows are real server-rendered DOM (not JS-injected). robots.txt = 404.
- Rows: `div.compt-item` blocks:

```
<div class="compt-item block-link out_service"><div class="state-join can-join">可报名</div>
 <div class="compt-item-top"><div class="compt__avatar-container">
   <a href="/competitions/1169" class="compt__pic"><img class="compt__avatar" src="..."></a></div>
  <div class="compt-info"><div class="compt__header"><span class="compt__cmpt-type">大奖赛</span>
   <a href="/competitions/1169" class="compt__title">AI新睿人才“星探计划”</a></div>
   <div class="compt__summary el-row"><div class="intro"><div class="compt__sponsor">
     <div class="compt__sponsor-name"><span>组织单位：</span><span>烟台睿创微纳技术股份有限公司</span></div></div>
     <div class="compt__oview"><div class="cmp-date"><span>比赛日期：</span><span>2026.04.07</span>
       <span>-</span><span>2026.08.31</span></div>
       <div class="oview-right"><div class="oview__content"><span>￥90,000</span>
```

- Detail: `GET https://www.datafountain.cn/competitions/1169` -> 200, 61 KB;
  `<title>AI新睿人才“星探计划” 竞赛 - DataFountain</title>`; full 赛事介绍 / 时间安排 text is in the
  SSR payload (`data-n-head="ssr"`), e.g. `2026年6月10日24：00报名截止`.
- Selectors: rows `div.compt-item`; title `a.compt__title`; url `a.compt__title[href]`;
  type `span.compt__cmpt-type`; status `div.state-join`; organizer `.compt__sponsor-name`;
  date range `.cmp-date` (two `span`s around a `-`); prize `.oview__content span`.
- Date formats: listing `2026.04.07` (dot), detail `2026年6月10日` — two parsers needed.
  Deadline is prose-embedded, extraction needs regex over body.

## 7. bjp-astro — 北京天文馆 (public science institution, photography open call)

- Listing: `GET https://www.bjp.org.cn/kphd/sy/list.shtml` -> 200, 9.8 KB. robots.txt = 404.
- Rows: `ul.block_list > li > a.linex1 > span[date]` then bare title text:

```
<ul class="block_list">
  <li><a href="/kphd/sy/4028c136a0cfe3f301a0d276fa47000a.shtml" target="_blank" class="linex1"><span>2026-09-26</span>&ldquo;&lsquo;一带一路&rsquo;的星空&rdquo;特别展示单元征稿即将结束</a></li>
  <li><a href="/kphd/sy/4028c136a035652d01a037be3f9c000d.shtml" target="_blank" class="linex1"><span>2026-08-25</span>2026优秀天文摄影师作品征集活动荣誉庆典在北京古观象台举行</a></li>
  <li><a href="/kphd/sy/4028c1369ddadd1d019ddbf1435f0006.shtml" target="_blank" class="linex1"><span>2026-04-30</span>2026优秀天文摄影师作品征集活动  拟入围第二阶段评审作品公示</a></li>
</ul>
```

- Detail: `GET https://www.bjp.org.cn/kphd/sy/4028c136a0cfe3f301a0d276fa47000a.shtml` -> 200, 14 KB:

```
<div class="content_block article">
  <h2 class="title">&ldquo;&lsquo;一带一路&rsquo;的星空&rdquo;特别展示单元征稿即将结束</h2>
  <h3 class="date">发布时间：2026年09月26日</h3>
  <p style="text-align: left; text-indent: 2em;">...征稿截止：2026年9月30日...拍摄时间：作品需拍摄于2023年1月1日-2026年9月30日之间...</p>
```

- Selectors: `h2.title`, `h3.date` (strip `发布时间：`), body siblings in `div.content_block.article`.
- Caveat: only ~3 rows on this column page and the call itself lives at `/kphd/sy/index.shtml`;
  pagination not confirmed. Accept as a niche photography-call source, low volume.

---

## Did not qualify

| id | host / URL | reason |
|---|---|---|
| devpost | www.devpost.com/hackathons | 200 but body is Cloudflare interstitial `Just a moment...` + `<meta name="robots" content="noindex,nofollow">` — anti-bot challenge, not crawlable |
| ccf | www.ccf.org.cn/ccsp/tzgg/ | 16 KB page is Aliyun WAF slider CAPTCHA (`aliyun_waf_*`, "滑动验证页面" / "Access Verification") |
| namoc | www.namoc.cn/namoc/gonggao/ | 403 Forbidden; fallback `www.namoc.org` failed TLS (`SSL: UNEXPECTED_EOF_WHILE_READING`) — 2 attempts max, stopped |
| lsc | www.lsc.org.cn/cns/html_pass/categoryList?id=1129 | detail pages are SSR, but the announcement list is JS-injected (`div#fixBoxFloat` empty, no item rows) — no crawlable index |
| grand-challenge | grand-challenge.org/challenges/ | 40 SSR `div.gc-card` cards exist but carry only title + type badge + a year; no publish/deadline date (ISO strings on the page are image filenames in `srcset`); cards link out to `*.grand-challenge.org` partner subdomains; `robots.txt` has `Disallow: /api/` so the JSON API is off-limits |
| tianchi | tianchi.aliyun.com/competition/index | 47 KB app shell, only 2 ISO dates and 8 usable links in raw HTML — list is JS-rendered |
| hackerearth | www.hackerearth.com/challenges/ | 90 KB, only 12 `<a>` in raw HTML, 39 script tags — JS-rendered shell |
| nsfc | www.nsfc.gov.cn/publish/portal0/tab442/ | 404 on the probed path; not pursued further |
| ustb | cy.ustb.edu.cn/cyjy/index.htm | 1.3 KB stub, 0 anchors in raw HTML — JS redirect shell |
| 征集码头网 / shejijingsai.com | — | third-party aggregator portals: discovery leads only per brief, not enabled sources |

## Notes for implementation

1. These samples were readable over HTTPS without running JavaScript. Parse the MLH table and
   detail files as Markdown and the other six sources as HTML.
2. Date normalizers required: ISO `2026-12-11`; Chinese `2026年9月30日`; dotted `2026.04.07`;
   English `Jan 19, 2027` / `Jun 13 – 14, 2026`; epoch-ish `data-start_date="20261210"`.
3. Relative hrefs on `sie.pku.edu.cn` (listing-dir) and `chinawriter.com.cn` (`/n1/...` root-relative)
   need base-URL resolution.
4. `cie.org.cn` and `bjp.org.cn` serve HTML with `Content-Type: text/html` and no charset on bjp —
   bjp pages are UTF-8 despite `<meta>` ordering; verify decoding before relying on it.
5. Deadlines are prose-only on CN sources (征集截止/报名截止); the extraction layer needs regex
   mining over the detail body, and `deadline` should stay optional.
6. No source offers a real RSS/Atom feed for its opportunity list; only DrivenData's blog Atom
   exists and it is not competition-scoped. MLH's `.md` alternate is the closest thing to a P0 feed.
