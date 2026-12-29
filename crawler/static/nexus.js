"use strict";
(() => {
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
    scaleai:"Scale AI", figureai:"Figure AI", huggingface:"Hugging Face", deepmind:"DeepMind", spacex:"SpaceX"
  };
  function sourceName(key) {
    const id = key.replace(/^(board|lever)-/, "");
    return names[id] || id.replaceAll("-"," ").replace(/^./, c => c.toUpperCase());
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
    share:"M12 15V3m-5 5 5-5 5 5M6 11H4v10h16V11h-2", copy:"M8 8h12v13H8zM4 16V3h11"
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
      if (target.protocol === "https:" || target.origin === location.origin) a.href = target.href;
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
    privacy:t("资料、搜索和收藏只存放在本浏览器。分享链接和导出文件不包含个人资料。","Your profile, searches and saves stay in this browser. Shared URLs and exports exclude profile data."),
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
  function bound(s,late){
    return Date.parse(s)+(s.length===10?(late?36:-14)*3600000:0);
  }
  function classify(r,now){
    if(r.conflicts.length)return "radar";
    if(r.status==="closed"||(r.deadline && now>=bound(r.deadline,true)))return "archive";
    if(r.official && r.status==="open" && r.evidence.declaration && Date.parse(r.observed)<=now &&
      now<Date.parse(r.expires) && (!r.opens||Date.parse(r.observed)>=bound(r.opens,true)) &&
      (!r.deadline||now<bound(r.deadline,false))) return "verified";
    return "radar";
  }
  function check(r){
    const current=$("cn").checked?{...profile,nationality:"CN",degree:"bachelor"}:profile, results={};
    for (const dim of Object.keys(dims)){
      const rule=r.rules[dim], answer=current[dim], now=Date.now();
      let state="unknown",reason="";
      if(rule && answer!==undefined && answer!=="" && rule.evidence){
        const values=String(answer).split(",").map(fold);
        if(r.status==="unavailable"||r.conflicts.length||!(Date.parse(r.observed)<=now && now<Date.parse(rule.expires||r.expires))){
          reason=t("证据失效或有冲突","Expired or conflicting evidence");
        } else {
          reason=rule.evidence;
          if(dim==="age" && ("min" in rule || "max" in rule)) state=answer>=(rule.min??0)&&answer<=(rule.max??120)?"match":"mismatch";
          else if(values.some(v=>rule.deny?.includes(v))) state="mismatch";
          else if(values.some(v=>rule.allow?.includes(v))) state="match";
          else state=rule.exclusive?"mismatch":"review";
        }
      }
      results[dim]={state,reason};
    }
    return results;
  }
  let data, terms, items = [], filtered = [], limit = 25, layer = "active", savedOnly = false;
  let profile = read("profile",{}), saved = read("saved",[]), searches = read("searches",[]);
  if (!Array.isArray(saved)) saved = [];
  if (!Array.isArray(searches)) searches = [];
  if (typeof profile !== "object" || Array.isArray(profile)) profile = {};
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
  let opener, y = 0, detail, needsRender = false;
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
    $("panelTitle").textContent = title;
    body.onscroll = null;
    $("notice").hidden = true;
    $("notice").replaceChildren();
    body.replaceChildren();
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
    if (Object.values(r.evidence.fields).some(f => f?.state === "needs_review"))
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
  function eligibility(r) {
    const results = check(r), entries = Object.entries(results);
    const known = entries.filter(([k]) => r.rules[k]?.evidence);
    const missing = entries.filter(([k]) => !r.rules[k]?.evidence);
    const note = r.evidence.eligibility;
    const group = node("section",null,"eligibility");
    const issue = r.conflicts.length || r.status === "unavailable";
    const preset = $("cn").checked;
    const noProfile = !Object.keys(profile).length && !preset;
    const mismatch = entries.some(([,v]) => v.state === "mismatch");
    const all = entries.every(([,v]) => v.state === "match");
    group.append(heading(t("申请资格与偏好","Eligibility & preferences"),"match"));
    if (note && note !== r.evidence.applicant_restriction) group.append(node("p", note));
    if (r.evidence.guidance) group.append(link(t("项目通用条件","Programme guidance"),r.evidence.guidance.url));
    if (!known.length) {
      group.append(node("p", note || r.evidence.applicant_restriction
        ? t("请按公告所列条件自行核对，暂无法自动比对。","Check the stated conditions yourself. No automated comparison is available.")
        : t("当前来源未提供可比对的条件，无法判断个人资格。","The source provides no comparable conditions. Personal eligibility is undetermined.")));
    } else {
      const outcome = issue ? t("依据有冲突或暂不可用，无法判断。","Conflicting or unavailable evidence prevents a decision.")
        : mismatch ? t("有条件或偏好不符合","A condition or preference is unmet")
        : all && !r.evidence.applicant_restriction ? t("已列条件均符合","All listed conditions match")
        : t("尚无法确认整体资格","Overall eligibility is undetermined");
      group.append(node("p",t("本地比对 · ","Local comparison · ")+outcome, mismatch ? "risk" : "hint"));
      if (preset) group.append(node("p",t("预筛使用中国国籍与本科学历，未修改个人资料。","Preset uses CN and bachelor’s level without changing your profile."),"hint"));
      const list = node("dl");
      for (const [k,result] of known.sort((a,b) => Number(b[1].state === "mismatch")-Number(a[1].state === "mismatch"))) {
        const rule = r.rules[k];
        const reason = issue ? states.unknown
          : !(Date.parse(r.observed)<=Date.now() && Date.now()<Date.parse(rule.expires || r.expires))
            ? t("核验已过期或缺少核验时间","Expired or undated evidence")
          : result.state === "unknown" ? t("未提供此项资料","No profile answer") : states[result.state];
        const value = node("dd",reason,result.state);
        const proof = k === "fee" ? feeText(r) : rule.evidence;
        if (proof && proof !== note && !note?.includes(proof)) value.append(node("p",proof,"hint"));
        list.append(node("dt",dims[k]),value);
      }
      group.append(list);
    }
    if (missing.length) {
      const label = t(missing.length+" 项待核实",missing.length+" to check");
      const extra = disclosure(label,"unknown",node("p",missing.map(([k])=>dims[k]).join(t("、",", "))),
        node("p",t("缺少可核验的条件。费用未说明时，请与主办方确认。","No usable evidence for these conditions. Check any unstated fees with the organiser."),"hint"));
      const wrap = node("div",null,"pending");
      wrap.append(extra,info("unknown",label));
      group.append(wrap);
    }
    group.append(button(noProfile ? t("填写可选资料","Add an optional profile") : t("编辑个人资料","Edit profile"),preferences,"text","user"));
    return group;
  }
  function feeText(r) {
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
  const fieldLabel = key => fieldNames[key] || dims[key] || key.replaceAll("_"," ");
  const present = v => v != null && v !== "";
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
    if (r.conflicts.length) proof.append(node("p",t("来源说法不一，请分别核对。","Sources disagree. Compare each record."),"risk"));
    proof.append(...evidenceRows(r,legacy));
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
      horizon ||= fetch("data/opportunities.json").then(response => {
        if (!response.ok) throw Error();
        return response.json();
      });
      const snapshot = await horizon;
      if (!placeholder.isConnected) return;
      const row = snapshot.items.find(item => item.id === r.id);
      if (!row || snapshot.dataset_version !== data.sources[r.source].snapshot) throw Error();
      const prize = row.prize;
      if (prize.description || prize.amount != null) {
        if (!placeholder.children.length) placeholder.append(heading(t("费用与资助","Fees & funding"),"prize"));
        const basis = {total_pool:t("奖金池","Total pool"), single_award:t("单项奖金","Individual award"),
          per_award_range:t("单项奖金范围","Award range")}[prize.amount_basis];
        placeholder.append(node("p",[basis,prize.amount == null ? "" : number.format(prize.amount),
          prize.currency,prize.description].filter(present).join(" · ")));
      }
      if (row.entry_fee.amount != null) placeholder.append(node("p",number.format(row.entry_fee.amount)+" "+(row.entry_fee.currency || "")));
      if (proof.isConnected && !proof.querySelector("[open]") && !proof.contains(document.activeElement))
        proof.replaceWith(reader(r,row));
    } catch {
      horizon = null;
      placeholder.append(node("p",t("补充信息未能载入，请查阅原公告。","Additional details unavailable. Check the notice."),"risk"));
    }
  }
  function details(r) {
    const current = classify(r,Date.now());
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
    const deadline = node("p",t("截止","Deadline"));
    deadline.append(node("strong",r.deadline ? day(r.deadline) : t("未列明","Unspecified")));
    if (r.deadline) {
      const exact = node("span",precision(r.deadline),"hint");
      exact.append(info("time",fieldLabel("deadline")));
      deadline.append(exact);
    }
    dates.append(deadline);
    if (r.opens) dates.append(node("p",t("开始 · ","Opens · ")+when(r.opens),"hint"));
    add(dates);
    const warnings = flags({...r,current});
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
    actions.append(link(label,r.url,"primary"),bookmark(r),
      button(t("复制链接","Copy link"),()=>copy(location.origin+location.pathname+location.hash),"text","share"));
    add(actions,eligibility(r));
    const money = node("section",null,"money");
    const funding = r.evidence.fields.fields?.["Funding type"];
    if (feeText(r) || funding || r.rules.funding) {
      money.append(heading(t("费用与资助","Fees & funding"),"prize"),
        node("p",[feeText(r),funding || r.rules.funding?.evidence].filter(Boolean).join(" · ")));
    }
    add(money, proof);
    if (data.sources[r.source]?.origin === "horizon") {
      add(link(t("详细记录与历史","Full record and history"),"opportunity/"+r.id+"/"));
      classicData(r,money,proof);
    }
    if (r.series) {
      const related = items.filter(x=>x.series===r.series && x.id!==r.id);
      if (related.length) add(disclosure(t("其他届次","Other editions"),"editions",...related.map(x =>
        button([x.edition || x.title,when(x.deadline)].filter(Boolean).join(" · "),()=>openDetail(x),"text"))));
    }
    add(advanced(r));
    body.scrollTop = 0;
  }
  const texts = new WeakMap();
  function expand(word) {
    const group = Object.entries(terms).find(([k,v])=>word===k || v.includes(word));
    return (group ? [group[0],...group[1]] : [word]).map(w =>
      /^(?:[a-z]{1,3}|interns?|co-op)$/.test(w) ? new RegExp("\\b"+w+"\\b") : w);
  }
  function matchText(r,words) {
    const text = texts.get(r) ?? fold([r.title,r.kind,r.location,r.organizer,r.source,
      r.program,r.field,r.series,r.edition,sourceName(r.source),topic(r.kind)].join(" "));
    texts.set(r,text);
    return words.every(group => group.some(w => typeof w==="string" ? text.includes(w) : w.test(text)));
  }
  function filterState() {
    const state = {layer,savedOnly,cn:$("cn").checked};
    for (const key of ["q","source","kind","sort"]) state[key] = $(key).value;
    return state;
  }
  function restore(state) {
    if (!state) return;
    for (const id of ["q","source","kind","sort"]) {
      $(id).value = state[id] || "";
      if ($(id).selectedIndex === -1) $(id).selectedIndex = 0;
    }
    $("cn").checked = !!state.cn;
    layer = Object.hasOwn(layers,state.layer) ? state.layer : "active";
    savedOnly = !!state.savedOnly;
  }
  function reset() {
    restore({savedOnly});
    render();
  }
  function applied() {
    const active = $("applied");
    active.replaceChildren();
    for (const id of ["kind","source","cn"]) {
      const control = $(id);
      const title = id === "cn" ? control.checked && control.nextElementSibling.textContent
        : control.value && control.selectedOptions[0].text;
      if (!title) continue;
      const remove = button(title,()=>{
        if (id === "cn") control.checked = false;
        else control.value = "";
        render();
        $("toggle").focus({preventScroll:true});
      },"remove");
      remove.append(icon("close"));
      remove.setAttribute("aria-label",t("移除筛选 · ","Remove filter · ")+title);
      active.append(remove);
    }
    $("clear").hidden = !$("q").value;
    $("reset").hidden = !active.children.length && !$("q").value && layer === "active" && $("sort").value === "deadline";
  }
  function entry(r) {
    const row = node("article",null,"entry");
    row.dataset.id = r.id;
    const date = node(r.deadline ? "time" : "span",r.deadline ? day(r.deadline) : t("未列截止","No date listed"),"date");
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
    text.append(name,meta);
    row.append(date,text,node("span",layers[r.current],"tag "+r.current),bookmark(r,true));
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
    const state = filterState(), now = Date.now();
    const {q,cn,source,kind,sort} = state;
    const words = fold(q).split(/\s+/).filter(Boolean).map(expand);
    try { sessionStorage.setItem(key+"view",JSON.stringify(state)); } catch { /* Optional session continuity. */ }
    $("discover").setAttribute("aria-pressed",!savedOnly);
    $("saved").setAttribute("aria-pressed",savedOnly);
    $("timeline").hidden = !savedOnly;
    $("heading").textContent = savedOnly ? t("我的收藏","Saved opportunities") : t("开放机会索引","Opportunity index");
    $("explain").hidden = !cn && layer !== "radar";
    $("explain").textContent = cn ? t("按中国国籍和本科学历预筛，保留未知条件。近期列表中机构资助排在其他机会之后。",
      "CN and bachelor’s preset. Unknowns are retained. Public and research funding follow other current opportunities.") : messages.radar;
    const pool = items.filter(r => (!savedOnly || saved.includes(r.id)) && (!source || r.source === source)
      && (!kind || r.kind === kind) && (!words.length || matchText(r,words))
      && (!cn || !Object.values(check(r)).some(x=>x.state==="mismatch")));
    const counts = {active:0,verified:0,radar:0,archive:0};
    for (const r of pool) {
      r.current = classify(r,now);
      counts[r.current]++;
      if (r.current !== "archive") counts.active++;
    }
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
    filtered = pool.filter(r => layer==="active" ? r.current!=="archive" : r.current===layer);
    filtered.sort((a,b)=>sort==="title" ? a.title.localeCompare(b.title) : sort==="updated" ? Date.parse(b.updated)-Date.parse(a.updated) :
      (cn && layer==="active" ? Number(["grant","research funding"].includes(a.kind))-Number(["grant","research funding"].includes(b.kind)) : 0) ||
      (layer==="active" ? Number(b.current==="verified")-Number(a.current==="verified") : 0) ||
      (bound(a.deadline,false)||Infinity)-(bound(b.deadline,false)||Infinity)||a.title.localeCompare(b.title));
    applied();
    $("count").textContent = number.format(filtered.length)+t(" 条结果",filtered.length===1 ? " result" : " results");
    $("rows").replaceChildren(...(filtered.length ? filtered.slice(0,limit).map(entry) : [empty()]));
    $("more").hidden = limit >= filtered.length;
    if (parent) {
      const next = $("rows").querySelector('[data-id="'+parent.dataset.id+'"]') || $("rows").children[Math.min(slot,filtered.length-1)];
      (next?.querySelector(focus.matches(".mark") ? ".mark" : "h3 button") || $("q")).focus({preventScroll:true});
    }
  }
  function preferences() {
    const back = detail;
    panel(t("个人资料","Profile"));
    const intro = node("p",t("可选填，仅保存在此浏览器。","Optional. Saved in this browser only."),"hint");
    intro.append(info("privacy",t("本地隐私","Privacy")));
    const fields = {}, grid = node("div",null,"profile");
    const choices = {degree:["bachelor","master","phd"], fee:["free","paid"],funding:["funded","unfunded"]};
    const options = {"":t("未填写","Unspecified"),bachelor:t("本科","Bachelor’s"),master:t("硕士","Master’s"),phd:t("博士","Doctorate"),
      free:t("免费","Free"),paid:t("付费","Paid"),funded:t("有资助","Funded"),unfunded:t("无资助","Unfunded")};
    for (const [k,label] of Object.entries(dims)) {
      const input = node(choices[k]?"select":"input"), wrap = node("label",label);
      if (choices[k]) for (const v of ["",...choices[k]]) input.add(new Option(options[v],v));
      if (k==="age") { input.type="number"; input.min=0; input.max=120; }
      if (k==="nationality") input.placeholder=t("两位地区代码，如 CN","Two letters, e.g. CN");
      if (k==="language") input.placeholder=t("多项用英文逗号分隔","Separate with commas");
      input.maxLength = 100;
      input.id = "profile-"+k;
      input.value = profile[k]??"";
      fields[k] = input;
      wrap.append(input);
      grid.append(wrap);
    }
    function commit(next) {
      if (!write("profile", next)) return;
      profile = next;
      needsRender = true;
      if (back) details(back); else dismiss();
      notify(t("个人资料已更新","Profile updated"));
    }
    const actions = node("div",null,"bar");
    actions.append(button(t("保存资料","Save profile"),()=>{
      if (!fields.age.reportValidity()) return;
      const next = {...profile};
      for (const [key,field] of Object.entries(fields)) {
        if (field.value.trim()) next[key] = key === "age" ? Number(field.value) : field.value.trim();
        else delete next[key];
      }
      commit(next);
    },"primary"));
    if (Object.keys(profile).length) actions.append(button(t("删除本地资料","Delete local profile"),()=>{
      if (confirm(t("删除本地个人资料？收藏和保存的搜索将保留。","Delete your local profile? Saves and searches will remain."))) commit({});
    },"text"));
    add(intro,grid,actions);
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
    for(const r of undated)describe(r);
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
    const a=node("a");a.download=type==="changes"?"opin-changes.json":"opin."+type;a.href=URL.createObjectURL(new Blob([text],{type:mime+";charset=utf-8"}));
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  function manage() {
    panel(t("保存的搜索","Saved searches"));
    if (!searches.length) add(node("p",t("设置筛选条件后，点击“保存搜索”即可在此重新使用。","Save a search to reuse its filters here."),"hint"));
    searches.forEach((s,i) => {
      const line = node("div",null,"bar savedSearch");
      const title = [s.q,s.kind && topic(s.kind),s.source && sourceName(s.source),layers[s.layer],
        s.cn && t("中国大陆本科生","CN undergraduate"),s.savedOnly && t("收藏","Saved")].filter(Boolean).join(" · ");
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
      const problems = sources.filter(([,s])=>s.error || s.complete===false);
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
          line.append(link(sourceName(id),s.url)," · ",s.error==="empty" ? t("无返回记录","Empty response")
            : s.error ? t("未能核验","Check failed") : t("部分采集","Partial")," · "+timestamp(s.attempted));
          problem.append(line);
        }
        add(problem);
      }
    }
    add(heading(t("使用与授权","Usage & rights"),"rights"),node("p",messages.rights,"hint"),
      link(t("采集方法","Methods"),"method.html"),link(t("网页变更历史","Web history"),repo+"/commits/main/docs/index.html"),
      link(t("发行与固定快照","Releases & snapshots"),repo+"/releases"),link(t("软件许可","Software licence"),repo+"/blob/main/LICENSE"),
      link(t("公告权利说明","Notice rights"),repo+"/blob/main/README.md#licence"),
      link("OpenAPI","api/v1/openapi.json"),link("GitHub · CLI · MCP",repo+"/blob/main/DISCOVERY.md"));
    if (data) add(disclosure(t("来源与署名","Attribution"),"credits",...data.attribution.map(s=>node("p",s,"hint"))));
  }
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
  for (const id of ["kind","source","sort","cn"]) $(id).onchange=()=>render();
  async function load(name) {
    const response = await fetch("api/v1/"+name+".json");
    if (!response.ok) throw Error();
    return response.json();
  }
  async function start() {
    $("rows").replaceChildren();
    $("count").textContent=t("正在载入机会…","Loading opportunities…");
    try {
      const [snapshot,dict] = await Promise.all([load("index"),load("terms")]);
      data=snapshot;
      terms=dict;
      items=data.items;
      for (const k of ["kind","source"]) {
        const control = $(k);
        control.replaceChildren(new Option(k==="kind" ? t("全部类别","All topics") : t("全部来源","All sources"),""));
        const label = k==="kind" ? topic : sourceName;
        [...new Set(items.map(r=>r[k]))].sort((a,b)=>label(a).localeCompare(label(b),locale))
          .forEach(v=>control.add(new Option(label(v),v)));
      }
      $("asof").replaceChildren(t("索引更新 · ","Updated ")+day(data.generated)+" UTC",info("fresh",t("数据时效","Freshness")));
      try { restore(JSON.parse(sessionStorage.getItem(key+"view"))); } catch { /* Keep defaults. */ }
      render();
      if (routeId()) route();
      const refresh = () => {
        if (document.hidden || composing) return;
        if (dialog.open) { needsRender=true; return; }
        render(false);
      };
      setInterval(refresh,60000);
      document.addEventListener("visibilitychange",refresh);
    } catch {
      data=null;
      $("count").textContent=t("数据暂时无法载入","Index unavailable");
      const error = node("section",null,"empty");
      error.append(node("p",t("请检查网络后重试，或浏览经典索引。","Check your connection or browse the classic index.")),
        button(t("重新载入","Retry"),start,"secondary"),link(t("经典索引","Classic index"),"classic.html"));
      $("rows").replaceChildren(error);
    }
  }
  if (storageError) storageWarning();
  start();
})();
