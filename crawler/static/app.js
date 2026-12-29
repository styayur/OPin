(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const root = document.documentElement;
  const read = key => {try {return localStorage.getItem("opin."+key)} catch {return null}};
  function write(key,value) {
    try {localStorage.setItem("opin."+key,value)}
    catch { $("storage").hidden=false }
  }
  const storage=document.createElement("p");
  storage.id="storage"; storage.hidden=true; storage.className="warn";
  document.querySelector("header").after(storage);
  const zh=(new URLSearchParams(location.search).get("lang")||read("lang") || navigator.language).startsWith("zh");
  root.lang=zh?"zh-CN":"en";
  const info=document.querySelector('nav a[href$="method.html"]');
  if(info && zh) { info.title="信息与核验说明"; info.setAttribute("aria-label",info.title) }
  const tr=s=>zh && Object.hasOwn(OPIN_ZH,s)?OPIN_ZH[s]:s;
  function markExpired() {
    const now=Date.now();
    for(const check of document.querySelectorAll(".hint[data-recheck]")) {
      if(Date.parse(check.dataset.recheck)>now) continue;
      check.classList.replace("hint","warn");
      check.querySelector("span").textContent=tr("Needs confirmation");
    }
  }
  markExpired();
  document.addEventListener("visibilitychange",markExpired);
  setInterval(markExpired,60000);
  const filterLabels={
    active:"Calls to check",open:"Potential openings",rolling:"Rolling notices",
    upcoming:"Scheduled to open",verified_open:"Open declaration within interval",
    open_or_upcoming:"Calls to check"
  };
  const filterName=value=>tr(Object.hasOwn(filterLabels,value)?filterLabels[value]:value);
  storage.textContent=tr("Storage unavailable. Changes last for this page only.");
  $("lang").textContent=zh?"English":"简体中文";
  $("lang").onclick=()=>{
    const next=zh?"en":"zh";
    write("lang",next);
    const url=new URL(location.href);
    if(storage.hidden) url.searchParams.set("lang",next); else url.searchParams.delete("lang");
    location.assign(url);
  };
  root.dataset.theme=$("theme").value=read("theme")||"light";
  $("theme").onchange=e=>{root.dataset.theme=e.target.value;write("theme",e.target.value)};
  if(zh) {
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      const node=walker.currentNode, s=node.data.trim();
      if(!s || node.parentElement.closest("h3, article.detail h1, article.detail details td, script")) continue;
      let out=tr(s);
      for(const prefix of ["Registration closes","Submissions close","Category:","Source:"])
        if(s.startsWith(prefix+" ")) out=tr(prefix)+" "+tr(s.slice(prefix.length+1));
      if(node.parentElement.tagName==="TH") out=({organizers:"主办方",eligibility:"参与资格",published_at:"公告日期"})[s]||tr(s);
      out=out.replace("(month only)","（仅精确到月）").replace("(year only)","（仅精确到年）");
      node.data=node.data.replace(s,out);
    }
  }
  if($("metrics")) fetch("data/status.json").then(r=>r.json()).then(d=>{
    for(const [key,val] of Object.entries({...d.counts, ...Object.fromEntries(
      ["last_live_at","last_replay_at","status","published_at"].map(k=>[k,d.last_run[k]])),generated_at:d.generated_at})){
      if(key==="change_since_prior") {
        const line=document.createElement("p");
        line.textContent=tr("Change since previous build")+" · "+Object.entries(val).filter(([,n])=>n!==0).map(([k,n])=>filterName(k)+" "+(n>0?"+":"")+n).join(" / ");
        if(Object.values(val).some(n=>n!==0)) $("metrics").append(line);
        continue;
      }
      const p=document.createElement("p");
      p.textContent=filterName(key)+" · "+(val??"—"); $("metrics").append(p);
    }
  }).catch(()=>{$("metrics").textContent=tr("Open Status JSON")});
  const sourceNames = {mlh:"Major League Hacking", amgen:"Amgen Scholars", "bjp-astro":zh?"北京天文馆":"Beijing Planetarium",
    cie:zh?"中国电子学会":"Chinese Institute of Electronics", chinawriter:zh?"中国作家网":"China Writers",
    "pku-iie":zh?"北京大学":"Peking University", gsoc:"Google Summer of Code", drivendata:"DrivenData",
    datafountain:"DataFountain", cern:"CERN", esa:"ESA", doe:"U.S. Department of Energy"};
  const readable=s=>sourceNames[s]||tr(s).replaceAll("_"," ");
  for(const el of document.querySelectorAll(".sub a[href*='source/'],.chip,.detail details th,#content .list a,section tbody td:first-child")) {
    if(!el.children.length)el.textContent=readable(el.textContent);
  }
  for(const el of document.querySelectorAll(".crumbs,main>section>h1")) {
    const tail=el.lastChild;
    if(tail?.nodeType!==Node.TEXT_NODE)continue;
    tail.data=tail.data.replace(/([a-z_-]+)$/i,word=>readable(word));
  }
  const form=document.querySelector(".filters");
  const params=new URLSearchParams(location.search);
  const cards=Array.from(document.querySelectorAll(".card"));
  let saved=new Map(), only=params.get("saved")==="1";
  function parse(raw) {
    const rows=JSON.parse(raw);
    if(!Array.isArray(rows)||rows.length>2000||!rows.every(row=>Array.isArray(row)&&row.length===2&&
      typeof row[0]==="string"&&/^[a-z0-9._-]{6,72}$/.test(row[0])&&typeof row[1]==="string"&&row[1].length<=60)) throw Error();
    return new Map(rows);
  }
  try {saved=parse(read("saved")||"[]")}catch {storage.hidden=false}
  function update() {
    for(const button of document.querySelectorAll(".save")) {
      const {id,state}=button.dataset, on=saved.has(id);
      button.textContent=zh && on && saved.get(id)===state?"已收藏":tr(on?(saved.get(id)===state?"Saved":"Updated"):"Save");
      button.setAttribute("aria-pressed",String(on));
      button.onclick=()=>{
        if(on) saved.delete(id); else saved.set(id,state);
        write("saved",JSON.stringify([...saved])); update(); if(form) apply();
      };
    }
  }
  update();
  if(!form) return;
  form.innerHTML='<div class="tools" id="mainbar"><label class="search"><span></span><input id="q" type="search"></label></div>'+
    '<details id="advanced"><summary></summary><div class="tools" id="more"></div></details>'+
    '<div class="tools actions"><button type="button" id="saved"></button><button type="button" id="grid"></button><button type="reset" id="reset"></button>'+
    '<details><summary></summary><button type="button" id="download"></button><label><span></span><input type="file" id="upload" accept=".json"></label></details></div><output id="message"></output>';
  const text=(selector,value)=>form.querySelector(selector).textContent=tr(value);
  text(".search span","Search");text("#advanced summary","More filters");text("#saved","Saved");text("#grid","Grid");text("#reset","Reset");
  text(".actions summary","Manage saves");text("#download","Export");text(".actions span","Import");
  $("q").value=params.get("q")||"";
  const unique=k=>[...new Set(cards.flatMap(c=>c.dataset[k].split(" ")))].sort();
  const controls=[];
  function select(key,label,values,primary=false,initial="") {
    const el=document.createElement("select"), wrap=document.createElement("label");
    el.id=key;
    for(const v of values) {
      const badge=key==="basis"&&v?cards.find(c=>c.dataset.basis===v)?.querySelector(".badge"):null;
      const caption=badge?.textContent || (key==="status"?filterName(v||"any"):readable(v||"any"));
      el.add(new Option(caption,v,v===initial,v===initial));
    }
    if(values.includes(params.get(key))) el.value=params.get(key);
    if(!primary&&el.value) $("advanced").open=true;
    wrap.append(tr(label),el); $(primary?"mainbar":"more").append(wrap); controls.push(el);
  }
  select("category","Category",["",...unique("category")],true);
  select("status","Search scope",["","active","open","rolling","upcoming","unknown","closed","cancelled","archived"],true,form.dataset.home==="1"?"active":"");
  select("basis","Evidence",["",...unique("basis")],true);
  select("sort","Sort",["deadline","newest","match","title","source"],true,"deadline");
  select("source","Source",["",...unique("source")]);
  select("deadline","Days left",["","7","30","90","unknown"]);
  select("student","Students only",["","yes","no","unknown"]);
  select("entry","Participation",["","individual","team","unknown"]);
  select("fee","Fee",["","free","paid","unknown","not_applicable"]);
  select("format","Format",["","online","offline","hybrid","unknown"]);
  select("region","Region",["",...unique("region")]);
  const local=(en,cn)=>zh?cn:en;
  const profile=document.createElement("details");
  profile.id="compass";
  profile.innerHTML='<summary></summary><p class="sub"></p><div class="tools"></div><div class="tools actions"><button type="button" id="remember"></button><button type="button" id="restore"></button><button type="button" id="exportProfile"></button><label><span></span><input type="file" accept=".json" id="importProfile"></label><button type="button" id="forget"></button></div><output role="status"></output>';
  form.after(profile);
  profile.querySelector("summary").textContent=local("My eligibility & saved search","我的申请条件与已存搜索");
  profile.querySelector("p").textContent=local("Optional. Answer only what you know. Answers stay in this browser. Check the official notice before applying.","自愿填写，仅保存在本浏览器。只回答你确定的条件。匹配仅供参考，最终资格以官方认定为准。");
  const message=profile.querySelector("output");
  const interest=document.createElement("input");
  interest.maxLength=80;interest.type="search";interest.id="interest";
  const fieldLabel=document.createElement("label");
  fieldLabel.append(local("Field or research interest (text filter)","专业或研究兴趣（按关键词筛选）"),interest);
  profile.querySelector(".tools").before(fieldLabel);
  const answers=new Map();
  const evidence=new Map();
  const values=["","yes","no"];
  const words=[local("Unsure","不确定"),local("Yes","是"),local("No","否")];
  const labels={MATCHED:local("Meets stated conditions","符合已列条件"),INDETERMINATE:local("More information needed","条件待确认"),NOT_MATCHED:local("Requirement unmet","有条件未满足")};
  const questions={
    "full-time throughout":"全程全日制在读",
    "good English":"英语良好",
    "good French":"法语良好",
    "CERN member or associate member":"具有 CERN 成员国或准成员国国籍",
    "PK, LT, LV, CY, HR, TR":"具有以下国家之一的国籍（巴基斯坦、立陶宛、拉脱维亚、塞浦路斯、克罗地亚、土耳其）",
    "at least 18 months at selection":"选拔时已完成至少 18 个月相关专业学习",
    "at least six semesters before summer":"暑期开始前完成至少六学期相关全日制学习",
    "bachelor or master, excluding PhD":"本科或硕士在读，非博士生",
    "exclude PhD students and holders":"既非博士在读也未获博士学位",
    "technical or administrative diploma, bachelor or master":"攻读技术或行政文凭、本科或硕士学位",
    "no previous summer programme and at most three months of other CERN work":"未参加过 CERN 暑期学生项目，其他身份在 CERN 工作不超过三个月",
    "Mechanical Engineering or a related field":"机械工程或相关专业",
    "IT, Computer Science or related field":"信息技术、计算机科学或相关专业",
    "computer science, IT, or a related field":"计算机科学、信息技术或相关专业",
    "a technical or engineering field":"技术或工程专业",
    "Physics, Engineering, Computer Science or a related field":"物理、工程、计算机科学或相关专业",
    "Computer Science, Mathematics, Robotics, Engineering, or a related field":"计算机科学、数学、机器人、工程或相关专业",
    "Administration, Communication, Finance, Human Resources, Law, Logistics, Procurement, or a related field":"行政、传播、金融、人力资源、法律、物流、采购或相关专业"
  };
  const wording=q=>zh&&Object.hasOwn(questions,q)?questions[q]:q;
  function ask(rule){
    if(rule.children?.length){rule.children.forEach(ask);return}
    if(rule.dimension==="cycle"||rule.meaning!=="restricted"||answers.has(rule.value))return;
    const field=document.createElement("select"), label=document.createElement("label");
    values.forEach((v,i)=>field.add(new Option(words[i],v)));
    label.append(wording(rule.value),field);
    profile.querySelector(".tools").append(label);
    answers.set(rule.value,field);
  }
  for(const value of Object.keys(questions))ask({value,meaning:'restricted'});
  for(const c of cards){
    const fact=JSON.parse(c.dataset.rule);
    if(fact){ask(fact.rule);evidence.set(c,fact)}
  }
  // 1 = supported, -1 = contradicted, 0 = not enough evidence.
  function evaluate(rule,answer){
    if(rule.children?.length){
      const terms=rule.children.map(x=>evaluate(x,answer));
      if(rule.op==="except")return Math.min(terms[0],-terms[1]);
      if(rule.op==="any")return Math.max(...terms);
      return rule.op==="all"?Math.min(...terms):0;
    }
    if(rule.dimension==="cycle"||rule.meaning==="unrestricted")return 1;
    if(rule.meaning!=="restricted")return 0;
    const a=answer(rule.value);
    return a==="yes"?1:a==="no"?-1:0;
  }
  const selected=()=>Object.fromEntries([...answers].filter(([,f])=>f.value).map(([q,f])=>[q,f.value]));
  function loadProfile(data){
    if(!data||data.version!==1||!data.answers||Array.isArray(data.answers)||typeof data.answers!=="object"||
       !Object.entries(data.answers).every(([q,v])=>answers.has(q)&&values.includes(v)))throw Error();
    if(data.interest!==undefined&&(typeof data.interest!=="string"||data.interest.length>80))throw Error();
    interest.value=data.interest||"";
    for(const [q,field] of answers)field.value=Object.hasOwn(data.answers,q)?data.answers[q]:"";
  }
  const serialize=()=>JSON.stringify({version:1,answers:selected(),interest:interest.value});
  try{if(read("profile"))loadProfile(JSON.parse(read("profile")))}catch{message.textContent=tr("Invalid file")}
  function classify(card,now,enabled){
    const fact=evidence.get(card);
    let node=card.querySelector(".match");
    if(!node){
      node=document.createElement("p");node.className="sub match";
      card.querySelector(".bottom").before(node);
    }
    node.hidden=!enabled;
    if(!enabled)return 0;
    const reasons=[];
    const active=fact&&Date.parse(fact.verified)<=now&&now<Date.parse(fact.expires)&&now<Date.parse(fact.until);
    const score=active?evaluate(fact.rule,q=>{
      const v=answers.get(q)?.value;
      if(v)reasons.push(wording(q)+" · "+words[values.indexOf(v)]);
      return v;
    }):0;
    const result=score===1?"MATCHED":score===-1?"NOT_MATCHED":"INDETERMINATE";
    const link=document.createElement("a");
    link.href=card.querySelector("a[rel~=external]").href;
    link.textContent=local("Official criteria","官方条件");
    const explanation=!fact?local("No reviewed rules","尚无已复核的结构化条件"):
      !active?local("Evidence needs review","证据已过期或需复查"):
      (reasons.join(" / ")+(score===0?local(" · Some requirements are unknown"," · 仍有条件未知"):""));
    node.replaceChildren(labels[result]+" · "+explanation+" · ",link);
    node.dataset.result=result;
    return score;
  }
  const verified=document.createElement("label");
  verified.innerHTML='<input type="checkbox" id="verifiedOnly">';
  verified.append(local("Verified open only","仅看已核实开放"));
  $("more").append(verified);
  $("remember").textContent=local("Save search","保存搜索");
  $("restore").textContent=local("Load search","载入搜索");
  $("exportProfile").textContent=local("Export profile","导出资料");
  $("forget").textContent=local("Delete profile & search","删除资料和搜索");
  profile.querySelector("label span").textContent=local("Import profile","导入资料");
  $("remember").onclick=()=>{
    write("search",JSON.stringify({filters:Object.fromEntries([...controls,$("q")].map(el=>[el.id,el.value])),verified:$("verifiedOnly").checked}));
    message.textContent=storage.hidden?local("Search saved","搜索已保存"):storage.textContent;
  };
  $("restore").onclick=()=>{
    try{
      const data=JSON.parse(read("search"));
      for(const el of [...controls,$("q")])if(typeof data.filters[el.id]==="string")el.value=data.filters[el.id];
      $("verifiedOnly").checked=data.verified===true;
      only=false;apply();
    }catch{message.textContent=local("No saved search","暂无已存搜索")}
  };
  profile.oninput=e=>{if(e.target.tagName==="SELECT"||e.target===interest){write("profile",serialize());apply()}};
  $("exportProfile").onclick=()=>{
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([serialize()],{type:"application/json"}));
    link.download="opin-profile.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  };
  $("importProfile").onchange=async e=>{
    try{
      const f=e.target.files[0];if(f.size>30000)throw Error();
      loadProfile(JSON.parse(await f.text()));write("profile",serialize());apply();
      message.textContent=tr("Imported");
    }catch{message.textContent=tr("Invalid file")}
    e.target.value="";
  };
  $("forget").onclick=()=>{
    loadProfile({version:1,answers:{}});
    try{
      localStorage.removeItem("opin.profile");localStorage.removeItem("opin.search");
      message.textContent=local("Deleted","已删除");
    }catch{storage.hidden=false;message.textContent=storage.textContent}
    apply();
  };
  const removed=document.createElement("div");
  form.after(removed);
  const known=new Set(cards.map(c=>c.querySelector(".save").dataset.id));
  if(only&&!params.has("status")) $("status").value="";
  function apply() {
    removed.replaceChildren();
    if(only&&form.dataset.home==="1") for(const id of saved.keys()) {
      if(known.has(id)) continue;
      const line=document.createElement("p"), forget=document.createElement("button");
      line.textContent=id+(zh?" 已不在当前索引 ":" No longer indexed ");
      forget.textContent=zh?"移除收藏":"Remove save";
      forget.onclick=()=>{saved.delete(id);write("saved",JSON.stringify([...saved]));apply()};
      line.append(forget);removed.append(line);
    }
    const url=new URL(location.href), query=url.searchParams;
    for(const el of [...controls,$("q")]) {
      if(el.value || el.id==="status") query.set(el.id,el.value);
      else query.delete(el.id);
    }
    if(only) query.set("saved","1"); else query.delete("saved");
    if(location.protocol!=="file:" && location.href!==url.href) history.replaceState(null,"",url);
    $("saved").setAttribute("aria-pressed",String(only));
    const key=$("sort").value;
    const value=c=>key==="title"?c.querySelector("h3").textContent:c.dataset[key]||"9999";
    const now=new Date(), midnight=Date.UTC(now.getFullYear(),now.getMonth(),now.getDate());
    let count=0;
    const enabled=Object.keys(selected()).length>0;
    const scores=new Map(cards.map(c=>[c,classify(c,now.getTime(),enabled)]));
    function compare(a,b){
      if(key==="newest")return (Date.parse(b.dataset.newest)||0)-(Date.parse(a.dataset.newest)||0);
      if(key==="match")return scores.get(b)-scores.get(a)||(a.dataset.deadline||"9999").localeCompare(b.dataset.deadline||"9999");
      return value(a).localeCompare(value(b));
    }
    for(const c of [...cards].sort(compare)) {
      const d=c.dataset, dated=["deadline_only","scheduled","declared_open","upcoming"].includes(d.basis);
      const days=dated?(Date.parse(d.deadline)-midnight)/86400000:NaN;
      c.querySelector(".remaining").textContent=days>=0?days+tr(" days left"):"";
      const confirmed=d.confirmed==="1" && now<Date.parse(d.due) && (!d.cutoff||now<Date.parse(d.cutoff)) &&
        (!d.deadline||d.cutoff||d.deadline>now.toISOString().slice(0,10));
      c.hidden=($("verifiedOnly").checked&&!confirmed)||(only&&!saved.has(c.querySelector(".save").dataset.id)) ||
        !d.text.includes(interest.value.trim().toLowerCase()) || !d.text.includes($("q").value.trim().toLowerCase()) || !controls.every(el=>{
          const k=el.id,v=el.value;
          if(!v||k==="sort") return true;
          if(k==="status"&&v==="active") return ["open","rolling","upcoming"].includes(d.status);
          if(k==="deadline") return v==="unknown"?!d.deadline:days>=0&&days<=Number(v);
          return d[k].split(" ").includes(v);
        });
      if(!c.hidden) count++;
      $("results").append(c);
    }
    profile.querySelector("summary").textContent=local("My eligibility & saved search","我的申请条件与已存搜索")+(interest.value.trim()?local(" · interest filter on"," · 已筛选兴趣"):"");
    $("visible").textContent=count; $("empty").hidden=!!count;
  }
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)apply()});
  setInterval(apply,60000);
  form.onsubmit=e=>e.preventDefault();
  let composing=false;
  form.addEventListener("compositionstart",()=>{composing=true});
  form.addEventListener("compositionend",()=>{composing=false;apply()});
  form.oninput=e=>{if(!composing && !e.isComposing)apply()};
  form.onreset=()=>{only=false;interest.value="";write("profile",serialize());setTimeout(apply)};
  $("saved").onclick=()=>{only=!only;if(only)$("status").value="";apply()};
  $("grid").onclick=()=>$("grid").setAttribute("aria-pressed",String($("results").classList.toggle("grid")));
  $("download").onclick=()=>{
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([JSON.stringify([...saved])],{type:"application/json"}));
    a.download="opin.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  };
  $("upload").onchange=async e=>{
    try {
      const f=e.target.files[0];if(f.size>300000)throw Error();
      const merged=new Map([...saved,...parse(await f.text())]);
      if(merged.size>2000)throw Error();
      saved=merged;write("saved",JSON.stringify([...saved]));update();apply();$("message").textContent=tr("Imported");
    } catch {$("message").textContent=tr("Invalid file")}
  };
  apply();
})();
