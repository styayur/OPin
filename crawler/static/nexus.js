"use strict";
(() => {
  // Revalidate all three public resources while the shell initialises. No profile
  // information is read or included in these same-origin requests.
  const initial = loadSnapshot();
  const $ = id => document.getElementById(id);
  const key = "opin.nexus.";
  let storageError = false;
  function read(name, fallback) {
    try { return JSON.parse(localStorage.getItem(key + name)) ?? fallback; }
    catch { storageError = true; return fallback; }
  }
  function write(name, value) {
    try { localStorage.setItem(key + name, JSON.stringify(value)); return true; }
    catch { storageWarning(); return false; }
  }
  function storageWarning() {
    $("warning").hidden = false;
    $("warning").textContent = t("无法读取或保存本地设置。更改可能只在本页有效。",
      "Local storage is unavailable. Changes may only last on this page.");
    if ($("panel").open) notify($("warning").textContent);
  }
  const zh = read("zh", navigator.language.startsWith("zh"));
  const t = (cn, en) => zh ? cn : en;
  const locale = t("zh-CN", "en-GB");
  const fold = s => s.normalize("NFKC").toLowerCase().trim();
  const number = new Intl.NumberFormat(locale);
  const dateFormat = new Intl.DateTimeFormat(locale, {dateStyle:"medium", timeZone:"UTC"});
  const observedFormat = new Intl.DateTimeFormat(locale, {
    year:"numeric", month:"short", day:"numeric", hour:"2-digit", minute:"2-digit", timeZoneName:"short"
  });
  const timestamp = value => value ? observedFormat.format(new Date(value)) : "";
  const day = value => dateFormat.format(new Date(value.slice(0,10)));
  function precision(value) {
    if (!value) return "";
    if (value.length === 10) return t("仅日期", "Date only");
    return value.slice(11).replace(/(\.\d+)?(Z|[+-]\d\d:\d\d)$/, (_, ms, offset) =>
      (ms || "") + " UTC" + (offset === "Z" ? "" : offset));
  }
  const when = value => value ? day(value) + " · " + precision(value) : "";
  const dims = {nationality:t("国籍或地区","Nationality or region"), age:t("年龄","Age"),
    degree:t("学历","Degree"), language:t("语言能力","Languages"), discipline:t("专业","Discipline"),
    location:t("意向地点","Preferred location"), fee:t("费用","Fee"), funding:t("资助","Funding")};
  const states = {match:t("此项符合","Condition met"), mismatch:t("此项不符合","Condition unmet"),
    review:t("需自行核实","Review needed"), unknown:t("无法判断","Undetermined")};
  const profileLabels = {
    ...dims, applicant:t("申请主体","Applying as"), enrollment:t("学籍状态","Enrolment"),
    target_degree:t("目标学位","Target degree"),
    study_country:t("学籍所在地","Country of study"), study_year:t("在读年级","Year of study"),
    graduation_year:t("毕业年份","Graduation year"), residence:t("居住地区","Residence"),
    admission_year:t("入学年份","Admission year"), gpa:t("平均成绩（原始分）","GPA (original score)"),
    gpa_scale:t("成绩满分","Maximum GPA"), rank_percent:t("专业排名（前 %）","Rank (top %)"),
    work_permit:t("工作许可","Work permit"), visa:t("签证","Visa"), work_years:t("工作年限","Years of experience"),
    invited:t("已获邀请","Invited"), team_size:t("团队人数","Team size"),
    partners:t("合作机构数","Partner organisations"),
    kaust_affiliation:t("KAUST 在读学生或校友","KAUST student or alumnus"),
    birth_date:t("出生日期","Birth date"), nomination:t("已获提名","Nominated"),
    institution_type:t("所在机构类型","Institution type"), english_medium:t("英语授课证明","English-medium proof"),
    ielts:t("雅思总分","IELTS overall"), target_country:t("目标国家或地区","Target country or region"),
    project_start:t("最早开始日期","Available from"), project_end:t("最晚结束日期","Available through"),
    institution_country:t("机构所在地","Country of institution"), semesters:t("已修学期","Semesters completed"),
    final_two_years:t("项目开始时为本科最后两年","In final two undergraduate years at start"),
    graduate_before_start:t("项目开始前毕业","Graduating before the programme"),
    full_time:t("全日制在读","Full-time enrolment"), approval:t("已获本校批准","Home institution approval"),
    equivalent:t("有认可的学士同等学力","Recognised bachelor’s equivalent"),
    open_license:t("项目采用开放许可","Project uses an open licence"),
    maintenance_only:t("仅维护已有软件","Software maintenance only"),
    membership_years:t("相关学会高级会员年限","Years as a senior society member"),
    academician:t("中国科学院或中国工程院院士","CAS or CAE academician"),
    ielts_component:t("雅思最低单项","Lowest IELTS component"), toefl:t("托福总分","TOEFL total")
  };
  const choices = {
    degree:["bachelor","master","phd","postdoc"], enrollment:["enrolled","final_year","graduate"],
    target_degree:["bachelor","master","phd"],
    institution_type:["university","research_institution","company","nonprofit","government"],
    fee:["free","paid"], funding:["funded","unfunded"]
  };
  for (const field of ["nomination","english_medium","approval","equivalent","full_time",
    "final_two_years","graduate_before_start","open_license","maintenance_only","academician",
    "invited","kaust_affiliation"]) choices[field] = ["yes","no"];
  choices.applicant = ["individual","team",...choices.institution_type];
  const answers = {
    "":t("未填写","Unspecified"), bachelor:t("本科","Bachelor’s"), master:t("硕士","Master’s"),
    phd:t("博士","Doctorate"), postdoc:t("博士后","Postdoctoral"), enrolled:t("在读","Enrolled"),
    final_year:t("毕业年级在读","Final year"), graduate:t("已毕业","Graduated"),
    individual:t("个人","Individual"), team:t("团队","Team"), university:t("高校（含学院）","Higher education institution"),
    research_institution:t("科研机构","Research institution"), company:t("企业","Company"),
    nonprofit:t("非营利机构","Nonprofit"), government:t("政府机构","Government"),
    yes:t("是","Yes"), no:t("否","No"), free:t("免费","Free"), paid:t("付费","Paid"),
    funded:t("有资助","Funded"), unfunded:t("无资助","Unfunded")
  };
  const types = {
    competition:t("竞赛","Competition"), scholarship:t("奖学金","Scholarship"), fellowship:t("研究奖助","Fellowship"),
    grant:t("资助","Grant"), internship:t("实习","Internship"), research_internship:t("科研实习","Research internship"),
    summer_school:t("暑期学校","Summer school"), exchange:t("交流","Exchange"), conference:t("会议","Conference"),
    call_for_papers:t("征稿","Call for papers"), hackathon:t("黑客松","Hackathon"), open_source:t("开源项目","Open source"),
    award:t("奖项","Award"), training:t("培训","Training"), volunteer_research:t("志愿研究","Volunteer research"),
    other:t("其他","Other")
  };
  const subjects = {
    engineering:t("工程类","Engineering"), mechanical:t("机械","Mechanical engineering"),
    materials:t("材料","Materials science"), energy:t("能源与动力","Energy systems"),
    electrical:t("电气","Electrical engineering"), electronics:t("电子信息","Electronics"),
    computer_science:t("计算机","Computer science"), mathematics:t("数学","Mathematics"),
    physics:t("物理","Physics"), chemistry:t("化学","Chemistry"), ocean:t("船舶与海洋工程","Naval architecture & ocean engineering"),
    marine:t("轮机工程","Marine engineering"), environment:t("环境","Environment"), economics:t("经济","Economics"),
    management:t("管理","Management"), humanities:t("人文","Humanities"), social_science:t("社会科学","Social sciences"),
    arts:t("艺术","Arts"), interdisciplinary:t("跨学科","Interdisciplinary")
  };
  const facets = {
    actionable:t("可决策机会","Actionable"), requirements:t("可比对必要条件","Checkable requirements"),
    cost:t("费用明确","Costs listed"), funding_evidence:t("资助或奖励明确","Funding or awards listed"),
    materials:t("材料明确","Materials listed"), apply:t("有申请入口","Application link"),
    individual:t("可个人申请","Individual applicants"), bachelor:t("本科生申请路径","Undergraduate route"), master:t("硕士生","Master’s students"),
    international:t("国际学生","International students"), mainland:t("中国大陆学生","Mainland China students"),
    free:t("免申请费","No application fee"), full:t("全额资助","Fully funded"), stipend:t("提供补贴","Stipend"),
    funded:t("有资助说明","Funding listed"), summer:t("暑期项目","Summer programme"), remote:t("远程参与","Remote"),
    waiver:t("语言考试豁免","Language test waiver"), open_source:types.open_source, engineering:subjects.engineering,
    marine:t("海洋与船舶","Marine & maritime")
  };
  const modes = {online:t("线上","Online"), onsite:t("线下","On site"), hybrid:t("混合","Hybrid"), remote:facets.remote};
  const overall = {
    met:t("已知必要条件符合","Known requirements met"), ineligible:t("明确不符合","Ineligible"),
    partial:t("部分条件符合，仍待核实","Some requirements met, more to check"),
    unknown:t("信息不足","Insufficient information"), conflict:t("条件存在冲突","Conflicting requirements")
  };
  const reasons = {
    no_profile:t("未填写此项资料","No profile answer"), missing_evidence:t("缺少依据","Missing evidence"),
    expired:t("证据过期","Expired evidence"), unavailable:t("上次未能核实","Last check failed"),
    conflict:t("来源冲突","Conflicting sources"), extraction_failed:t("未能从公告中确认","Could not confirm from the notice"),
    not_stated:t("来源未说明","Source silent"), unrestricted:t("明确无限制","Explicitly unrestricted"),
    match:states.match, mismatch:states.mismatch, not_applicable:t("不适用","Not applicable")
  };
  const roles = {
    required:t("必要条件","Requirement"), preference:t("偏好","Preference"), alternative:t("替代路径","Alternative"),
    exclusion:t("排除条件","Exclusion"), waiver:t("豁免条件","Waiver"), condition:t("前提","Prerequisite")
  };
  const layers = {active:t("近期","Current"), verified:t("确认开放","Verified open"),
    radar:t("待核实","Discovery Radar"), archive:t("已归档","Archive")};
  const labels={grant:t("公共资助","Public grants"),exchange:t("国际交流","International exchange"),conference:t("会议征稿","Conferences"),internship:t("实习","Internships"),
    "research funding":t("科研资助","Research funding"),"research internship":t("科研实习","Research internships"),
    "open_source grant":t("开源资助","Open source grants"),academic_competition:t("学科竞赛","Academic competitions"),
    research_academic:t("学术研究","Research"),literature:t("文学","Literature"),
    open_source:t("开源","Open source"),hackathon:t("黑客松","Hackathons"),
    innovation_entrepreneurship:t("创新创业","Innovation"),scholarship_grant:t("奖学金","Scholarships"),
    other:t("其他","Other"),photography:t("摄影","Photography"),design:t("设计","Design")};
  const names = {
    "simpler-grants":"Simpler.Grants.gov", ukri:"UK Research and Innovation (UKRI)",
    "erasmus-mundus":"Erasmus Mundus", "erasmus-guide":"Erasmus+",
    ccfddl:"CCFDDL", oist:"OIST", nlnet:"NLnet", mlh:"Major League Hacking",
    cern:"CERN", esa:"ESA", gsoc:"Google Summer of Code", doe:"U.S. Department of Energy",
    cie:t("中国电子学会","Chinese Institute of Electronics"), amgen:"Amgen Scholars",
    chinawriter:t("中国作家网","China Writers"), "bjp-astro":t("北京天文馆","Beijing Planetarium"),
    "pku-iie":t("北京大学","Peking University"), drivendata:"DrivenData", datafountain:"DataFountain",
    "eu-funding":"EU Funding & Tenders", "grants-gov":"Grants.gov", "grants-rss":"Grants.gov RSS",
    doordashusa:"DoorDash", neuralink:"Neuralink", planetlabs:"Planet Labs", rocketlab:"Rocket Lab",
    matchgroup:"Match Group", thealleninstitute:"Allen Institute", opensesame:"OpenSesame",
    queracomputinginc:"QuEra Computing", samsungresearchamericainternship:"Samsung Research America",
    tri:"Toyota Research Institute", "tahoebio-ai":"Tahoe Bio", rendezvousrobotics:"Rendezvous Robotics",
    scaleai:"Scale AI", figureai:"Figure AI", huggingface:"Hugging Face", deepmind:"DeepMind", spacex:"SpaceX",
    SimbeRobotics:"Simbe Robotics", shieldai:"Shield AI", weride:"WeRide", allenai:"Allen AI",
    "nlnet-guide":t("NLnet 资助说明","NLnet funding guide"), "nlnet-faq":t("NLnet 常见问题","NLnet FAQ"),
    "oist-support":t("OIST 项目与资助","OIST programme & support"), "nsf-sstem":"NSF S-STEM",
    "mozilla-2027":"Mozilla Fellowship 2027", "kaust-vsrp":"KAUST VSRP",
    "whoi-ssf":"Woods Hole Oceanographic Institution", "hku-srp":"University of Hong Kong"
  };
  function sourceName(key) {
    const id = key.replace(/^(board|lever)-/, "");
    return names[id] || data?.sources?.[key]?.publisher || id.replaceAll("-"," ").replace(/^./, c => c.toUpperCase());
  }
  const publisher = r => /^(board|lever)-/.test(r.source) && r.source.endsWith("-"+r.organizer)
    ? sourceName(r.source) : r.organizer || sourceName(r.source);
  const topic = kind => labels[kind] || kind.split(" ").map(k => labels[k] || k.replaceAll("_"," ")).join(" · ");
  const paths = {
    search:"M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0ZM15.5 15.5 21 21",
    bookmark:"M6 3h12v18l-6-4-6 4Z", close:"M6 6l12 12M18 6 6 18", plus:"M12 5v14M5 12h14",
    filter:"M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm6 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z",
    info:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v5m0-9v.4",
    calendar:"M4 5h16v16H4ZM8 3v4m8-4v4M4 10h16", user:"M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 0 1 16 0",
    external:"M5 19 19 5M6 5h13v13", down:"m5 9 7 7 7-7", download:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
    share:"M12 15V3m-5 5 5-5 5 5M6 11H4v10h16V11h-2", copy:"M8 8h12v13H8zM4 16V3h11",
    compare:"M3 5h7v15H3zM14 3h7v15h-7zM6 10h1m10-2h1M6 14h1m10-2h1"
  };
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", "icon");
    path.setAttribute("d", paths[name]);
    svg.append(path);
    return svg;
  }
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  function button(text, action, cls, glyph) {
    const el = node("button", text, cls);
    if (glyph) el.prepend(icon(glyph));
    el.onclick = action;
    return el;
  }
  function link(text, url, cls) {
    const a = node("a",text,cls);
    try {
      const target = new URL(url, location.href);
      if (!url || target.username || target.password ||
          !(target.protocol === "https:" || target.protocol === "http:" && target.origin === location.origin)) throw Error();
      a.href = target.href;
      if (target.origin !== location.origin) {
        a.rel = "noreferrer noopener";
        a.target = "_blank";
        a.append(icon("external"));
      }
    } catch { a.textContent = t("链接不可用","Link unavailable"); }
    return a;
  }
  function disclosure(label, cls, ...children) {
    const el = node("details",null,cls);
    el.append(node("summary",label),...children);
    return el;
  }
  const messages = {
    active:t("近期包含确认开放和待核实两类。按截止日期排序时，确认开放的公告优先。","Current includes verified openings and leads. Deadline order puts verified openings first."),
    verified:t("来源明确开放，核验仍在有效期内。个人资格需另行确认。","The official opening is explicit and current. Check personal eligibility separately."),
    radar:t("线索的开放状态尚未确认、证据过期或有冲突。未来的截止日无法证明正在受理。","Opening is unconfirmed, stale or disputed. A future deadline alone does not establish availability."),
    archive:t("来源已标明结束或截止时间已过，仅供回顾。","The source marked this closed or its deadline has passed. Use for reference only."),
    match:t("只比对有依据且仍有效的条件。地点和资助是偏好，单项符合不能推断整体资格。","Only current evidence is compared. Location and funding are preferences. A single match cannot establish eligibility."),
    unknown:t("未列条件可能仍有限制。缺少资料、证据到期和来源未说明分别标记。","An unlisted condition may still apply. Missing profile information, expired evidence and unstated terms are distinct."),
    time:t("截止时间沿用公告的日期和时区偏移。仅有日期时不推定时刻，跨时区边界暂停确认开放。","Deadlines retain their published offset. A date alone has no assumed hour. Verification pauses across the date boundary."),
    fresh:t("此处为索引更新时间。采集和复核时间按你的时区显示。核验过期的公告需重新确认。","This is the index update time. Observation and review times use your time zone. Expired evidence requires a fresh check."),
    origin:t("区分官方开放声明与目录线索。采集失败不会延长有效期。请逐项对照原公告。","Directories can supply leads. Only official declarations support verified openings. A failed check never extends validity."),
    prize:t("奖金池可能涵盖多个奖项，不能当作个人奖金。未说明费用不代表免费。","A pool can cover multiple awards. It is not an individual prize. Unstated fees may apply."),
    refresh:t("定时任务检查到期来源。各来源核验间隔不同，失败时保留上次记录。","Scheduled runs check due sources at different intervals. Failed checks retain prior observations."),
    rights:t("AGPL-3.0-only 适用于代码。公告按各来源条款使用，数据没有统一转载许可。","AGPL-3.0-only covers the software. Each publisher sets its own notice terms. No blanket dataset licence is granted."),
    privacy:t("资料仅存于本浏览器。分享链接和机会导出不含个人资料。单独导出的资料文件请妥善保管。","Your profile stays in this browser. Shared links and opportunity exports exclude it. Keep your separate profile download private."),
    export:t("RSS 用于阅读，ICS 只含确认开放且有截止日期的项目，JSON 保留结构化数据。变更文件仅包含最近一次更新。","Use RSS for reading, ICS for verified openings with a deadline and JSON for data. Changes cover only the latest update.")
  };
  const dialog = $("panel"), body = $("body");
  let tip, owner, dismissTimer, pinned;
  function hideTip() {
    clearTimeout(dismissTimer);
    tip?.remove();
    owner?.setAttribute("aria-expanded","false");
    owner = tip = pinned = null;
  }
  function positionTip() {
    if (!tip) return;
    const r = owner.getBoundingClientRect(), box = tip.getBoundingClientRect();
    const left = Math.max(8, Math.min(r.left + r.width/2 - box.width/2, document.documentElement.clientWidth - box.width - 12));
    const top = r.bottom + box.height + 16 < innerHeight ? r.bottom + 6 : Math.max(8,r.top - box.height - 6);
    tip.style.left = left+"px";
    tip.style.top = top+"px";
  }
  function info(id, label) {
    const b = button("", () => {
      if (pinned === b) return hideTip();
      show();
      pinned = b;
    }, "tip", "info");
    b.setAttribute("aria-label", t("说明 · ","About ") + label);
    b.setAttribute("aria-expanded","false");
    const description = node("span", messages[id], "sr");
    description.hidden = true;
    description.id = "help-"+id+"-"+(++helpId);
    b.setAttribute("aria-describedby",description.id);
    b.append(description);
    const leave = () => { if (!pinned) dismissTimer = setTimeout(hideTip, 200); };
    function show() {
      clearTimeout(dismissTimer);
      if (owner === b) return;
      hideTip();
      owner = b;
      tip = node("div", messages[id], "popover");
      tip.setAttribute("role","tooltip");
      tip.onpointerenter = () => clearTimeout(dismissTimer);
      tip.onpointerleave = leave;
      b.setAttribute("aria-expanded","true");
      (dialog.open ? dialog : document.body).append(tip);
      positionTip();
    }
    b.onpointerenter = e => { if (e.pointerType === "mouse") show(); };
    b.onfocus = show;
    b.onpointerleave = leave;
    b.onblur = () => { if (owner === b) hideTip(); };
    return b;
  }
  let helpId = 0;
  addEventListener("resize",positionTip);
  addEventListener("scroll",e => { if (tip && e.target !== tip) hideTip(); },true);
  document.addEventListener("pointerdown",e => {
    if (tip && !owner.contains(e.target) && !tip.contains(e.target)) hideTip();
  },true);
  function heading(title, help) {
    const el = node("h3",title);
    if (help) el.append(info(help,title));
    return el;
  }
  // Notices often share a publication clock or closing date. Only public record
  // timestamps use this bounded cache. The current time is supplied per render.
  const clockValues = new Map();
  function noticeTime(s) {
    let value = clockValues.get(s);
    if (value===undefined) {
      if (clockValues.size>=8192) clockValues.clear();
      value = Date.parse(s);
      clockValues.set(s,value);
    }
    return value;
  }
  function bound(s,late){
    return noticeTime(s)+(s.length===10?(late?36:-14)*3600000:0);
  }
  // Only parse stable instants once. The current classification always uses the caller's time.
  const times = new WeakMap();
  function timing(r) {
    let value = times.get(r);
    if (!value) {
      value = {
        observed:noticeTime(r.observed), expires:noticeTime(r.expires), updated:noticeTime(r.updated),
        opens:r.opens ? bound(r.opens,true) : -Infinity,
        early:r.deadline ? bound(r.deadline,false) : Infinity,
        late:r.deadline ? bound(r.deadline,true) : Infinity
      };
      times.set(r,value);
    }
    return value;
  }
  function classify(r,now){
    if(r.conflicts.length)return "radar";
    const time = timing(r);
    if(r.status==="closed" || now>=time.late)return "archive";
    if(r.official && r.status==="open" && r.evidence.declaration && time.observed<=now &&
      now<time.expires && time.observed>=time.opens && now<time.early) return "verified";
    return "radar";
  }
  let annotations;
  const unknownFacts = {
    types:[], disciplines:[], flags:[], excluded:[], materials:[], costs:[], funding:[], modes:[], dates:[], facts:[]
  };
  const semantics = r => annotations?.[r.id] || unknownFacts;
  const evidenceFor = (r,now)=>annotations && globalThis.Cognition?.coverage
    ? Cognition.coverage(r,semantics(r),now,classify(r,now)==="verified") : {};
  const currentRow = (r,now)=>!r.conflicts.length && r.status!=="unavailable" &&
    timing(r).observed<=now && now<timing(r).expires;
  function compatible(extension,snapshot) {
    if (!globalThis.Cognition || extension?.version!==1 || extension.generated!==snapshot.generated ||
        !extension.items) return false;
    const lists = Object.keys(unknownFacts);
    return snapshot.items.every(r=>{
      const item = extension.items[r.id];
      return item && lists.every(key=>Array.isArray(item[key]));
    });
  }
  const profileNow = () => $("cn").checked ? {...profile,nationality:"CN",degree:"bachelor"} : profile;
  function decision(r, now=Date.now(), input=profileNow()) {
    const facts = annotations?.[r.id];
    if (facts && globalThis.Cognition) return Cognition.evaluate(r, facts, input, now);
    // Old snapshots provide individual observations only. Never infer an overall pass.
    const trace = [];
    for (const [field,rule] of Object.entries(r.rules)) {
      const value = input[field], evidence = rule.evidence;
      const values = String(value).split(",").map(fold);
      let state = "UNKNOWN", reason = "not_stated";
      if (r.conflicts.length) { state = "CONFLICT"; reason = "conflict"; }
      else if (r.status === "unavailable") reason = "unavailable";
      else if (!evidence) reason = "missing_evidence";
      else if (!currentRow(r,now) || rule.expires && !(now<Date.parse(rule.expires))) reason = "expired";
      else if (value == null || value === "") reason = "no_profile";
      else {
        if (field === "age" && ("min" in rule || "max" in rule))
          state = value>=(rule.min??0) && value<=(rule.max??120) ? "TRUE" : "FALSE";
        else if (values.some(v=>rule.deny?.includes(v))) state = "FALSE";
        else if (values.some(v=>rule.allow?.includes(v))) state = "TRUE";
        else if (rule.exclusive) state = "FALSE";
        reason = state === "TRUE" ? "match" : state === "FALSE" ? "mismatch" : "missing_evidence";
      }
      const role = ["fee","funding","location"].includes(field) ? "preference" : "required";
      trace.push({field,state,reason,evidence,input_field:field,provided:present(value),role});
    }
    return {overall:r.conflicts.length ? "conflict" : "unknown",trace,missing:[],review:[],url:r.url};
  }
  const joined = (values, dictionary={}) => values.map(key =>
    Object.hasOwn(dictionary,key) ? dictionary[key] : key).join(t("、",", "));
  const dateNames = {
    project_start:t("项目开始","Programme starts"), project_end:t("项目结束","Programme ends"),
    round:t("申请轮次","Round"), published:t("公告发布","Published"), results:t("结果通知","Results"),
    nomination_deadline:t("提名截止","Nomination due"), interview:t("面试","Interview"),
    materials_deadline:t("补充材料截止","Additional documents due"), duration:t("时长","Duration"),
    rolling:t("滚动申请","Rolling applications")
  };
  function displayDate(value) {
    return /^\d{4}-\d{2}-\d{2}(?:T.*(?:Z|[+-]\d\d:\d\d))?$/.test(value)
      && Number.isFinite(Date.parse(value)) ? when(value) : value;
  }
  function additionalDates(r) {
    return semantics(r).dates.filter(d=>d.value && d.value !== r.opens && d.value !== r.deadline)
      .map(d=>(dateNames[d.event] || fieldLabel(d.event))+" · "+displayDate(d.value));
  }
  // Programme guidance can be observed later or expire earlier than its notice.
  function validFact(fact,now) {
    return (!fact.observed || Date.parse(fact.observed)<=now) && (!fact.expires || now<Date.parse(fact.expires));
  }
  function rolling(r,now) {
    return !r.deadline && classify(r,now)==="verified" &&
      semantics(r).facts.some(f=>f.field==="rolling" && f.value && validFact(f,now)) ? dateNames.rolling : "";
  }
  const backingFields = {
    individual:["applicants","institution"], bachelor:["eligibility"], master:["eligibility"],
    international:["eligibility"], mainland:["eligibility"], free:["fee"], waiver:["language_waiver"],
    funded:["stipend","travel","housing_support","applicants","grant","scholarship","funding"],
    full:["funding"], stipend:["stipend"]
  };
  function supported(s,tag,now) {
    const fields = backingFields[tag];
    if (!fields) return true;
    let proof = s.facts.filter(f=>fields.includes(f.field));
    if (tag==="individual" && !proof.length) proof = s.facts.filter(f=>f.field==="eligibility");
    if (tag==="funded") proof = proof.filter(f=>!["travel","housing_support"].includes(f.field)
      || f.locator.startsWith("evidence.guides."));
    if (tag==="full") proof = proof.filter(f=>fold(f.value)==="fully funded");
    return proof.some(f=>validFact(f,now));
  }
  function funds(r,now=Date.now()) {
    const s = semantics(r);
    const costs = currentValues(r,s.costs.length ? s.costs : [feeText(r)].filter(Boolean),now);
    const award = r.evidence.fields?.fields?.["Funding type"] || r.rules.funding?.evidence;
    let funding = s.funding.length ? s.funding : award ? [award] : [];
    funding = currentValues(r,funding,now);
    if (funding.length>1) funding = funding.filter(v=>!s.facts.some(f=>f.field==="applicants" && f.value===v));
    return {costs:joined(costs.map(v=>v.startsWith("Entry fee: ") && feeText(r) || v)),funding:joined(funding)};
  }
  function currentValues(r,values,now) {
    if (!currentRow(r,now)) return [];
    const s = semantics(r);
    return values.filter(v=>{
      // Values without a separate source clock in older snapshots inherit the record clock.
      const facts = s.facts.filter(f=>v===f.value || v.endsWith(": "+f.value) ||
        f.locator?.startsWith("evidence.detail.materials.") && v.startsWith(f.value+" ("));
      return !facts.length || facts.some(f=>validFact(f,now));
    });
  }
  const materialStatus = {
    required:t("必需","Required"), optional:t("可选","Optional"),
    conditional:t("符合特定条件时必需","Conditionally required"), later:t("后续阶段","Later stage"),
    unknown:t("要求未说明","Requirement unspecified")
  };
  function documents(r,now) {
    const detail = r.evidence.detail;
    return currentValues(r,semantics(r).materials,now).flatMap(value=>{
      const doc = detail?.materials?.find(d=>value===d.label+" ("+d.status+")" || value===d.label);
      if (!doc) return [value];
      if (!validFact(detail,now)) return [];
      return [(materialStatus[doc.status] || materialStatus.unknown)+" · "+doc.label];
    });
  }
  function individualStatus(r,now) {
    const s = semantics(r);
    if (!currentRow(r,now) || !supported(s,"individual",now)) return "";
    if (s.excluded.includes("individual")) return t("不接受个人申请","No individual applications");
    return s.flags.includes("individual") ? facets.individual : "";
  }
  function countryNames(value) {
    if (typeof value!=="string" || !value) return [];
    const country = fold(value), labels = [country];
    if (/^[a-z]{2}$/.test(country) && typeof Intl.DisplayNames==="function") {
      for (const lang of ["en","zh"]) {
        const label = new Intl.DisplayNames([lang],{type:"region"}).of(country.toUpperCase());
        if (label) labels.push(fold(label));
      }
    }
    return labels;
  }
  // These are observations about timing and wording, never requirements.
  function preferenceNotes(r,now) {
    const match = [], caution = [];
    if (!targetNames.length && !profile.project_start && !profile.project_end) return {match,caution};
    if (r.status==="unavailable" || r.conflicts.length ||
        !(Date.parse(r.observed)<=now && now<Date.parse(r.expires))) return {match,caution};
    if (targetNames.length && r.location) {
      if (r.location.split(/[,;，、|]/).some(v=>targetNames.includes(fold(v))))
        match.push(t("提及目标地区","Target region mentioned"));
    }
    if (profile.project_start || profile.project_end) {
      const dates = semantics(r).dates;
      const first = dates.find(d=>d.event==="project_start")?.value;
      const last = dates.find(d=>d.event==="project_end")?.value;
      if (first && last && [first,last].every(v=>/^\d{4}-\d{2}-\d{2}$/.test(v)) && first<=last) {
        if ((profile.project_start && last<profile.project_start) || (profile.project_end && first>profile.project_end))
          caution.push(t("项目日期与可用时间无重叠","Programme falls outside your dates"));
        else match.push(t("项目日期与可用时间有重叠","Programme overlaps your dates"));
      }
    }
    return {match,caution};
  }
  let data, terms, items = [], filtered = [], limit = 25, layer = "active", savedOnly = false;
  let profile = read("profile",{}), saved = read("saved",[]), searches = read("searches",[]);
  if (!Array.isArray(saved)) saved = [];
  if (!Array.isArray(searches)) searches = [];
  if (typeof profile !== "object" || Array.isArray(profile)) profile = {};
  let targetNames = countryNames(profile.target_country);
  const add = (...nodes) => body.append(...nodes);
  function notify(message) {
    const out = dialog.open ? $("notice") : $("feedback");
    out.hidden = false;
    out.textContent = message;
  }
  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      notify(t("已复制","Copied"));
    } catch {
      const input = node("textarea");
      input.value = text;
      input.readOnly = true;
      input.setAttribute("aria-label",t("请手动复制","Copy manually"));
      notify(t("无法自动复制，请手动复制。","Select and copy manually."));
      $("notice").append(input);
      input.select();
    }
  }
  let opener, y = 0, detail, needsRender = false, refreshPanel;
  function watchDates(records,draw) {
    const at = Date.now(), edges = [];
    function watch(item,depth=0) {
      if (!item || depth>16) return;
      if (item.observed) edges.push(Date.parse(item.observed));
      if (item.expires) edges.push(Date.parse(item.expires));
      if (Array.isArray(item.args)) for (const child of item.args) watch(child,depth+1);
    }
    for (const r of records) {
      const {observed,expires,early,late} = timing(r);
      edges.push(observed,expires,early,late);
      const s = semantics(r);
      for (const item of [...Object.values(r.evidence.guides || {}),...s.facts,s.required,...(s.preferences || [])]) watch(item);
    }
    // Never rebuild a reader while someone is using it unless a clock boundary was crossed.
    refreshPanel = () => {
      const now = Date.now();
      if (!edges.some(stamp=>(at<stamp)!==(now<stamp))) return;
      const scroll = body.scrollTop;
      const expanded = [...body.querySelectorAll("details")].map(d=>d.open);
      const slots = "summary,button,a[href]";
      const slot = [...body.querySelectorAll(slots)].indexOf(document.activeElement);
      draw();
      body.querySelectorAll("details").forEach((d,i)=>{ d.open = !!expanded[i]; });
      if (slot>=0) body.querySelectorAll(slots)[slot]?.focus({preventScroll:true});
      body.scrollTop = scroll;
      notify(t("已按当前时间更新核验状态。","Verification updated for the current time."));
    };
  }
  // Some browsers leave pointer-activated buttons unfocused.
  document.addEventListener("click", e => {
    const trigger = e.target.closest("button");
    if (!dialog.open && trigger && !trigger.classList.contains("tip")) trigger.focus({preventScroll:true});
  },true);
  function panel(title, record = null) {
    hideTip();
    if (!dialog.open) {
      opener = document.activeElement;
      y = scrollY;
    }
    detail = record;
    refreshPanel = null;
    $("panelTitle").textContent = title;
    body.onscroll = null;
    $("notice").hidden = true;
    $("notice").replaceChildren();
    body.replaceChildren();
    dialog.classList.remove("comparing");
    dialog.classList.toggle("reading", !!record);
    dialog.setAttribute("aria-labelledby","panelTitle");
    if (!dialog.open) {
      document.documentElement.classList.add("locked");
      dialog.showModal();
    }
    $("close").focus({preventScroll:true});
    body.scrollTop = 0;
  }
  function dismiss() {
    if (!dialog.open) return;
    hideTip();
    dialog.close();
    detail = null;
    refreshPanel = null;
    body.onscroll = null;
    document.documentElement.classList.remove("locked");
    const target = opener?.isConnected && opener !== document.body ? opener : $("q");
    target.focus({preventScroll:true});
    if (needsRender) { needsRender = false; render(false); }
    window.scrollTo(0,y);
    body.replaceChildren();
  }
  const routeId = () => new URLSearchParams(location.hash.slice(1)).get("opportunity");
  function closePanel() {
    if (routeId()) {
      if (history.state?.opinDetail) { history.back(); return; }
      history.replaceState(null,"",location.pathname+location.search);
    }
    dismiss();
  }
  function route() {
    if (!data) return;
    const id = routeId();
    if (!id) return dismiss();
    const record = items.find(r => r.id === id);
    if (record) details(record);
    else {
      panel(t("找不到该机会","Opportunity unavailable"));
      add(node("p",t("本次索引中没有此记录。可查阅旧版快照或返回列表继续搜索。",
        "This record is absent from the current index. Check earlier snapshots or return to search.")),
        link(t("发行快照","Release snapshots"),"https://github.com/styayur/OPin/releases"));
    }
  }
  function openDetail(r, trigger) {
    if (trigger && !dialog.open) trigger.focus({preventScroll:true});
    const hash = "#opportunity="+encodeURIComponent(r.id);
    if (location.hash !== hash) history.pushState({opinDetail:true},"",hash);
    details(r);
  }
  addEventListener("popstate",route);
  addEventListener("hashchange", () => {
    if (routeId() && routeId() !== detail?.id || !routeId() && detail) route();
  });
  dialog.oncancel = e => { e.preventDefault(); closePanel(); };
  $("close").onclick = closePanel;
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && tip) {
      e.preventDefault();
      e.stopPropagation();
      hideTip();
    }
    if (dialog.open && e.key === "Tab") {
      const focusable = [...dialog.querySelectorAll("button,a[href],summary,input,select,textarea,[tabindex='0']")]
        .filter(el => !el.disabled && el.getClientRects().length);
      const boundary = e.shiftKey ? focusable[0] : focusable.at(-1);
      if (document.activeElement === boundary) {
        e.preventDefault();
        (e.shiftKey ? focusable.at(-1) : focusable[0]).focus();
      }
    }
  },true);
  function stale(r) {
    return !!r.expires && Date.parse(r.expires) <= Date.now();
  }
  function flags(r) {
    const messages = [];
    if (r.conflicts.length) messages.push(t("来源冲突","Sources disagree"));
    if (r.status === "unavailable") messages.push(t("上次未能核实","Last check failed"));
    if (r.evidence.applicant_restriction || Object.values(r.rules).some(rule=>rule.deny?.length))
      messages.push(t("申请人受限","Restricted call"));
    if (r.current !== "archive" && stale(r)) messages.push(t("核验已过期","Evidence expired"));
    else if (r.current !== "archive" && Object.values(r.evidence.guides || {}).some(stale))
      messages.push(t("补充条件已过期","Supplementary terms expired"));
    else if (r.current !== "archive" && semantics(r).facts.some(f=>!validFact(f,Date.now())))
      messages.push(t("部分依据尚待核验","Some evidence needs review"));
    if (Object.values(r.evidence.fields || {}).some(f => f?.state === "needs_review"))
      messages.push(t("部分内容待复核","Review needed"));
    return messages;
  }
  function bookmark(r, compact = false) {
    const b = button("", () => {
      saved = saved.includes(r.id) ? saved.filter(id => id !== r.id) : [...saved,r.id];
      const ok = write("saved",saved);
      update();
      if (dialog.open) needsRender = true;
      else if (savedOnly) render(false);
      if (ok) notify(saved.includes(r.id) ? t("已收藏","Saved") : t("已取消收藏","Removed from saved"));
    }, compact ? "mark" : "secondary save");
    function update() {
      const on = saved.includes(r.id);
      const label = on ? t("已收藏","Saved") : t("收藏","Save");
      b.replaceChildren(icon("bookmark"));
      if (compact) b.setAttribute("aria-label", label+" · "+r.title);
      else b.append(label);
      b.setAttribute("aria-pressed",on);
    }
    update();
    return b;
  }
  function toCheck(r,result) {
    const known = new Set(result.trace.filter(x=>x.evidence && !["expired","unavailable","conflict"].includes(x.reason)).map(x=>x.field));
    const money = funds(r);
    if (money.costs) known.add("fee");
    const s = semantics(r);
    if (money.funding && s.flags.includes("funded") && supported(s,"funded",Date.now())) known.add("funding");
    if (r.location) known.add("location");
    const fields = Object.keys(dims).filter(k=>!known.has(k));
    if (annotations) {
      const now = Date.now(), coverage = evidenceFor(r,now);
      if (!individualStatus(r,now)) fields.push("applicant");
      if (!coverage.materials) fields.push("materials");
      if (!coverage.apply) fields.push("apply_url");
    }
    return [...new Set([...result.missing, ...fields])].map(fieldLabel);
  }
  const reviewLabel = field => ({
    applicant:t("申请人其他限制","Other applicant restrictions"),
    open_license:t("许可范围","Licence scope"), maintenance_only:t("维护范围","Maintenance scope"),
    location:t("地区要求","Geographic restrictions")
  })[field] || fieldLabel(field);
  function expression(rule,depth=0) {
    if (!rule || depth>16) return states.review;
    if (rule.args?.length) {
      if (rule.args.length===1 && ["all","any"].includes(rule.op)) return expression(rule.args[0],depth+1);
      const terms = rule.args.map(x=>expression(x,depth+1));
      if (rule.op==="not") return t("排除以下情况 · ","Excluded when ")+terms[0];
      if (rule.op==="if") {
        const inverse = rule.args[0].op==="not";
        const condition = inverse ? expression(rule.args[0].args?.[0],depth+2) : terms[0];
        return (inverse ? t("若不满足 ","Unless ") : t("若 ","If "))+condition+
          t("，则需 ",", also require ")+terms[1];
      }
      const operator = rule.op==="all" ? t(" 且 "," and ") : t(" 或 "," or ");
      return depth ? t("（","(")+terms.join(operator)+t("）",")") : terms.join(operator);
    }
    const label = fieldLabel(rule.field);
    if (rule.op==="unknown") return reviewLabel(rule.field)+" · "+states.review;
    if (rule.op==="unrestricted") return label+" · "+reasons.unrestricted;
    if (rule.op==="range") {
      const bounds = rule.min!=null && rule.min===rule.max ? ["= "+rule.min]
        : [rule.min!=null && "≥ "+rule.min,rule.max!=null && "≤ "+rule.max];
      return [label,...bounds,rule.as_of && t("以此日期为准 ","as of ")+rule.as_of].filter(Boolean).join(" ");
    }
    const aliases = {"本科":"bachelor","硕士":"master","博士":"phd"};
    const values = [...new Set((rule.values || []).map(v=>{
      if (rule.field==="applicant" && v==="个人") return answers.individual;
      const value = ["degree","target_degree"].includes(rule.field) && Object.hasOwn(aliases,v) ? aliases[v] : v;
      if (["nationality","institution_country","study_country"].includes(rule.field)) {
        if (["us","美国"].includes(value)) return t("美国","US");
        if (["cn","中国"].includes(value)) return t("中国","CN");
        if (/^[a-z]{2}$/.test(value)) return value.toUpperCase();
      }
      return Object.hasOwn(answers,value) ? answers[value] : value;
    }))];
    return label+" · "+values.join(" / ");
  }
  function eligibility(r) {
    const result = decision(r), note = r.evidence.eligibility;
    const input = profileNow();
    let required = semantics(r).required;
    if (required?.op==="all" && required.args?.length===1) required = required.args[0];
    const group = node("section",null,"eligibility");
    group.append(heading(t("申请资格与偏好","Eligibility & preferences"),"match"));
    const warn = result.overall === "ineligible" || result.overall === "conflict";
    group.append(node("p",overall[result.overall],"verdict"+(warn ? " alert" : "")));
    const shown = new Set([note, r.evidence.applicant_restriction]);
    // Matching one term in NOT(AND(...)) does not by itself imply an exclusion.
    function directExclusion(item) {
      if (item.role!=="exclusion") return false;
      const path = item.path?.split(".").slice(0,-2) || [];
      let parent = semantics(r);
      for (const key of path) parent = parent?.[key];
      return parent?.op==="not";
    }
    if (result.overall==="ineligible") {
      const blockers = result.trace.filter(x=>x.role==="required" && x.state==="FALSE" ||
        directExclusion(x) && x.state==="TRUE");
      if (blockers.length) {
        const failed = [...new Set(blockers.map(x=>fieldLabel(x.field)))];
        const issue = node("p",t("受限条件 · ","Blocking requirements · ")+joined(failed),"risk");
        for (const x of blockers) {
          if (x.evidence && x.evidence.length<=160 && !shown.has(x.evidence)) {
            issue.append(node("span"," · "+x.evidence));
            shown.add(x.evidence);
          }
        }
        group.append(issue);
      }
    }
    if (result.overall === "met") group.append(node("p",
      t("仅核对了有证据的必要条件，请确认公告中是否还有其他要求。",
        "Only requirements with evidence were checked. Review the full notice for other conditions."),"hint"));
    if ($("cn").checked) group.append(node("p",
      t("预筛使用中国国籍与本科学历，未修改个人资料。","The CN and bachelor’s preset leaves your saved profile unchanged."),"hint"));
    if (required?.op==="any" || required?.op==="all" && required.args?.length>2) {
      const paths = node("ul",null,"paths");
      const review = new Set();
      for (const branch of required.args) {
        if (required.op==="all" && branch.op==="unknown") review.add(reviewLabel(branch.field));
        else paths.append(node("li",expression(branch)));
      }
      if (review.size) paths.append(node("li",states.review+" · "+joined([...review])));
      group.append(node("p",required.op==="any"
        ? t("其中一条路径即可满足这组条件。","One of these routes satisfies this requirement.")
        : t("请逐项核对以下必要条件。","Check each of the following requirements."),"hint"),paths);
    } else if (required) group.append(node("p",expression(required),"hint"));
    if (note && note !== r.evidence.applicant_restriction) {
      const text = node("p",note);
      group.append(required?.args?.length && note.length>200 ?
        disclosure(t("查看来源中的资格说明","Read eligibility wording"),"steps",text) : text);
    }
    const at = Date.now();
    if (currentRow(r,at)) for (const fact of semantics(r).facts) {
      if (!["language_waiver","international","human_authorship","eu_scope","insurance_required"].includes(fact.field)
        || !fact.locator?.startsWith("evidence.detail.") || !fact.value || shown.has(fact.value)
        || !validFact(fact,at) || note?.includes(fact.value)) continue;
      group.append(node("p",fieldLabel(fact.field)+" · "+fact.value,"hint"));
      shown.add(fact.value);
    }
    if (r.evidence.guidance) group.append(link(t("项目通用条件","Programme guidance"),r.evidence.guidance.url));
    const links = Object.entries(r.evidence.guides || {});
    if (links.length) {
      const sources = node("div",null,"bar");
      sources.append(node("span",t("补充条件","Additional terms"),"hint"));
      for (const [id,guide] of links) sources.append(link(names[id] || siteName(guide.url),guide.url));
      group.append(sources);
    }
    if (!result.trace.length && (note || r.evidence.applicant_restriction)) group.append(node("p",
      t("请按公告所列条件自行核对，暂无法自动比对。","Check the stated terms yourself. No automated comparison is available."),"hint"));
    const money = funds(r);
    for (const preference of [false,true]) {
      const rows = result.trace.filter(item=>(item.role==="preference")===preference);
      if (!rows.length) continue;
      if (preference) group.append(node("p",t("个人偏好 · 不影响必要条件判断","Preferences do not determine eligibility"),"hint"));
      else if (required?.op!=="any" && rows.some(x=>x.role==="alternative" || x.role==="waiver"))
        group.append(node("p",t("可通过其他路径或豁免满足条件，单项结果请结合上方结论阅读。",
          "An alternative or waiver can satisfy a requirement. See the overall result above."),"hint"));
      const list = node("dl",null,"checks");
      for (const item of rows) {
        const {field,state,reason,role} = item;
        const dim = node("dt",reason==="extraction_failed" ? reviewLabel(field) : fieldLabel(field));
        if (!preference && role !== "required") dim.append(node("small",roles[role]));
        const exclusion = directExclusion(item), composite = !exclusion && role==="exclusion";
        const neutral = ["alternative","waiver","condition"].includes(role);
        const cls = composite || role==="condition" ? "unknown-value" : state === "TRUE" ? exclusion ? "mismatch" : "match"
          : state === "FALSE" ? neutral ? "unknown-value" : exclusion ? "match" : "mismatch" : "unknown-value";
        const explanation = exclusion && state==="TRUE" ? t("受此限制","Exclusion applies") :
          exclusion && state==="FALSE" ? t("不受此限制","Exclusion does not apply") :
          (composite || role==="condition") && state==="TRUE" ? t("此项为真","True for this term") :
          (composite || role==="condition") && state==="FALSE" ? t("此项为假","False for this term") :
          neutral && state==="FALSE" ? t("此路径未满足","This route is unmet") :
          reasons[reason] || states[cls] || states.review;
        const value = node("dd",explanation,cls);
        if (item.path) value.dataset.path = item.path;
        const personal = input[item.input_field || field];
        if (present(personal)) {
          const answer = choices[field] && Object.hasOwn(answers,personal) ? answers[personal] : String(personal);
          value.append(node("p",t("你的资料 · ","Your answer · ")+answer,"hint"));
        }
        const text = field === "fee" && feeText(r) || item.evidence;
        if (typeof text === "string" && text && !shown.has(text) && !note?.includes(text) &&
            !money.funding.includes(text) && !money.costs.includes(text)) {
          const quote = node("p",text,"hint");
          value.append(text.length>160 ? disclosure(t("查看依据","Read evidence"),"steps",quote) : quote);
          shown.add(text);
        }
        if (item.locator && item.evidence) {
          const evidence = disclosure(t("依据位置","Evidence location"),"tracePath",
            node("code",item.locator));
          const fact = semantics(r).facts.find(f=>f.value===item.evidence && f.url);
          const origin = fact?.url || r.evidence.detail?.url || r.evidence.guidance?.url || r.url;
          if (origin) evidence.append(link(siteName(origin),origin,"linkOrigin"));
          value.append(evidence);
        }
        list.append(dim,value);
      }
      if (rows.length>4) group.append(disclosure(t("逐项查看比对结果","See individual checks"),"steps",list));
      else group.append(list);
    }
    const datesAndPlace = preferenceNotes(r,Date.now());
    const personal = [...datesAndPlace.match,...datesAndPlace.caution];
    if (personal.length) group.append(node("p",roles.preference+" · "+joined(personal),"hint"));
    const missing = toCheck(r,result);
    const notes = [...new Set(result.review)].map(v=>reasons[v] || roles[v] || fieldLabel(v));
    if (missing.length || notes.length) {
      const label = missing.length ? t(missing.length+" 项待核实",missing.length+" to check") : t("需核实的条件","What to verify");
      const extra = disclosure(label,"unknown");
      if (missing.length) extra.append(node("p",joined(missing)));
      if (notes.length) extra.append(node("p",joined(notes),"hint"));
      extra.append(node("p",t("未列明的条件仍可能适用。费用未说明时，请与主办方确认。",
        "Unlisted conditions may apply. Confirm any unstated fees with the organiser."),"hint"));
      const wrap = node("div",null,"pending");
      wrap.append(extra,info("unknown",label));
      group.append(wrap);
    }
    const addProfile = !Object.keys(profile).length && !$("cn").checked;
    group.append(button(addProfile ? t("填写可选资料","Add an optional profile") : t("编辑个人资料","Edit profile"),preferences,"text","user"));
    return group;
  }
  function feeText(r) {
    const fee = r.evidence.detail?.money?.find(m=>m.kind==="application_fee");
    if (fee) return fee.label;
    const status = r.rules.fee?.allow?.[0];
    if (status === "free") return t("免报名费","No entry fee");
    if (status === "paid") return t("需付费","Fee applies");
    return "";
  }
  const fieldNames = {
    agency:t("发布机构","Agency"), title:t("标题","Title"), closing:t("截止日期","Closing date"),
    deadline:t("截止时间","Deadline"), opens:t("开放时间","Opening"), posted:t("发布日","Posted"),
    number:t("公告编号","Notice number"), path:t("公告位置","Notice location"), id:t("编号","Identifier"),
    url:t("公告链接","Notice link"), name:t("全称","Full name"), place:t("地点","Location"),
    year:t("年份","Year"), line:t("时间说明","Schedule"), link:t("会议链接","Conference link"),
    edition:t("届次","Edition"), deadlines:t("各轮截止时间","Submission rounds"), field:t("领域","Area"),
    status:t("公告状态","Notice status"), declaration:t("开放声明","Opening declaration"),
    applicant_restriction:t("申请限制","Applicant restrictions"), eligibility:t("参加条件","Eligibility"),
    guidance:t("通用申请条件","General eligibility"), categories:t("类别","Categories"), organizers:t("主办方","Organisers"),
    registration_deadline:t("报名截止","Registration deadline"), submission_deadline:t("投稿截止","Submission deadline"),
    registration_opens_at:t("报名开始","Registration opens"), published_at:t("公告日期","Published"),
    event_start:t("活动开始","Event start"), event_end:t("活动结束","Event end"),
    listing_status:t("目录状态","Listing status"), entry_fee:t("报名费","Entry fee"), prize:t("奖金","Prize"),
    format:t("形式","Format"), "Closing date":t("截止时间","Closing date"), Funders:t("资助机构","Funders"),
    "Funding type":t("资助类型","Funding type"), "Opening date":t("开始时间","Opening date"),
    "Opportunity status":t("公告状态","Opportunity status")
  };
  const factNames = {
    apply_url:t("官方申请入口","Official application link"), motivation:t("动机信","Motivation letter"),
    detail:t("项目说明","Programme details"), support:t("支持政策","Support"),
    facts:t("已核实信息","Verified facts"), label:t("说明","Wording"),
    signals:t("资格与金额","Eligibility and amounts"), money:t("费用与资助","Fees and funding"),
    anchors:t("原文位置","Source sections"), international:facets.international,
    tax:t("税费","Taxes"), projects:t("项目目录","Project directory"),
    salary:t("薪资","Salary"), living_allowance:t("生活补助","Living allowance"),
    material:t("材料要求","Document requirements"), other:t("其他要求","Other requirements"),
    types:t("机会类型","Opportunity type"), disciplines:t("学科","Discipline"), flags:t("项目特征","Characteristics"),
    materials:t("申请材料","Application materials"), costs:t("费用","Costs"), funding:dims.funding,
    modes:t("参与方式","Participation"), dates:t("关键日期","Key dates"), required:t("必要条件","Requirements"),
    preferences:t("偏好","Preferences"), applicant:t("申请主体","Applicant"), type:t("机会类型","Opportunity type"),
    season:t("季节","Season"), mode:t("参与方式","Participation"), kind:t("类别","Topic"),
    program:t("项目","Programme"), requirements:t("申请要求","Requirements"), cv:t("简历","CV"),
    references:t("推荐信","References"), transcript:t("成绩单","Transcript"), statement:t("个人陈述","Personal statement"),
    proposal:t("研究计划","Research proposal"), portfolio:t("作品集","Portfolio"), photo:t("照片","Photo"),
    language_waiver:facets.waiver, application_fee:t("申请费","Application fee"), registration_fee:t("报名费","Registration fee"),
    tuition:t("学费","Tuition"), accommodation:t("住宿费","Accommodation"), insurance:t("保险","Insurance"),
    travel:t("交通补助","Travel allowance"), stipend:facets.stipend, grant:types.grant, scholarship:types.scholarship,
    prize_pool:t("奖金池","Total prize pool"), award:t("单项奖金","Individual prize"), funding_cap:t("资助上限","Funding cap"),
    reimbursement:t("报销","Reimbursement"), loan:t("贷款","Loan"), budget:t("项目预算","Project budget"),
    home_approval:profileLabels.approval, phd_excluded:t("博士生限制","Doctoral restrictions"), eu_scope:t("地区要求","Regional scope"),
    institution:t("申请机构","Submitting institution"), country:t("国家要求","Country requirement"),
    maintenance:t("维护项目要求","Maintenance scope"), applicants:profileLabels.applicant,
    license_scope:t("许可要求","Licence requirements"), purpose:t("用途","Purpose"),
    housing_support:t("住宿支持","Housing support"), visa:t("签证支持","Visa support"),
    marine_science:t("海洋科学","Marine sciences"), english_score:t("英语成绩","English proficiency"),
    human_authorship:t("撰写要求","Authorship"), invitation:t("邀请条件","Invitation"),
    limit:t("申请数量限制","Application limit"), insurance_required:t("保险要求","Insurance requirements"),
    invited_deadline:t("受邀提交截止","Invited submission deadline"), nomination_optional:t("提名要求","Nomination")
  };
  const fieldLabel = key => fieldNames[key] || profileLabels[key] || factNames[key] || dateNames[key] || String(key).replaceAll("_"," ");
  const present = v => v != null && v !== "";
  function siteName(url) {
    try { return new URL(url).hostname.replace(/^www\./,""); }
    catch { return t("来源","Source"); }
  }
  function evidenceRows(record, legacy) {
    const e = record.evidence || {};
    const fields = {...e.fields,...e.fields?.fields};
    delete fields.fields;
    for (const k of ["applicant_restriction","eligibility","declaration","guidance"]) {
      if (e[k] && !fields[k] && !(k === "eligibility" && (e.guidance || e[k] === e.applicant_restriction))) fields[k] = e[k];
    }
    const associated = {
      closing:record.deadline, "Closing date":record.deadline, "Opening date":record.opens,
      deadlines:record.deadline, line:record.deadline, title:record.title,
      organizers:record.organizer, eligibility:e.eligibility, categories:record.kind && topic(record.kind),
      entry_fee:record.rules && feeText(record), prize:legacy?.prize?.description, guidance:e.guidance?.degree
    };
    const rows = [];
    const disputed = record.conflicts || [];
    for (const [key, raw] of Object.entries(fields)) {
      if (!present(raw)) continue;
      const proof = typeof raw === "object" && !Array.isArray(raw) ? raw : {};
      const url = proof.source_url || proof.url || e.url || record.url;
      const time = proof.observed_at || proof.observed || record.observed;
      const conflict = proof.conflict || disputed.includes(key)
        || disputed.includes(({closing:"deadline","Closing date":"deadline",deadlines:"deadline",
          "Opening date":"opens","Opportunity status":"status"})[key]);
      const state = conflict ? t("依据有冲突","Conflicting evidence")
        : proof.state === "needs_review" ? t("待复核","Review needed")
        : proof.method === "carry_forward" ? t("沿用上次记录","Retained observation")
        : record.status === "unavailable" ? t("上次未能核实","Last check failed")
        : stale(record) ? t("核验已过期","Verification expired") : t("已采集","Observed");
      const native = Array.isArray(raw) ? raw.join(" · ") : typeof raw !== "object" ? String(raw) : "";
      const value = associated[key] || legacy?.[key] || native;
      const item = disclosure(fieldLabel(key),"field");
      const dl = node("dl");
      const pair = (label, content) => {
        if (present(content)) dl.append(node("dt",label),node("dd",String(content)));
      };
      if (present(value) && typeof value !== "object") pair(t("提取结果","Extracted value"),value);
      const excerpt = proof.excerpt || native;
      if (excerpt && excerpt !== value && !["prize","entry_fee","categories","copyright_terms","summary"].includes(key))
        pair(t("来源原文","Source wording"),excerpt);
      if (!excerpt) pair(t("核对位置","Where to check"),fieldLabel(key)+t(" · 请查看原公告"," · See notice"));
      pair(t("来源","Source"),sourceName(record.source));
      pair(t("采集时间","Observed"),timestamp(time));
      pair(t("核验情况","Verification"),state);
      if (record.conflicts?.length) pair(t("冲突项","Disputed fields"),record.conflicts.map(fieldLabel).join(" · "));
      if (e.applicant_restriction && key !== "applicant_restriction") pair(fieldLabel("applicant_restriction"),e.applicant_restriction);
      item.append(dl);
      if (url) item.append(link(t("查看采集来源","View source"),url));
      if (record.url && url !== record.url) item.append(link(t("查看公告","View notice"),record.url));
      rows.push(item);
    }
    return rows;
  }
  function reader(r, legacy) {
    const proof = node("section",null,"proof");
    proof.id = "evidence";
    proof.append(heading(t("来源与核验依据","Sources & verification"),"origin"));
    const line = node("p",null,"hint");
    line.append(link(sourceName(r.source), r.url));
    if (r.observed) line.append(t(" · 采集于 "," · Observed ")+timestamp(r.observed));
    proof.append(line);
    if (r.expires) proof.append(node("p",t("下次复核时间 · ","Next review · ")+timestamp(r.expires),"hint"));
    for (const guide of [r.evidence.detail,r.evidence.detail?.support]) {
      if (!guide?.url || !guide.section) continue;
      const section = node("p",null,"hint");
      section.append(link(t("申请说明","Application guidance"),guide.url),guide.section);
      proof.append(section);
    }
    if (r.conflicts.length) proof.append(node("p",t("来源说法不一，请分别核对。","Sources disagree. Compare each record."),"risk"));
    proof.append(...evidenceRows(r,legacy));
    const facts = semantics(r).facts;
    if (facts.length) {
      const extra = disclosure(t("分类与申请信息的依据","How these details were identified"),"annotations");
      for (const fact of facts) {
        const dl = node("dl"), label = fact.field==="id" ? t("身份证明","Identification") : dateNames[fact.field] || fieldLabel(fact.field);
        const dictionary = {type:types,discipline:subjects,mode:modes,season:facets,fee:answers}[fact.field];
        const values = [fact.value].flat().filter(v=>typeof v === "string" || typeof v === "number");
        if (fact.field==="eligibility" && fact.value==="conditions") values[0] = expression(semantics(r).required);
        if (!values.length) continue;
        const date = ["deadline","opens"].includes(fact.field) || Object.hasOwn(dateNames,fact.field);
        const content = values.map(v=>date && typeof v==="string" ? displayDate(v) : v);
        dl.append(node("dt",label),node("dd",joined(content,dictionary)));
        if (fact.locator) {
          const path = fact.locator.split(".").filter(k=>!["evidence","fields","rules"].includes(k));
          const source = path.includes("guides") ? t("官方补充条件","Supplementary terms") :
            path.map(k=>/^\d+$/.test(k) ? Number(k)+1 : dateNames[k] || fieldLabel(k)).join(" · ");
          dl.append(node("dt",t("核对位置","Where to check")),node("dd",source));
        }
        if (fact.observed && fact.observed !== r.observed)
          dl.append(node("dt",t("采集时间","Observed")),node("dd",timestamp(fact.observed)));
        if (fact.expires) dl.append(node("dt",stale(fact) ? t("依据过期于","Expired") : t("有效期至","Valid until")),
          node("dd",timestamp(fact.expires),stale(fact) ? "mismatch" : ""));
        if (fact.url && fact.url !== r.url) {
          const origin = node("dd");
          origin.append(link(siteName(fact.url),fact.url));
          dl.append(node("dt",t("来源","Source")),origin);
        }
        extra.append(dl);
      }
      if (extra.querySelector("dl")) proof.append(extra);
    }
    for (const alt of r.alternatives) {
      proof.append(link(sourceName(alt.source)+(alt.observed ? " · "+timestamp(alt.observed) : ""),alt.url,"alternative"),
        ...evidenceRows({...alt,conflicts:r.conflicts}));
    }
    return proof;
  }
  function advanced(r) {
    const box = disclosure(t("高级数据 · JSON","Advanced data · JSON"),"advanced");
    box.ontoggle = () => {
      if (!box.open || box.querySelector("pre")) return;
      const raw = JSON.stringify({evidence:r.evidence,alternatives:r.alternatives,conflicts:r.conflicts},null,2);
      box.append(button(t("复制 JSON","Copy JSON"),()=>copy(raw),"secondary","copy"),node("pre",raw));
    };
    return box;
  }
  let horizon;
  async function classicData(r, placeholder, proof) {
    try {
      horizon ||= fetch("data/opportunities.json",{cache:"no-cache"}).then(response => {
        if (!response.ok) throw Error();
        return response.json();
      });
      const snapshot = await horizon;
      if (!placeholder.isConnected) return;
      const row = snapshot.items.find(item => item.id === r.id);
      if (!row || snapshot.dataset_version !== data.sources[r.source].snapshot) throw Error();
      const prize = row.prize;
      const verified = key => {
        const fact = r.evidence.fields?.[key];
        return fact?.state === "observed" && !fact.conflict && !r.conflicts.includes(key)
          && fact.method !== "carry_forward" && r.status !== "unavailable" && !stale(r);
      };
      if (prize.description || prize.amount != null) {
        if (!placeholder.children.length) placeholder.append(heading(t("费用与资助","Fees & funding"),"prize"));
        const basis = {total_pool:t("奖金池","Total pool"), single_award:t("单项奖金","Individual award"),
          per_award_range:t("单项奖金范围","Award range")}[prize.amount_basis];
        if (verified("prize") && basis) {
          placeholder.append(node("p",[basis,prize.amount == null ? "" : number.format(prize.amount),
            prize.currency,prize.description].filter(present).join(" · ")));
        } else {
          placeholder.append(node("p",t("奖金金额及分配方式请核对原公告。","Check prize amounts and distribution in the notice."),"hint"));
        }
      }
      if (row.entry_fee.amount != null && verified("entry_fee")) placeholder.append(node("p",number.format(row.entry_fee.amount)+" "+(row.entry_fee.currency || "")));
      if (proof.isConnected && !proof.querySelector("[open]") && !proof.contains(document.activeElement))
        proof.replaceWith(reader(r,row));
    } catch {
      horizon = null;
      placeholder.append(node("p",t("补充信息未能载入，请查阅原公告。","Additional details unavailable. Check the notice."),"risk"));
    }
  }
  function details(r) {
    const now = Date.now(), current = classify(r,now);
    panel(topic(r.kind),r);
    const status = node("span",layers[current],"tag "+current);
    const context = node("span",topic(r.kind));
    $("panelTitle").replaceChildren(context,status);
    let condensed = false;
    body.onscroll = () => {
      const gone = body.scrollTop > title.offsetHeight + 24;
      if (gone === condensed) return;
      condensed = gone;
      context.textContent = gone ? r.title : topic(r.kind);
      status.hidden = gone;
      if (gone && context.offsetHeight > Math.min(74,innerHeight * 0.18)) {
        context.textContent = [publisher(r),r.program].filter(Boolean).join(" · ");
        if (context.offsetHeight > 50) context.textContent = topic(r.kind);
      }
    };
    const title = node("h3",r.title,"title");
    title.id = "noticeTitle";
    title.dir = "auto";
    dialog.setAttribute("aria-labelledby","panelTitle noticeTitle");
    add(title,node("p",[publisher(r),r.location,r.program].filter(Boolean).join(" · "),"byline"));
    const dates = node("div",null,"dates");
    const schedule = rolling(r,now);
    const deadline = node("p",schedule ? t("申请时间","Application period") : t("截止","Deadline"));
    deadline.append(node("strong",r.deadline ? day(r.deadline) : schedule || t("未列明","Unspecified")));
    if (r.deadline) {
      const exact = node("span",precision(r.deadline),"hint");
      exact.append(info("time",fieldLabel("deadline")));
      deadline.append(exact);
    }
    dates.append(deadline);
    if (r.opens) dates.append(node("p",t("开始 · ","Opens · ")+when(r.opens),"hint"));
    for (const line of additionalDates(r)) dates.append(node("p",line,"hint"));
    add(dates);
    const s = semantics(r);
    const overview = [joined(s.disciplines,subjects),joined(s.modes,modes)].filter(Boolean);
    if (overview.length) add(node("p",overview.join(" · "),"hint"));
    const covered = evidenceFor(r,now);
    const individual = individualStatus(r,now);
    const summary = [covered.actionable ? facets.actionable : covered.requirements && facets.requirements,
      s.flags.includes("individual") && individual,
      currentRow(r,now) && s.flags.includes("bachelor") && !s.excluded.includes("bachelor") &&
        supported(s,"bachelor",now) && facets.bachelor,
      covered.cost && facets.cost,covered.funding_evidence && facets.funding_evidence,
      covered.materials && facets.materials].filter(Boolean);
    if (summary.length) add(node("p",summary.join(" · "),"evidenceSummary"));
    const warnings = flags({...r,current});
    if (individual && s.excluded.includes("individual")) warnings.push(individual);
    if (currentRow(r,now)) for (const f of s.facts) {
      if (["limit","invitation"].includes(f.field) && f.value && validFact(f,now) &&
          f.locator?.startsWith("evidence.detail.")) warnings.push(fieldLabel(f.field)+" · "+f.value);
    }
    if (r.conflicts.length) warnings.push(r.conflicts.map(fieldLabel).join(" / "));
    if (r.conflicts.length || r.status === "unavailable") warnings.push(t("日期仅供回顾","Dates for reference only"));
    if (r.evidence.applicant_restriction) warnings.push(r.evidence.applicant_restriction);
    const proof = reader(r);
    if (warnings.length) {
      const risk = node("p",warnings.join(" · "),"risk");
      risk.append(button(t("核对依据","Check evidence"),()=>{
        const first = $("evidence").querySelector("summary");
        first?.focus({preventScroll:true});
        $("evidence").scrollIntoView({block:"start"});
      },"text"));
      add(risk);
    }
    if (["simpler-grants","ukri"].includes(r.source)) add(node("p",
      t("开放申请不代表个人具备资格。请核对机构、地区和提名要求。","An open call may be limited to organisations. Check location and nomination requirements."),"hint"));
    if (r.source === "ccfddl") add(node("p",t("会议日历线索，请到官网核对时区与各轮截稿时间。","Calendar lead. Confirm time zones and rounds with the conference."),"risk"));
    if (r.source === "erasmus-mundus") add(node("p",t("申请时间和奖学金名额由各联合硕士项目公布。","Check dates and scholarships with the joint master’s programme."),"hint"));
    const actions = node("div",null,"actions bar");
    const label = r.source === "ccfddl" ? t("查看会议日历","Conference calendar")
      : r.status === "unavailable" ? t("重试原链接","Try source link")
      : r.official ? t("查看官方公告","View official notice") : t("查看来源页面","View source");
    const apply = current==="verified" && covered.apply;
    if (apply) {
      const direct = link(factNames.apply_url,apply,"primary apply");
      direct.onclick = event=>{
        const at = Date.now();
        if (classify(r,at)!=="verified" || evidenceFor(r,at).apply!==apply) {
          event.preventDefault();
          details(r);
          notify(t("入口依据已过期，请核对官方公告。","The application link needs rechecking. See the notice."));
        }
      };
      actions.append(direct);
    }
    if (apply!==r.url) actions.append(link(label,r.url,apply ? "text" : "primary"));
    actions.append(bookmark(r),comparisonButton(r),
      button(t("复制链接","Copy link"),()=>copy(location.origin+location.pathname+"#opportunity="+encodeURIComponent(r.id)),"text","share"));
    add(actions,eligibility(r));
    syncComparison();
    const money = node("section",null,"money");
    const {costs,funding} = funds(r);
    if (costs || funding) {
      money.append(heading(t("费用与资助","Fees & funding"),"prize"));
      if (costs) money.append(node("p",dims.fee+" · "+costs));
      if (funding) money.append(node("p",t("资助与奖励","Funding & awards")+" · "+funding));
      const detail = r.evidence.detail;
      for (const source of [detail,detail?.support]) {
        if (!source?.money || !validFact(source,now)) continue;
        if (source.facts?.tax) money.append(node("p",source.facts.tax,"risk"));
        for (const entry of source.money) {
          if (![costs,funding].some(value=>value.includes(entry.label))) continue;
          const notes = [entry.guaranteed===false && t("非保证发放","Not guaranteed"),
            entry.guaranteed===true && t("保证发放","Guaranteed"),
            entry.separate_application===true && t("需另行申请","Separate application required"),
            entry.covers,entry.applies_to,entry.conditions].filter(Boolean);
          if (notes.length) money.append(node("p",[fieldLabel(entry.kind),...notes].join(" · "),"hint"));
        }
      }
    }
    add(money);
    const materials = documents(r,now);
    if (materials.length) {
      const section = node("section",null,"materials");
      const list = node("ul");
      for (const item of materials) list.append(node("li",item));
      section.append(heading(factNames.materials),list);
      add(section);
    }
    add(proof);
    if (data.sources[r.source]?.origin === "horizon") {
      add(link(t("详细记录与历史","Full record and history"),"opportunity/"+r.id+"/"));
      classicData(r,money,proof);
    }
    if (r.series) {
      const related = items.filter(x=>x.series===r.series && x.id!==r.id);
      if (related.length) add(disclosure(t("其他届次","Other editions"),"editions",...related.map(x =>
        button([x.edition || x.title,when(x.deadline)].filter(Boolean).join(" · "),()=>openDetail(x),"text"))));
    }
    if (s.disciplines.length) {
      const related = items.filter(x=>x.id !== r.id && (!x.series || x.series !== r.series)
        && x.kind === r.kind && semantics(x).disciplines.some(k=>s.disciplines.includes(k)) && classify(x,Date.now())!=="archive");
      if (related.length) add(disclosure(t("同类与同学科机会","Same topic and discipline"),"editions",...related.slice(0,3).map(x=>
        button(x.title,()=>openDetail(x),"text"))));
    }
    add(advanced(r));
    watchDates([r],()=>details(r));
    body.scrollTop = 0;
  }
  // A comparison belongs to the current tab. Never attach answers to exported records.
  let candidates = [];
  const compareLabel = () => t("比较","Compare")+" ("+candidates.length+")";
  function syncComparison(persist=false) {
    if (persist) try { sessionStorage.setItem(key+"comparison",JSON.stringify(candidates)); } catch { /* In memory. */ }
    $("compare").hidden = !candidates.length;
    $("compare").replaceChildren(icon("compare"),compareLabel());
    for (const button of document.querySelectorAll("[data-compare]")) {
      const selected = candidates.includes(button.dataset.compare);
      const name = selected ? t("移出比较","Remove from comparison") : t("加入比较","Add to comparison");
      button.setAttribute("aria-pressed",selected);
      if (button.classList.contains("pick")) {
        button.title = name;
        button.setAttribute("aria-label",name+" · "+button.closest(".entry").querySelector("h3").textContent);
      } else button.replaceChildren(icon("compare"),name);
    }
    if ($("compare-now")) {
      $("compare-now").hidden = !candidates.length;
      $("compare-now").textContent = compareLabel();
    }
  }
  function comparisonButton(r,compact=false) {
    const change = () => {
      if (candidates.includes(r.id)) {
        candidates = candidates.filter(id=>id!==r.id);
        notify(t("已移出比较","Removed from comparison"));
      } else {
        if (candidates.length>=3) {
          compare();
          notify(t("一次最多比较三项。请先移除一项。","Compare up to three at once. Remove one to continue."));
          return;
        }
        candidates.push(r.id);
        notify(t("已加入比较","Added to comparison")+" · "+candidates.length+"/3");
      }
      syncComparison(true);
    };
    const toggle = button("",change,compact?"pick":"text","compare");
    toggle.dataset.compare = r.id;
    if (compact) return toggle;
    const box = node("div",null,"bar");
    const show = button("",compare,"text");
    show.id = "compare-now";
    box.append(toggle,show);
    return box;
  }
  function compare() {
    const selected = candidates.map(id=>items.find(r=>r.id===id));
    panel(t("比较机会","Compare opportunities"));
    dialog.classList.add("comparing");
    add(node("p",t("从列表选择最多三项。空白条件请对照原公告核实，金额保留原币种。",
      "Select up to three in the list. Check unstated terms at the source. Amounts retain their original currencies."),"hint"));
    const grid = node("div",null,"matrix "+["","one","two","three"][selected.length]);
    const now = Date.now();
    const facts = selected.map(r=>semantics(r)), results = selected.map(r=>decision(r,now));
    const row = (label,values,cls="") => {
      if (!values.some(Boolean)) return;
      const group = node("section",null,cls);
      group.append(heading(label));
      const cells = node("div",null,"cells");
      values.forEach((value,i)=>{
        const cell = node("div",null,"cell");
        cell.append(node("span",i+1,"ref"),value || node("span",t("待核实","To check"),"hint"));
        cells.append(cell);
      });
      group.append(cells);
      grid.append(group);
    };
    row(t("已选择","Selected"),selected.map(r=>{
      const item = node("div");
      const remove = button(t("移除","Remove"),()=>{
        candidates = candidates.filter(id=>id!==r.id);
        syncComparison(true);
        if (candidates.length) compare(); else closePanel();
      },"text","close");
      remove.setAttribute("aria-label",t("移除 · ","Remove ")+r.title);
      item.append(button(r.title,()=>openDetail(r),"text subject"),remove);
      return item;
    }),"chosen");
    row(t("申请状态","Application status"),selected.map(r=>layers[classify(r,now)]));
    row(facets.individual,selected.map(r=>individualStatus(r,now)));
    row(fieldNames.closing,selected.map(r=>when(r.deadline) || rolling(r,now)));
    row(t("项目周期","Programme dates"),facts.map(s=>s.dates
      .filter(d=>["project_start","project_end","duration"].includes(d.event))
      .map(d=>dateNames[d.event]+" · "+displayDate(d.value)).join(" / ")));
    row(t("申请资格","Eligibility"),results.map((result,i)=>{
      const block = node("div",overall[result.overall]), evidence = selected[i].evidence;
      const note = evidence.applicant_restriction || evidence.eligibility || result.trace.find(x=>x.role!=="preference")?.evidence;
      if (note) {
        const text = node("p",note,"hint");
        block.append(note.length>160 ? disclosure(t("申请要求","Requirements"),"steps",text) : text);
      }
      return block;
    }));
    row(factNames.disciplines,facts.map(s=>joined(s.disciplines,subjects)));
    row(dims.fee,selected.map(r=>funds(r).costs));
    row(dims.funding,selected.map(r=>funds(r).funding));
    row(fieldNames.place,selected.map((r,i)=>[r.location,joined(facts[i].modes,modes)].filter(Boolean).join(" · ")));
    row(factNames.materials,selected.map(r=>joined(documents(r,now))));
    row(t("待核实","To check"),results.map((result,i)=>{
      const f = facts[i], r = selected[i];
      const pending = [...flags({...r,current:classify(r,now)}),...toCheck(r,result),
        !r.deadline && !rolling(r,now) && fieldNames.closing, !f.disciplines.length && factNames.disciplines,
        !documents(r,now).length && factNames.materials, !f.dates.some(d=>d.event==="project_start") && dateNames.project_start,
        !f.dates.some(d=>d.event==="project_end") && dateNames.project_end].filter(Boolean);
      return joined([...new Set(pending)]);
    }));
    row(t("公告来源","Sources"),selected.map(r=>link(sourceName(r.source),r.url)));
    add(grid);
    watchDates(selected,compare);
  }
  const texts = new WeakMap();
  // Only text and public, immutable sort keys survive a render. Every filter still
  // checks the current clock, source status, saved set and local eligibility.
  const sorted = new Map(), searchesByText = new Map();
  const compareTitle = new Intl.Collator().compare;
  const byTitle = (a,b)=>compareTitle(a.title,b.title);
  function byDeadline() {
    // All rows with a common closing instant have the same date rank. Compare
    // titles only within that group, retaining source order for equal titles.
    const groups = new Map(), rows = [];
    for (const row of items) {
      const time = timing(row).early;
      if (!groups.has(time)) groups.set(time,[]);
      groups.get(time).push(row);
    }
    for (const time of [...groups.keys()].sort((a,b)=>a-b)) {
      const group = groups.get(time);
      if (group.length>1) group.sort(byTitle);
      for (const row of group) rows.push(row);
    }
    return rows;
  }
  function textMatches(query,order) {
    if (!sorted.has(order)) {
      const compare = order==="updated" ? (a,b)=>timing(b).updated-timing(a).updated : byTitle;
      sorted.set(order,order==="deadline" ? byDeadline() : items.slice().sort(compare));
    }
    const rows = sorted.get(order);
    if (!query) return rows;
    const id = order+" "+query;
    if (!searchesByText.has(id)) {
      const words = query.split(/\s+/).map(expand);
      if (searchesByText.size===8) searchesByText.delete(searchesByText.keys().next().value);
      searchesByText.set(id,rows.filter(r=>matchText(r,words)));
    }
    return searchesByText.get(id);
  }
  function expand(word) {
    const group = Object.entries(terms).find(([k,v])=>word===k || v.includes(word));
    return (group ? [group[0],...group[1]] : [word]).map(w =>
      /^(?:[a-z]{1,3}|interns?|co-op)$/.test(w) ? new RegExp("\\b"+w+"\\b") : w);
  }
  function matchText(r,words) {
    let text = texts.get(r);
    if (text===undefined) {
      const s = semantics(r);
      text = fold([r.title,r.kind,r.location,r.organizer,r.source,
        r.program,r.field,r.series,r.edition,sourceName(r.source),topic(r.kind),
        joined(s.types,types),joined(s.disciplines,subjects)].join(" "));
      texts.set(r,text);
    }
    return words.every(group => group.some(w => typeof w==="string" ? text.includes(w) : w.test(text)));
  }
  const switches = ["individual","free","summer","remote","marine","open_source","waiver"];
  const proofs = ["actionable","requirements","cost","funding_evidence","materials","apply"];
  const extensions = ["type","discipline","fit","audience","students","support",...switches,...proofs];
  const fields = ["kind","source","type","discipline","fit","audience","students","support","after","before"];
  const toggles = ["cn","keep",...switches,...proofs];
  function fillOptions(id,values,placeholder) {
    $(id).add(new Option(placeholder,""));
    for (const [key,label] of Object.entries(values)) $(id).add(new Option(label,key));
  }
  fillOptions("type",types,t("全部类型","All types"));
  fillOptions("discipline",subjects,t("全部学科","All disciplines"));
  for (const [id,values] of Object.entries({
    audience:["bachelor","master"], students:["international","mainland"], support:["funded","full","stipend"]
  })) fillOptions(id,Object.fromEntries(values.map(k=>[k,facets[k]])),t("不限","Any"));
  for (const id of [...switches,...proofs]) {
    const box = node("label",null,"preset"), input = node("input");
    input.type = "checkbox";
    input.id = id;
    box.append(input,node("span",facets[id]));
    $(proofs.includes(id) ? "proofOptions" : "flags").append(box);
  }
  function filterState() {
    const state = {layer,savedOnly};
    for (const id of ["q",...fields,"sort"]) state[id] = $(id).value;
    for (const id of toggles) state[id] = $(id).checked;
    return state;
  }
  function restore(state) {
    if (!state) return;
    for (const id of ["q",...fields,"sort"]) {
      const control = $(id);
      control.value = control.disabled ? "" : state[id] || "";
      if (control.selectedIndex === -1 || control.selectedOptions?.[0]?.disabled) control.selectedIndex = 0;
    }
    for (const id of toggles) $(id).checked = id==="keep" ? state.keep!==false : !$(id).disabled && !!state[id];
    layer = Object.hasOwn(layers,state.layer) ? state.layer : "active";
    savedOnly = !!state.savedOnly;
  }
  function reset() {
    restore({savedOnly});
    render();
  }
  function activeLabel(id,value) {
    if (id==="keep") return value===false && t("仅有依据","Evidence only");
    if (!value) return "";
    if (id==="after" || id==="before") return (id==="after" ? t("自 ","From ") : t("至 ","Through "))+value;
    return toggles.includes(id) ? $(id).nextElementSibling.textContent :
      [...$(id).options].find(o=>o.value===value)?.text;
  }
  function applied(state) {
    const active = $("applied");
    active.replaceChildren();
    for (const id of [...fields,...toggles]) {
      const title = activeLabel(id,state[id]);
      if (!title) continue;
      const remove = button(title,()=>{
        if (toggles.includes(id)) $(id).checked = id==="keep";
        else $(id).value = "";
        render();
        $("toggle").focus({preventScroll:true});
      },"remove");
      remove.append(icon("close"));
      remove.setAttribute("aria-label",t("移除筛选 · ","Remove filter · ")+title);
      active.append(remove);
    }
    $("clear").hidden = !$("q").value;
    $("reset").hidden = !active.children.length && !$("q").value && layer === "active" && state.sort === "deadline";
  }

  // Keep temporary judgements out of records so JSON, RSS and changes never carry a profile.
  const explanations = new Map();
  const plainOutcomes = Object.fromEntries(Object.keys(overall).map(outcome=>
    [outcome,{hits:[],pending:[],outcome,priority:0,why:""}]));
  function accepts(fit,outcome) {
    if (fit==="met") return outcome==="met";
    if (fit==="pending") return outcome!=="met" && outcome!=="ineligible";
    return fit!=="review" || outcome!=="ineligible";
  }
  function compareCriteria(r,state,wanted,now,input) {
    const s = semantics(r), hits = [], pending = [];
    const current = currentRow(r,now);
    if (state.type) {
      if (s.types.includes(state.type)) hits.push(types[state.type]);
      else if (!s.types.length || s.types.length===1 && s.types[0]==="other") pending.push(types[state.type]);
      else return;
    }
    if (state.discipline) {
      if (s.disciplines.includes(state.discipline) || state.discipline==="engineering" && s.flags.includes("engineering"))
        hits.push(subjects[state.discipline]);
      else if (!s.disciplines.length) pending.push(subjects[state.discipline]);
      else return;
    }
    if (state.after || state.before) {
      if (!r.deadline || r.conflicts.length || r.status==="unavailable") pending.push(fieldNames.closing);
      else {
        const d = r.deadline.slice(0,10);
        if (state.after && d<state.after || state.before && d>state.before) return;
        hits.push(fieldNames.closing);
      }
    }
    for (const tag of wanted) {
      if (current && s.excluded.includes(tag) && supported(s,tag,now)) return;
      if (current && s.flags.includes(tag) && supported(s,tag,now)) hits.push(facets[tag]);
      else pending.push(facets[tag]);
    }
    if (!state.keep && pending.length) return;
    let outcome, preferences = 0;
    if (state.fit || state.cn || state.sort==="eligibility") {
      const result = decision(r,now,input);
      outcome = result.overall;
      if (!accepts(state.fit,outcome) || state.cn && outcome==="ineligible") return;
      if (state.sort==="eligibility")
        for (const x of result.trace) if (x.role==="preference" && x.state==="TRUE") preferences++;
      if (state.cn && (outcome!=="met" ||
          !["degree","nationality"].every(k=>result.trace.some(x=>x.field===k && x.state==="TRUE"))))
        pending.push(t("本科学历与国籍","Degree & citizenship"));
    }
    if (!state.keep && pending.length) return;
    let priority = 0, why = "";
    if (state.sort==="eligibility") {
      const notes = preferenceNotes(r,now);
      priority = {met:4,partial:3,unknown:2,conflict:1,ineligible:0}[outcome]*100
        + preferences + notes.match.length - notes.caution.length;
      if (preferences) why = t("有偏好符合","Matches a preference");
      why = joined([why,...notes.match,...notes.caution].filter(Boolean));
    } else if (state.sort==="funding") {
      const funded = tag=>current && s.flags.includes(tag) && supported(s,tag,now);
      priority = funded("full") ? 3 : funded("stipend") ? 2 : funded("funded") ? 1 : 0;
      why = [t("资助待确认","Funding to check"),facets.funded,facets.stipend,facets.full][priority];
    } else if (state.sort==="completeness") {
      const money = funds(r,now);
      const dimensions = [r.deadline,r.location,r.evidence.eligibility || s.required,s.disciplines.length,
        money.costs,money.funding,currentValues(r,s.materials,now).length,s.modes.length];
      priority = dimensions.filter(Boolean).length;
      why = t("已列信息 ","Information listed ")+priority+" / "+dimensions.length;
    } else if (state.sort==="relevance" && state.q.trim()) {
      const query = fold(state.q), name = fold(r.title);
      priority = name===query ? 3 : name.includes(query) ? 2 : fold(publisher(r)).includes(query) ? 1 : 0;
      why = priority>1 ? t("标题包含关键词","Title contains your query") :
        priority ? t("机构包含关键词","Organisation contains your query") : t("相关词或其他字段","Related term or other field");
    }
    return {hits,pending,outcome,priority,why};
  }
  function explainResult(item) {
    if (!item) return "";
    const {hits,pending,outcome,why} = item;
    return [joined(hits),outcome && overall[outcome],why,pending.length && t("待核实 · ","To check · ")+joined(pending)]
      .filter(Boolean).join(" · ");
  }
  function entry(r) {
    const row = node("article",null,"entry");
    row.dataset.id = r.id;
    const date = node(r.deadline ? "time" : "span",r.deadline ? day(r.deadline)
      : rolling(r,Date.now()) || t("未列截止","No date listed"),"date");
    if (r.deadline) {
      date.dateTime = r.deadline;
      const soon = r.current !== "archive" && !r.conflicts.length && r.status !== "unavailable"
        && bound(r.deadline,true) >= Date.now() && bound(r.deadline,false)-Date.now() <= 7*86400000;
      const note = node("small",precision(r.deadline));
      if (!soon || r.deadline.length > 10) date.append(note);
      if (soon) date.append(node("small",t("临近截止","Due soon"),"urgent"));
    }
    const text = node("div",null,"description"), name = node("h3");
    const title = button(r.title,e=>openDetail(r,e.currentTarget));
    title.dir = "auto";
    name.append(title);
    const meta = node("p",[publisher(r),topic(r.kind),r.location].filter(Boolean).join(" · "),"meta");
    const risks = flags(r);
    if (risks.length) meta.append(node("span",risks.join(" · "),"alert"));
    if (r.current==="verified" && evidenceFor(r,Date.now()).actionable) {
      meta.append(node("span"," · "+facets.actionable,"match"));
    }
    text.append(name,meta);
    const reason = explainResult(explanations.get(r));
    if (reason) text.append(node("p",reason,"hint why"));
    row.append(date,text,node("span",layers[r.current],"tag "+r.current),comparisonButton(r,true),bookmark(r,true));
    return row;
  }
  function empty() {
    const box = node("section",null,"empty");
    const none = savedOnly && !saved.length;
    box.append(heading(none ? t("暂无收藏","Nothing saved yet") : t("没有匹配的机会","No matching opportunities")),
      node("p", none ? t("在列表或详情中收藏机会，即可在这里查看申请时间轴。","Save an opportunity to see it here and on your timeline.")
        : t("试试减少筛选条件，或切换到其他分区。","Try fewer filters or another section."),"hint"));
    box.append(button(none ? t("发现机会","Discover opportunities") : t("清除搜索与筛选","Clear search and filters"),
      ()=>{if (none) savedOnly = false; reset(); $("q").focus();},"secondary"));
    return box;
  }
  function render(resetLimit = true) {
    if (!data) return;
    const focus = document.activeElement, parent = focus.closest(".entry");
    const slot = parent ? [...$("rows").children].indexOf(parent) : -1;
    if (resetLimit) limit = 25;
    const state = filterState(), now = Date.now(), input = profileNow();
    const {q,cn,source,kind,sort} = state;
    const order = sort==="title" || sort==="updated" ? sort : "deadline";
    if (annotations) try { sessionStorage.setItem(key+"view",JSON.stringify(state)); } catch { /* Optional session continuity. */ }
    $("discover").setAttribute("aria-pressed",!savedOnly);
    $("saved").setAttribute("aria-pressed",savedOnly);
    $("timeline").hidden = !savedOnly;
    $("heading").textContent = savedOnly ? t("我的收藏","Saved opportunities") : t("开放机会索引","Opportunity index");
    const wanted = [state.audience,state.students,state.support,...switches.filter(id=>state[id])].filter(Boolean);
    const requiredEvidence = proofs.filter(id=>state[id]);
    const criteria = wanted.length || state.type || state.discipline || state.after || state.before || cn;
    const rank = ["eligibility","funding","completeness","relevance"].includes(sort);
    const assess = criteria || rank || state.fit;
    const backwards = state.after && state.before && state.after>state.before;
    const notes = [];
    if (backwards) notes.push(t("截止区间的结束日期应不早于开始日期。","The end of the deadline range must not precede the start."));
    if (cn) notes.push(t("按中国国籍和本科学历预筛。","Preset uses CN and bachelor’s level."));
    if (state.actionable) notes.push(t("可决策说明有条件可核对，个人资格请查看详情。",
      "Actionable records have requirements to check. See details for personal eligibility."));
    if (layer==="radar") notes.push(messages.radar);
    if (state.fit || sort==="eligibility") notes.push(t("只比对已知要求。偏好仅用于同等结果的排序。","Only known requirements are checked. Preferences break ties."));
    if (sort==="completeness") notes.push(t("按已列明的截止日期、地点、资格、学科、费用、资助、材料和形式排序。",
      "Counts listed deadlines, locations, requirements, disciplines, costs, funding, materials and formats."));
    if (sort==="funding") notes.push(t("按全额资助、补贴、其他资助说明排序。","Full funding first, then stipends and other funding information."));
    if (sort==="relevance") notes.push(t("优先匹配标题和机构。","Prioritises title and organisation matches."));
    function hasEvidence(r) {
      const coverage = evidenceFor(r,now);
      return requiredEvidence.every(key=>coverage[key]);
    }
    const rows = backwards ? [] : textMatches(fold(q),order);
    const bookmarks = savedOnly ? new Set(saved) : null;
    const verifiedFirst = layer==="active" && order==="deadline", leads = [];
    explanations.clear();
    filtered = [];
    const counts = {active:0,verified:0,radar:0,archive:0};
    for (const r of rows) {
      if (bookmarks && !bookmarks.has(r.id) || source && r.source!==source || kind && r.kind!==kind) continue;
      if (requiredEvidence.length && !hasEvidence(r)) continue;
      let explanation;
      if (criteria || rank) {
        explanation = compareCriteria(r,state,wanted,now,input);
        if (!explanation) continue;
      } else if (state.fit) {
        const outcome = decision(r,now,input).overall;
        if (!accepts(state.fit,outcome)) continue;
        explanation = plainOutcomes[outcome];
      }
      r.current = classify(r,now);
      counts[r.current]++;
      if (r.current !== "archive") counts.active++;
      if (layer==="active" ? r.current==="archive" : r.current!==layer) continue;
      if (assess) explanations.set(r,explanation);
      if (verifiedFirst && r.current==="radar") leads.push(r);
      else filtered.push(r);
    }
    if (leads.length) filtered = filtered.concat(leads);
    for (const b of $("scope").querySelectorAll("[data-layer]")) {
      const id = b.dataset.layer;
      b.setAttribute("aria-pressed",id===layer);
      b.querySelector("small").textContent = number.format(counts[id]);
    }
    if ($("scope").dataset.help !== layer) {
      $("scope").querySelector(".tip")?.remove();
      $("scope").append(info(layer,layers[layer]));
      $("scope").dataset.help = layer;
    }
    if (criteria && state.keep && filtered.length) {
      const pending = filtered.filter(r=>explanations.get(r).pending.length).length;
      if (pending) notes.push(t("含 "+number.format(pending)+" 条条件待核实的机会，依据较完整的排在前面。",
        "Includes "+number.format(pending)+" with uncertain criteria. Better documented matches come first."));
    }
    $("explain").hidden = !notes.length;
    $("explain").textContent = notes.join(" ");
    // A stable sort keeps the same title/date and verified-first tie breakers.
    if (criteria || rank) filtered.sort((a,b)=>{
      const x = explanations.get(a), y = explanations.get(b);
      return x.pending.length-y.pending.length || y.priority-x.priority ||
        (cn && verifiedFirst ? Number(["grant","research funding"].includes(a.kind))-Number(["grant","research funding"].includes(b.kind)) : 0);
    });
    applied(state);
    $("count").textContent = number.format(filtered.length)+t(" 条结果",filtered.length===1 ? " result" : " results");
    const visible = filtered.slice(0,limit);
    $("rows").replaceChildren(...(filtered.length ? visible.map(entry) : [empty()]));
    syncComparison();
    $("more").hidden = limit >= filtered.length;
    if (parent) {
      const next = $("rows").querySelector('[data-id="'+parent.dataset.id+'"]') || $("rows").children[Math.min(slot,filtered.length-1)];
      (next?.querySelector(focus.matches(".mark") ? ".mark" : focus.matches(".pick") ? ".pick" : "h3 button") || $("q")).focus({preventScroll:true});
    }
  }
  function preferences() {
    const back = detail;
    panel(t("个人资料","Profile"));
    const intro = node("p",t("可选填，仅保存在此浏览器。留空的条件将标注为待核实。",
      "Optional. Saved only in this browser. Unanswered questions stay open."),"hint");
    intro.append(info("privacy",t("本地隐私","Privacy")));
    const inputs = {}, numbers = {age:[0,120],graduation_year:[1900,2200],study_year:[1,30],semesters:[0,100],membership_years:[0,120,0.5],
      admission_year:[1900,2200],gpa:[0,100,"any"],gpa_scale:[0.01,100,"any"],rank_percent:[0,100,"any"],
      work_years:[0,120,"any"],team_size:[1,1000000],partners:[0,1000000],
      ielts:[0,9,0.5],ielts_component:[0,9,0.5],toefl:[0,120]};
    function group(names) {
      const grid = node("div",null,"profile");
      for (const k of names) {
        const input = node(choices[k] ? "select" : "input"), wrap = node("label",profileLabels[k]);
        if (choices[k]) {
          const options = ["",...choices[k]];
          if (profile[k] && !options.includes(profile[k])) options.push(profile[k]);
          for (const v of options) input.add(new Option(answers[v] || v,v));
        } else if (numbers[k]) {
          input.type = "number";
          [input.min,input.max,input.step] = [...numbers[k],1];
        } else if (["birth_date","project_start","project_end"].includes(k)) {
          input.type = "date";
          if (k==="birth_date") input.max = new Date().toISOString().slice(0,10);
        } else {
          input.maxLength = ["nationality","work_permit","visa"].includes(k) || k.endsWith("_country") ? 64 : 100;
          if (k==="nationality" || k==="residence" || k.endsWith("_country"))
            input.placeholder = t("两位地区代码，如 CN","Two letters, e.g. CN");
          if (k==="language") input.placeholder = t("多项用英文逗号分隔","Separate with commas");
        }
        input.id = "profile-"+k;
        input.autocomplete = "off";
        input.value = profile[k]??"";
        inputs[k] = input;
        wrap.append(input);
        grid.append(wrap);
      }
      return grid;
    }
    const main = group(["degree","discipline","enrollment","applicant","nationality","age"]);
    const education = disclosure(t("学籍、毕业与学位","Education & graduation"),"moreProfile",
      group(["target_degree","study_country","admission_year","graduation_year","study_year","semesters","full_time",
        "final_two_years","graduate_before_start","equivalent","kaust_affiliation","gpa","gpa_scale","rank_percent"]));
    const additional = disclosure(t("地区、机构与项目","Residence, institution & project"),"moreProfile",
      group(["residence","birth_date","institution_type","institution_country","nomination","approval","open_license","maintenance_only",
        "membership_years","academician","invited","team_size","partners","work_years","work_permit","visa"]));
    const language = disclosure(t("语言与考试","Language & tests"),"moreProfile",
      group(["language","english_medium","ielts","ielts_component","toefl"]));
    const interests = disclosure(t("地点、时间与费用偏好","Location, dates & cost preferences"),"moreProfile",
      group(["location","target_country","project_start","project_end","fee","funding"]));
    function commit(next) {
      if (Object.keys(next).length) {
        if (!write("profile",next)) return;
      } else {
        try { localStorage.removeItem(key+"profile"); }
        catch { storageWarning(); return; }
      }
      profile = next;
      targetNames = countryNames(profile.target_country);
      needsRender = true;
      if (back) details(back); else dismiss();
      notify(t("个人资料已更新","Profile updated"));
    }
    const actions = node("div",null,"bar");
    actions.append(button(t("保存资料","Save profile"),()=>{
      const next = {...profile};
      inputs.project_end.min = inputs.project_start.value;
      inputs.gpa.max = inputs.gpa_scale.value || "100";
      for (const [k,input] of Object.entries(inputs)) {
        if (!input.checkValidity()) {
          const more = input.closest("details");
          if (more) more.open = true;
          input.focus();
          input.reportValidity();
          return;
        }
        if (input.value.trim()) next[k] = numbers[k] ? Number(input.value) : input.value.trim();
        else delete next[k];
      }
      commit(next);
    },"primary"));
    if (Object.keys(profile).length) {
      actions.append(button(t("导出已保存资料","Export saved profile"),()=>{
        saveFile("opin-profile.json","application/json",JSON.stringify(profile,null,2));
        notify(t("文件含个人资料，请妥善保管。","This download contains personal information. Keep it private."));
      },"text","download"),button(t("删除本地资料","Delete local profile"),()=>{
        if (confirm(t("删除本地个人资料？收藏和保存的搜索将保留。","Delete your local profile? Saves and searches will remain."))) commit({});
      },"text"));
    }
    add(intro,main,education,additional,language,interests,actions);
  }
  function saveFile(filename,mime,text) {
    const a = node("a");
    a.download = filename;
    a.href = URL.createObjectURL(new Blob([text],{type:mime+";charset=utf-8"}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  const xml=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
  const ics=s=>s.replaceAll("\\","\\\\").replace(/\r\n|\r|\n/g,"\\n").replace(/[,;]/g,m=>"\\"+m);
  function wrap(line){
    let n=0,out="";const enc=new TextEncoder();
    for(const c of line){const size=enc.encode(c).length;if(n+size>75){out+="\r\n ";n=1;}out+=c;n+=size;}
    return out;
  }
  const utc=s=>new Date(s).toISOString().slice(0,19).replace(/[-:]/g,"")+"Z";
  function timeline(){
    panel(t("申请时间轴","Application timeline"));
    const milestones=[],undated=[];
    for(const r of items.filter(row=>saved.includes(row.id))){
      if(r.status==="unavailable"||r.conflicts.length||(!r.opens&&!r.deadline)){
        undated.push(r);continue;
      }
      for(const date of ["opens","deadline"])if(r[date])milestones.push({r,date,when:r[date]});
    }
    const now=Date.now();
    const describe=(r,stamp="",label="")=>{
      const layerName=layers[classify(r,now)];
      const b=button(r.title,()=>openDetail(r),"secondary");
      add(node("p",[when(stamp),label,layerName].filter(Boolean).join(" · "),"hint"),b);
    };
    if(!milestones.length&&!undated.length)add(node("p",t("收藏项目后即可在这里按日期查看。","Save opportunities to see their dates here.")));
    for(const past of [false,true]){
      const group=milestones.filter(m=>(bound(m.when,true)<=now)===past)
        .sort((a,b)=>(past?-1:1)*(bound(a.when,false)-bound(b.when,false)));
      if(group.length)add(node("h3",past?t("历史节点","Past dates"):t("即将到来","Upcoming dates")));
      for(const {r,date,when} of group)describe(r,when,date==="opens"?t("开始","Opens"):t("截止","Deadline"));
    }
    if(undated.length)add(node("h3",t("日期待核对","Dates to confirm")));
    for(const r of undated)describe(r,"",rolling(r,now));
  }
  async function download(type){
    render(false);
    let text, mime;
    if(type==="changes"){
      try{
        const delta=await load("changes");
        if(delta.version!==data.generated)throw Error();
        const ids=new Set(filtered.map(r=>r.id));
        const changes=delta.changes.filter(c=>ids.has(c.id)||(savedOnly&&c.op==="remove"&&saved.includes(c.id)));
        text=JSON.stringify({base:delta.base,version:delta.version,scope:"filtered",changes},null,2);
        mime="application/json";
      }catch{
        notify(t("变更暂不可用或版本不一致，请刷新。","Changes unavailable or out of date. Refresh this page."));
        return false;
      }
    }else if(type==="ics"){
      const lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//OPin//Nexus//EN"];
      for(const r of filtered.filter(r=>r.deadline && r.current==="verified")){
        lines.push("BEGIN:VEVENT","UID:"+r.id+"@opin","DTSTAMP:"+utc(data.generated),
          r.deadline.length===10?"DTSTART;VALUE=DATE:"+r.deadline.replaceAll("-",""):"DTSTART:"+utc(r.deadline),
          "SUMMARY:"+ics(r.title),"URL:"+r.url,"END:VEVENT");
      }
      lines.push("END:VCALENDAR");text=lines.map(wrap).join("\r\n")+"\r\n";mime="text/calendar";
    }else if(type==="xml"){
      text='<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>OPin</title><link>https://styayur.github.io/OPin/</link><description>Filtered snapshot</description>'+
        filtered.map(r=>'<item><guid isPermaLink="false">'+xml(r.id)+'</guid><title>'+xml(r.title)+'</title><link>'+xml(r.url)+'</link><description>'+xml(layers[r.current]+" · "+r.deadline)+'</description></item>').join("")+'</channel></rss>';
      mime="application/rss+xml";
    }else{
      text=JSON.stringify({version:1,snapshot:data.generated,attribution:data.attribution,items:filtered.map(({current,...r})=>({...r,layer:current}))},null,2);mime="application/json";
    }
    saveFile(type==="changes"?"opin-changes.json":"opin."+type,mime,text);
  }
  function manage() {
    panel(t("保存的搜索","Saved searches"));
    if (!searches.length) add(node("p",t("设置筛选条件后，点击“保存搜索”即可在此重新使用。","Save a search to reuse its filters here."),"hint"));
    searches.forEach((s,i) => {
      const line = node("div",null,"bar savedSearch");
      const title = [s.q,layers[s.layer],...[...fields,...toggles].map(id=>activeLabel(id,s[id])),
        s.savedOnly && t("收藏","Saved")].filter(Boolean).join(" · ");
      line.append(button(title,()=>{
        restore(s);
        dismiss();
        render();
      },"text"),button(t("移除","Remove"),()=>{
        searches.splice(i,1);
        write("searches",searches);
        manage();
      },"text","close"));
      add(line);
    });
    const actions = node("div",null,"bar");
    for (const [type,label] of [["xml","RSS"],["ics","ICS"],["json","JSON"],["changes",t("最新变更","Changes")]]) {
      actions.append(button(label,async()=>{
        try {
          if (await download(type) !== false) notify(t("已请求下载 · ","Download requested · ")+label);
        } catch { notify(t("导出失败，请重试。","Export failed. Try again.")); }
      },"secondary","download"));
    }
    add(heading(t("导出当前结果","Export results"),"export"),
      node("p",t("文件为本地快照。日历仅包含列明截止日期且确认开放的项目。","Files are snapshots. Calendars include verified openings with a deadline only."),"hint"),
      actions, heading(t("订阅全部确认开放的机会","Subscribe to all verified openings")),
      link("RSS","api/v1/feed.xml"),link("ICS","api/v1/calendar.ics"),link(t("完整变更集","All changes"),"api/v1/changes.json"));
  }
  function about() {
    panel(t("关于 OPin","About OPin"));
    const repo = "https://github.com/styayur/OPin";
    const guide = node("div",null,"guide");
    for (const k of ["verified","radar","archive"]) guide.append(heading(layers[k]),node("p",messages[k],"hint"));
    add(guide);
    if (data) {
      const sources = Object.entries(data.sources);
      const states = {
        HEALTHY:t("正常","Healthy"), EMPTY_VALID:t("目前无记录","No current records"),
        DEGRADED:t("采集不稳定","Degraded"), PARTIAL:t("部分采集","Partial"),
        STALE:t("核验过期","Stale"), BLOCKED_POLICY:t("访问政策受限","Access restricted"),
        QUARANTINED:t("暂停使用","Quarantined"), RETIRED:t("停止维护","Retired")
      };
      const problems = sources.filter(hasIssue);
      const observations = items.map(r=>r.observed).filter(Boolean).sort((a,b)=>Date.parse(b)-Date.parse(a));
      const active = items.filter(r=>classify(r,Date.now())!=="archive");
      const coverage = active.filter(r=>r.evidence.eligibility).length;
      add(heading(t("数据更新","Data updates"),"refresh"),
        node("p",t("当前索引生成于 ","Index built ")+timestamp(data.generated)),
        node("p",t("最近成功采集于 ","Latest observation ")+timestamp(observations[0])),
        node("p",t("近期机会中有 ","Current records with eligibility notes · ")+number.format(coverage)+" / "+number.format(active.length)+t(" 条有资格说明。","")),
        node("p",t("线上数据随核验滚动更新，发行包保留当时的固定快照。","The live index rolls forward with checks. Release downloads retain a fixed snapshot."),"hint"));
      if (problems.length) {
        const problem = disclosure(t("采集异常或不完整","Failed or partial checks")+" · "+problems.length,"issues");
        for (const [id,s] of problems) {
          const line = node("p",null,"hint");
          line.append(link(sourceName(id),s.sample || s.url)," · ",states[s.health?.state] || (s.error==="empty" ? t("无返回记录","Empty response")
            : s.error ? t("未能核验","Check failed") : t("部分采集","Partial"))," · "+timestamp(s.health?.last_attempt || s.attempted));
          if (s.health?.next_check) line.append(t(" · 下次检查 "," · Check due ")+timestamp(s.health.next_check));
          problem.append(line);
        }
        add(problem);
      }
      if (sources.some(([,s])=>s.health)) {
        const checks = disclosure(t("全部来源健康情况","All source checks"),"issues");
        for (const [id,s] of sources) {
          const h = s.health;
          if (!h) continue;
          const line = node("p",null,"hint");
          line.append(link(sourceName(id),s.sample || s.url)," · ",states[h.state] || t("待核实","To check"));
          if (h.last_success) line.append(t(" · 最近成功 "," · Last success ")+timestamp(h.last_success));
          if (h.next_check) line.append(t(" · 下次检查 "," · Check due ")+timestamp(h.next_check));
          checks.append(line);
        }
        add(checks);
      }
    }
    add(heading(t("使用与授权","Usage & rights"),"rights"),node("p",messages.rights,"hint"),
      link(t("采集方法","Methods"),"method.html"),link(t("网页变更历史","Web history"),repo+"/commits/main/docs/index.html"),
      link(t("发行与固定快照","Releases & snapshots"),repo+"/releases"),link(t("软件许可","Software licence"),repo+"/blob/main/LICENSE"),
      link(t("公告权利说明","Notice rights"),repo+"/blob/main/README.md#licence"),
      link("OpenAPI","api/v1/openapi.json"),link("GitHub · CLI · MCP",repo+"/blob/main/DISCOVERY.md"));
    if (data) add(disclosure(t("来源与署名","Attribution"),"credits",...data.attribution.map(s=>node("p",s,"hint"))));
  }
  const hasIssue = ([,s])=>s.health ? !["HEALTHY","EMPTY_VALID"].includes(s.health.state)
    : s.error || s.complete===false;
  document.documentElement.lang = zh ? "zh-CN" : "en";
  document.title = "OPin · "+t("开放机会索引","Open Opportunity Index");
  if (!zh) {
    document.querySelectorAll("[data-en]").forEach(el=>el.textContent=el.dataset.en);

    $("lang").textContent="中文";
    $("lang").lang="zh-CN";
  }
  const compact = matchMedia("(max-width:36rem)");
  function placeholder() {
    $("q").placeholder = compact.matches ? t("搜索机会","Search opportunities")
      : t("搜索主题、机构或地点","Search topics, organisations or places");
  }
  compact.addEventListener("change",placeholder);
  placeholder();
  for (const el of document.querySelectorAll("[data-icon]")) el.prepend(icon(el.dataset.icon));
  for (const [k,label] of Object.entries(layers)) {
    const tab = button("",()=>{layer=k;render();});
    tab.append(node("span",label,"full"),node("span",({radar:"Radar",verified:"Verified"})[k] || label,"brief"));
    tab.append(node("small"));
    tab.dataset.layer=k;
    $("scope").append(tab);
  }

  $("scope").append(info(layer,layers[layer]));
  $("scope").dataset.help = layer;
  $("lang").onclick=()=>{if(write("zh",!zh)) location.reload();};
  $("pref").onclick=preferences;
  $("compare").onclick=compare;
  $("timeline").onclick=timeline;
  $("manage").onclick=manage;
  $("info").onclick=about;
  $("saved").onclick=()=>{savedOnly=true;render();};
  $("discover").onclick=()=>{savedOnly=false;render();};
  $("remember").onclick=()=>{
    const state = filterState();
    const distinct = searches.filter(s=>JSON.stringify(s)!==JSON.stringify(state));
    if (distinct.length >= 50) {
      manage();
      notify(t("已保存 50 条搜索。请先移除不再需要的搜索。","50 searches saved. Remove one before adding another."));
      return;
    }
    searches = [state,...distinct];
    manage();
    if (write("searches",searches)) notify(t("已保存搜索","Search saved"));
  };
  $("toggle").onclick=()=>{
    $("filters").hidden = !$("filters").hidden;
    $("toggle").setAttribute("aria-expanded",!$("filters").hidden);
  };
  $("reset").onclick=()=>{ reset(); $("q").focus({preventScroll:true}); };
  $("clear").onclick=()=>{ $("q").value=""; render(); $("q").focus({preventScroll:true}); };
  $("more").onclick=()=>{
    const last = limit;
    limit+=25;
    render(false);
    $("rows").children[last]?.querySelector("h3 button").focus({preventScroll:true});
  };
  let composing = false;
  $("q").addEventListener("compositionstart",()=>{ composing=true; });
  $("q").addEventListener("compositionend",()=>{ composing=false; render(); });
  $("q").oninput=e=>{ if (!e.isComposing && !composing) render(); };
  for (const id of [...fields,...toggles,"sort"]) $(id).onchange=()=>render();
  async function load(name) {
    const options = {cache:"no-cache"};
    if (name==="semantics") options.signal = AbortSignal.timeout(10000);
    const response = await fetch("api/v1/"+name+".json",options);
    if (!response.ok) throw Error();
    return response.json();
  }
  function loadSnapshot() {
    return Promise.all([load("index"),load("terms"),load("semantics").catch(()=>null)]);
  }
  async function start(request=loadSnapshot()) {
    $("rows").replaceChildren();
    $("count").textContent=t("正在载入机会…","Loading opportunities…");
    try {
      const [snapshot,dict,extension] = await request;
      data=snapshot;
      terms=dict;
      items=data.items;
      clockValues.clear();
      sorted.clear();
      searchesByText.clear();
      annotations = compatible(extension,data) ? extension.items : null;
      $("availability").hidden = !!annotations;
      $("availability").replaceChildren(t("部分资料未能同步。已保留基础索引，暂不应用扩展筛选。",
        "Some data did not sync. Basic search is available. Additional filters are paused."),
        button(t("重试","Retry"),()=>location.reload(),"text"));
      for (const id of extensions) $(id).disabled = !annotations || proofs.includes(id) && !globalThis.Cognition?.coverage;
      for (const option of $("sort").options) {
        if (["eligibility","funding","completeness"].includes(option.value)) option.disabled = !annotations;
      }
      try {
        const prior = JSON.parse(sessionStorage.getItem(key+"comparison"));
        if (Array.isArray(prior)) candidates = [...new Set(prior)].filter(id=>items.some(r=>r.id===id)).slice(0,3);
      } catch { /* New comparison. */ }
      for (const k of ["kind","source"]) {
        const control = $(k);
        control.replaceChildren(new Option(k==="kind" ? t("全部类别","All topics") : t("全部来源","All sources"),""));
        const label = k==="kind" ? topic : sourceName;
        const collator = new Intl.Collator(locale);
        [...new Set(items.map(r=>r[k]))].sort((a,b)=>collator.compare(label(a),label(b)))
          .forEach(v=>control.add(new Option(label(v),v)));
      }
      $("asof").replaceChildren(t("索引更新 · ","Updated ")+day(data.generated)+" UTC",info("fresh",t("数据时效","Freshness")));
      const issues = Object.entries(data.sources).filter(hasIssue).length;
      if (issues) $("asof").prepend(button(t(issues+" 个来源需复核",issues+" source checks to review"),()=>{
        about();
        const problems = body.querySelector(".issues");
        problems.open = true;
        problems.querySelector("summary").focus();
        problems.scrollIntoView({block:"start"});
      },"issuesLink"));
      try { restore(JSON.parse(sessionStorage.getItem(key+"view"))); } catch { /* Keep defaults. */ }
      render();
      if (routeId()) route();
      const refresh = () => {
        if (document.hidden || composing) return;
        if (dialog.open) { needsRender=true; refreshPanel?.(); return; }
        render(false);
      };
      setInterval(refresh,60000);
      document.addEventListener("visibilitychange",refresh);
    } catch {
      data=null;
      $("count").textContent=t("数据暂时无法载入","Index unavailable");
      const error = node("section",null,"empty");
      error.append(node("p",t("请检查网络后重试，或浏览经典索引。","Check your connection or browse the classic index.")),
        button(t("重新载入","Retry"),()=>start(),"secondary"),link(t("经典索引","Classic index"),"classic.html"));
      $("rows").replaceChildren(error);
    }
  }
  if (storageError) storageWarning();
  start(initial);
})();
