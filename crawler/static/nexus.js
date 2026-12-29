"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const key = "opin.nexus.";
  function read(name, fallback) {
    try { return JSON.parse(localStorage.getItem(key+name)) ?? fallback; }
    catch { return fallback; }
  }
  function write(name,value) {
    try { localStorage.setItem(key+name,JSON.stringify(value)); }
    catch { $("warning").hidden=false; $("warning").textContent=t("本地存储不可用","Storage unavailable"); }
  }
  const zh=read("zh",navigator.language.startsWith("zh"));
  const t=(cn,en)=>zh?cn:en, fold=s=>s.normalize("NFKC").toLowerCase().trim();
  const dims={nationality:t("国籍代码","Nationality code"),age:t("年龄","Age"),degree:t("学历","Degree"),
    language:t("语言（逗号分隔）","Languages (comma separated)"),discipline:t("专业","Discipline"),
    location:t("意向地点","Preferred location"),fee:t("费用","Fee"),funding:t("奖助","Funding")};
  const states={match:t("符合","Match"),mismatch:t("不符合","Mismatch"),review:t("请人工确认","Review"),
    unknown:t("未知","Unknown")};
  const layers={active:t("近期","Recent"),verified:t("确认开放","Verified"),radar:t("待核实","Radar"),archive:t("已归档","Archive")};
  const labels={grant:t("公共资助","Public grants"),exchange:t("国际交流","International exchange"),conference:t("会议征稿","Conferences"),internship:t("实习","Internships"),
    "research funding":t("科研资助","Research funding"),"research internship":t("科研实习","Research internships"),
    "open_source grant":t("开源资助","Open source grants"),academic_competition:t("学科竞赛","Academic competitions"),
    research_academic:t("学术研究","Research"),literature:t("文学","Literature"),
    open_source:t("开源","Open source"),hackathon:t("黑客松","Hackathons"),
    innovation_entrepreneurship:t("创新创业","Innovation"),scholarship_grant:t("奖学金","Scholarships"),
    other:t("其他","Other"),photography:t("摄影","Photography"),design:t("设计","Design")};
  let data,terms,items=[],filtered=[],limit=25,layer="active",savedOnly=false,profile=read("profile",{}),
      saved=read("saved",[]), searches=read("searches",[]);
  if (!Array.isArray(saved)) saved=[];
  if (!Array.isArray(searches)) searches=[];
  if (typeof profile!=="object" || Array.isArray(profile)) profile={};
  const node=(tag,text,cls)=>{const el=document.createElement(tag);
    if(text!=null) el.textContent=text; if(cls) el.className=cls; return el;};
  function button(text,action,cls){const el=node("button",text,cls);el.onclick=action;return el;}
  function link(text,url,cls){
    const a=node("a",text,cls), href=new URL(url,location.href);
    if(href.protocol==="https:" || href.origin===location.origin) a.href=href.href;
    a.rel="noreferrer noopener";return a;
  }
  const add=(...nodes)=>$("body").append(...nodes);
  function panel(title){
    $("panelTitle").textContent=title;$("body").replaceChildren();
    if(!$("panel").open) $("panel").showModal();$("panel").scrollTop=0;
  }
  const short=s=>s?s.slice(0,10):"—";
  const timestamp=s=>s?new Date(s).toLocaleString(zh?"zh-CN":"en-GB",{dateStyle:"medium",timeStyle:"short"}):"—";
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
  function details(r){
    panel(t("机会详情","Opportunity details"));
    add(node("h3",r.title),node("p",layers[classify(r,Date.now())]+" · "+r.source));
    if(r.conflicts.length||r.status==="unavailable")
      add(node("p",t("来源失效或存在冲突，下列日期仅供回溯。","Unavailable or conflicting evidence. Dates are historical only.")));
    if(r.source==="simpler-grants" || r.source==="ukri"){
      add(node("p",t("公告开放不代表个人可申报。请核对机构、地区与提名条件。","An open call may be limited to organisations. Check geography and nomination requirements.")));
      if(r.evidence.applicant_restriction)add(node("strong",t("限受邀或指定申请人，请核对原文。","Restricted call. Check the invitation or applicant requirements.")));
    }
    if(r.source==="erasmus-mundus"){
      add(node("p",t("联合硕士项目。申请时间和奖学金名额由各项目公布。","Joint master’s programme. Check the consortium for dates and scholarship availability.")));
      if(r.evidence.guidance)add(link(t("通用学位条件","General degree requirements"),r.evidence.guidance.url));
    }
    if(r.program)add(node("p",r.program,"hint"));
    if(r.source==="ccfddl")add(node("p",t("会议日历线索，时区与多轮截稿须查官网。","Calendar lead. Confirm time zone and submission rounds with the conference.")));
    if(r.organizer||r.location)add(node("p",[r.organizer,r.location].filter(Boolean).join(" · "),"hint"));
    if(r.opens) add(node("p",t("开始","Opens")+" · "+r.opens));
    add(node("p",t("截止","Deadline")+" · "+(r.deadline||t("未给出","Unspecified"))),
        node("p",t("采集","Observed")+" · "+timestamp(r.observed)+" · "+t("复核到期","Recheck")+" · "+timestamp(r.expires),"hint"));
    if(r.evidence.eligibility&&!r.evidence.applicant_restriction)add(node("p",r.evidence.eligibility));
    const a=link(r.source==="ccfddl"?t("查看会议日历 ↗","Conference calendar ↗"):t("查看原始公告 ↗","View source ↗"),r.url,"primary");
    a.target="_blank";add(a);
    if(data.sources[r.source].origin==="horizon")
      add(link(t("完整公告与历史","Full notice and history"),"opportunity/"+r.id+"/"));
    if(r.series){
      const related=items.filter(x=>x.series===r.series && x.id!==r.id);
      if(related.length)add(node("h3",t("其他届次","Other editions")),...related.map(x=>button(x.edition+" · "+short(x.deadline),()=>details(x),"secondary")));
    }
    add(node("h3",t("资格与偏好","Eligibility and preferences")),node("p",t("已知条件逐项比对，未提及的条件保留未知。","Each condition is separate. Missing evidence remains unknown."),"hint"));
    for(const [k,{state,reason}] of Object.entries(check(r))){
      add(node("p",dims[k]+" · "+states[state]+(reason?" — "+reason:"")));
    }
    const proof=node("details");proof.append(node("summary",t("字段证据","Field evidence")),
      node("pre",JSON.stringify({evidence:r.evidence,alternatives:r.alternatives,conflicts:r.conflicts},null,2)));
    add(proof);
  }
  function matchText(r,words){
    const text=fold([r.title,r.kind,r.location,r.organizer,r.source,r.program,r.field,r.series,r.edition].join(" "));
    return words.every(word=>{
      const group=Object.entries(terms).find(([k,v])=>word===k||v.includes(word));
      return (group?[group[0],...group[1]]:[word]).some(w=>/^(?:[a-z]{1,3}|interns?|co-op)$/.test(w)?
        new RegExp("\\b"+w+"\\b").test(text):text.includes(w));
    });
  }
  function render(reset=true){
    if(!data)return;
    if(reset) limit=25;
    const words=fold($("q").value).split(/\s+/).filter(Boolean), now=Date.now(), cn=$("cn").checked;
    $("discover").setAttribute("aria-pressed",!savedOnly);
    $("saved").setAttribute("aria-pressed",savedOnly);
    $("timeline").hidden=!savedOnly;
    $("explain").hidden=!cn && layer!=="radar";
    $("explain").textContent=cn?t("按中国国籍和本科学历预筛，保留资格未知项。近期视图优先列出非机构资助类机会。","CN undergraduate preset. Unknowns retained. Public and research funding follow other recent opportunities."):
      t("来源未明确开放、证据已过期或仍需核对。","These leads need confirmation. A listed deadline does not establish availability.");
    const pool=items.filter(r=>(!savedOnly||saved.includes(r.id))&&(!$("source").value||r.source===$("source").value)
      &&(!$("kind").value||r.kind===$("kind").value)&&matchText(r,words)
      &&(!cn||!Object.values(check(r)).some(x=>x.state==="mismatch")));
    pool.forEach(r=>r.current=classify(r,now));
    const byLayer=k=>pool.filter(r=>k==="active"?r.current!=="archive":r.current===k);
    $("scope").replaceChildren(...Object.entries(layers).map(([k,title])=>{
      const b=button(title,()=>{layer=k;render();});b.append(node("small",byLayer(k).length));
      b.dataset.layer=k;b.setAttribute("aria-pressed",k===layer);return b;
    }));
    filtered=byLayer(layer);
    const sort=$("sort").value;
    filtered.sort((a,b)=>sort==="title"?a.title.localeCompare(b.title):sort==="updated"?Date.parse(b.updated)-Date.parse(a.updated):
      (cn&&layer==="active"?Number(["grant","research funding"].includes(a.kind))-Number(["grant","research funding"].includes(b.kind)):0)||
      (layer==="active"?Number(b.current==="verified")-Number(a.current==="verified"):0)||
      (bound(a.deadline,false)||Infinity)-(bound(b.deadline,false)||Infinity)||a.title.localeCompare(b.title));
    $("count").textContent=filtered.length?filtered.length+t(" 条结果 · 时间按来源标注"," results · dates as published"):t("没有匹配项，试试重置筛选或切换分区。","No matches. Reset filters or switch sections.");
    $("rows").replaceChildren();
    for(const r of filtered.slice(0,limit)){
      const entry=node("article",null,"entry"), date=node("time",r.deadline?short(r.deadline):t("未列截止","No deadline"));
      if(r.deadline)date.append(node("small",r.deadline.length>10?r.deadline.slice(11,16)+" "+r.deadline.slice(19):t("仅日期","Date only")));
      const div=node("div"),title=node("h3");title.append(button(r.title,()=>details(r)));
      div.append(title,node("p",[r.evidence.applicant_restriction?t("限制申请","Restricted"):"",labels[r.kind]||r.kind,r.source==="simpler-grants"?r.program:"",r.organizer||r.source,r.location].filter(Boolean).join(" · "),"meta"));
      const mark=button("",()=>{saved=saved.includes(r.id)?saved.filter(k=>k!==r.id):[...saved,r.id];write("saved",saved);render(false);},"mark");
      mark.setAttribute("aria-pressed",saved.includes(r.id));mark.setAttribute("aria-label",t("收藏 ","Save ")+r.title);
      mark.append($("bookmark").content.cloneNode(true));
      entry.append(date,div,node("span",layers[r.current],"tag "+r.current),mark);
      $("rows").append(entry);
    }
    $("more").hidden=limit>=filtered.length;
  }
  function preferences(){
    panel(t("本地个人资料","Local profile"));
    add(node("p",t("自愿填写，仅保存在此浏览器。","Optional. Stored in this browser only."),"hint"));
    const fields={};
    for(const [k,label] of Object.entries(dims)){
      const choices=({degree:["bachelor","master","phd"],fee:["free","paid"],funding:["funded","unfunded"]})[k];
      const input=node(choices?"select":"input"),wrap=node("label",label);
      if(choices)for(const v of ["",...choices]) input.add(new Option(zh?({"":"未填写",bachelor:"本科",master:"硕士",phd:"博士",free:"免费",paid:"付费",funded:"有资助",unfunded:"无资助"})[v]:v||"Unspecified",v));
      if(k==="age"){input.type="number";input.min=0;input.max=120;}
      input.maxLength=64;input.id="profile-"+k;input.value=profile[k]??"";fields[k]=input;
      wrap.append(input);add(wrap);
    }
    add(button(t("保存资料","Save profile"),()=>{
      if(!fields.age.reportValidity())return;
      profile=Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value.trim()]).filter(([,v])=>v));
      if(profile.age)profile.age=Number(profile.age);
      write("profile",profile);$("panel").close();render();
    },"primary"),button(t("删除本地资料","Delete local profile"),()=>{profile={};write("profile",profile);$("panel").close();render();},"secondary"));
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
    const describe=(r,when="",label="")=>{
      const layerName=layers[classify(r,now)];
      const b=button(r.title,()=>details(r),"secondary");
      add(node("p",[when,label,layerName].filter(Boolean).join(" · "),"hint"),b);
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
        add(node("p",t("变更集暂不可用或版本不一致，请刷新。","Change set unavailable or version changed. Refresh this page.")));
        return;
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
  function manage(){
    panel(t("保存的搜索","Saved searches"));
    if(!searches.length)add(node("p",t("先选择筛选条件，再点保存搜索。","Choose filters and save your first search.")));
    searches.forEach((s,i)=>{
      const line=node("div",null,"bar");
      line.append(button([s.q,s.kind,s.source,layers[s.layer],s.cn?"CN":""].filter(Boolean).join(" · "),()=>{
        for(const k of ["q","source","kind","sort"])$(k).value=s[k];
        $("cn").checked=s.cn;layer=s.layer;savedOnly=s.savedOnly;$("panel").close();render();
      },"secondary"),button(t("移除","Remove"),()=>{searches.splice(i,1);write("searches",searches);manage();}));
      add(line);
    });
    add(node("h3",t("导出当前筛选结果","Export filtered results")),
        node("p",t("本地快照不会自动更新。日历只导出已确认开放且列明截止日期的项目。","Local snapshots do not refresh. Calendars include verified openings with a known deadline only."),"hint"));
    for(const [type,label] of [["xml","RSS"],["ics","ICS"],["json","JSON"]])add(button(label,()=>download(type),"secondary"));
    add(button(t("导出筛选结果的最新变更","Export changes for these results"),()=>download("changes"),"secondary"),
      link(t("完整变更集","Full change set"),"api/v1/changes.json"));
  }
  function reset(){for(const k of ["q","kind","source"])$(k).value="";$("sort").value="deadline";$("cn").checked=false;layer="active";render();}
  document.documentElement.lang=zh?"zh-CN":"en";
  document.title="OPin · "+t("开放机会索引","Open Opportunity Index");
  if(!zh){document.querySelectorAll("[data-en]").forEach(el=>el.textContent=el.dataset.en);
    $("q").placeholder="Search topics, places, organisations";$("lang").textContent="中文";}
  $("lang").onclick=()=>{write("zh",!zh);location.reload();};
  $("close").onclick=()=>$("panel").close();
  $("pref").onclick=preferences;
  $("timeline").onclick=timeline;
  $("manage").onclick=manage;
  $("info").onclick=()=>{
    panel(t("关于 OPin","About OPin"));
    add(node("p",t("仅在主办方明确声明开放且核验未过期时标记确认开放。个人资格仍以主办方为准。","Verified requires a current, explicit opening. Check your eligibility with the organiser.")),
      link(t("收录方法与原始数据","Method and original dataset"),"method.html"),
      link(t("网页变更历史","Web history"),"https://github.com/styayur/OPin/commits/main/docs/index.html"),
      link(t("发行记录","Releases"),"https://github.com/styayur/OPin/releases"),
      link(t("软件许可","Software licence"),"https://github.com/styayur/OPin/blob/main/LICENSE"),
      link(t("公告权利说明","Notice rights"),"https://github.com/styayur/OPin/blob/main/README.md#licence"),
      node("p",t("公告按各发布者条款使用。公开数据未统一授权。","Publisher terms apply to notices. No blanket data licence is granted."),"hint"),
      link("RSS · "+layers.verified,"api/v1/feed.xml"),link("ICS · "+layers.verified,"api/v1/calendar.ics"),
      link("OpenAPI","api/v1/openapi.json"),link("GitHub · CLI · MCP","https://github.com/styayur/OPin/blob/main/DISCOVERY.md"),
      ...((data?.attribution||[]).map(s=>node("p",s,"hint"))));
  };
  $("saved").onclick=()=>{savedOnly=true;reset();};
  $("discover").onclick=()=>{savedOnly=false;reset();};
  $("remember").onclick=()=>{
    const s={layer,savedOnly,cn:$("cn").checked};
    for(const k of ["q","source","kind","sort"])s[k]=$(k).value;
    searches=[s,...searches.filter(value=>JSON.stringify(value)!==JSON.stringify(s))].slice(0,50);
    write("searches",searches);manage();
  };
  $("reset").onclick=reset;
  $("more").onclick=()=>{limit+=25;render(false);};
  for(const id of ["q","kind","source","sort","cn"])$(id).oninput=()=>render();
  async function load(name){
    const r=await fetch("api/v1/"+name+".json");if(!r.ok)throw Error();return r.json();
  }
  Promise.all([load("index"),load("terms")]).then(([snapshot,dict])=>{
    data=snapshot;terms=dict;items=data.items;
    for(const k of ["kind","source"]){
      $(k).add(new Option(k==="kind"?t("全部类别","All topics"):t("全部来源","All sources"),""));
      [...new Set(items.map(r=>r[k]))].sort().forEach(v=>$(k).add(new Option(labels[v]||v,v)));
    }
    $("asof").textContent=t("快照 ","Snapshot ")+short(data.generated)+" UTC";
    render();setInterval(()=>render(false),60000);
    document.addEventListener("visibilitychange",()=>render(false));
  }).catch(()=>{$("count").textContent=t("数据暂时无法载入，请使用下方经典索引。","Unable to load data. Use the classic index below.");});
})();
