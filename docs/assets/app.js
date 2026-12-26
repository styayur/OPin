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
      button.textContent=tr(on?(saved.get(id)===state?"★ Saved":"★ Updated"):"☆ Save");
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
      const caption=badge?.textContent || (key==="status"?filterName(v||"any"):tr(v||"any"));
      el.add(new Option(caption,v,v===initial,v===initial));
    }
    if(values.includes(params.get(key))) el.value=params.get(key);
    if(!primary&&el.value) $("advanced").open=true;
    wrap.append(tr(label),el); $(primary?"mainbar":"more").append(wrap); controls.push(el);
  }
  select("category","Category",["",...unique("category")],true);
  select("status","Search scope",["","active","open","rolling","upcoming","unknown","closed","cancelled","archived"],true,form.dataset.home==="1"?"active":"");
  select("basis","Evidence",["",...unique("basis")],true);
  select("sort","Sort",["deadline","title","source"],true,"deadline");
  select("source","Source",["",...unique("source")]);
  select("deadline","Days left",["","7","30","90","unknown"]);
  select("student","Students only",["","yes","no","unknown"]);
  select("entry","Participation",["","individual","team","unknown"]);
  select("fee","Fee",["","free","paid","unknown","not_applicable"]);
  select("format","Format",["","online","offline","hybrid","unknown"]);
  select("region","Region",["",...unique("region")]);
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
    for(const c of [...cards].sort((a,b)=>value(a).localeCompare(value(b)))) {
      const d=c.dataset, dated=["deadline_only","scheduled","declared_open","upcoming"].includes(d.basis);
      const days=dated?(Date.parse(d.deadline)-midnight)/86400000:NaN;
      c.querySelector(".remaining").textContent=days>=0?days+tr(" days left"):"";
      c.hidden=(only&&!saved.has(c.querySelector(".save").dataset.id)) ||
        !d.text.includes($("q").value.trim().toLowerCase()) || !controls.every(el=>{
          const k=el.id,v=el.value;
          if(!v||k==="sort") return true;
          if(k==="status"&&v==="active") return ["open","rolling","upcoming"].includes(d.status);
          if(k==="deadline") return v==="unknown"?!d.deadline:days>=0&&days<=Number(v);
          return d[k].split(" ").includes(v);
        });
      if(!c.hidden) count++;
      $("results").append(c);
    }
    $("visible").textContent=count; $("empty").hidden=!!count;
  }
  form.onsubmit=e=>e.preventDefault();
  form.oninput=apply;
  form.onreset=()=>{only=false;setTimeout(apply)};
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
