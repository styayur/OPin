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
| [KAUST](https://admissions.kaust.edu.sa/study/internships)、[NUS RIPS 2027](https://ims.nus.edu.sg/events/rips2027/)、[NTU](https://www.ntu.edu.sg/about-us/global/global-connect-fellowship) | 常设项目与年度名额分开。须复核年级、申请人所在高校和具体授权，尤其是 [NTU 使用条款](https://www.ntu.edu.sg/legal/terms-of-use)。 |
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

Detail pages fetched for every accepted source returned HTTP 200 with title, publish date and
body text present in the raw HTML. No source required JS rendering.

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

1. All 7 accepted sources work with plain HTTP + an HTML parser; no JS engine needed.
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
