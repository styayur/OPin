/* Cognition v1. No network, storage, dynamic code or generated admissions claims. */
(() => {
  "use strict";
  const T = "TRUE", F = "FALSE", U = "UNKNOWN", C = "CONFLICT", N = "NOT_APPLICABLE";
  const fold = value => String(value).normalize("NFKC").toLowerCase().replaceAll("ß","ss")
    .trim().replace(/\s+/gu," ");
  const order = (op, states) => {
    if (op === "not") return states[0] === T ? F : states[0] === F ? T : states[0];
    if (op === "if") return states[0] === T ? states[1] : states[0] === F ? N : states[0];
    const either = op === "any" || op === "waiver";
    return (either ? [T,C,U,F] : [F,C,U,T]).find(s => states.includes(s)) || N;
  };
  const validDate = d => typeof d === "string" && /^\d{4}-\d\d-\d\d$/.test(d)
    && Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0,10) === d;
  // Many rows share an observation clock. Bound the cache and keep profile answers out of it.
  const stamps = new Map();
  function instant(value) {
    let result = stamps.get(value);
    if (result === undefined) {
      if (stamps.size >= 2048) stamps.clear();
      result = Date.parse(value);
      stamps.set(value,result);
    }
    return result;
  }
  function current(rule, now) {
    return (!rule.observed || instant(rule.observed)<=now) && (!rule.expires || now<instant(rule.expires));
  }
  function leaf(row, rule, input, now) {
    if (row.conflicts?.length || rule.conflict) return [C,"conflict"];
    if (row.status === "unavailable") return [U,"unavailable"];
    if (!rule.evidence?.trim()) return [U,"missing_evidence"];
    if (!(instant(row.observed) <= now && now < instant(row.expires)) || !current(rule,now)) return [U,"expired"];
    if (rule.op === "unknown") return [U,"extraction_failed"];
    if (rule.op === "unrestricted") return [T,"unrestricted"];
    let value = input;
    if (value == null || String(value).trim() === "") return [U,"no_profile"];
    if (rule.as_of) {
      if (!validDate(value) || !validDate(rule.as_of) || value > rule.as_of) return [U,"no_profile"];
      value = Number(rule.as_of.slice(0,4)) - Number(value.slice(0,4))
        - Number(rule.as_of.slice(5) < value.slice(5));
    }
    let ok;
    if (rule.op === "range" && (rule.min != null || rule.max != null)) {
      if (typeof (rule.min ?? rule.max) === "string") {
        if (!validDate(value)) return [U,"no_profile"];
      } else {
        if (!Number.isFinite(Number(value)) || typeof value === "boolean") return [U,"no_profile"];
        value = Number(value);
      }
      ok = (rule.min == null || value >= rule.min) && (rule.max == null || value <= rule.max);
    } else if (rule.op === "in" && rule.values?.length) {
      const fields = ["language","nationality","discipline"];
      const provided = fields.includes(rule.field) ? String(value).split(",") : [value];
      const accepted = rule.values.map(fold);
      ok = provided.some(x=>accepted.includes(fold(x)));
    } else return [U,"extraction_failed"];
    return ok ? [T,"match"] : [F,"mismatch"];
  }

  function evaluate(row, semantic, profile = {}, now = Date.now()) {
    if (!semantic?.required && !semantic?.preferences?.length && !row.conflicts?.length) {
      return {overall:"unknown",trace:[],missing:[],review:["not_stated"],url:row.url};
    }
    const trace = [];
    function visit(rule, path, role = "required", depth = 0) {
      if (!rule || depth > 16) return [U,[],["extraction_failed"]];
      if (!rule.args?.length) {
        const field = rule.as_of ? "birth_date" : rule.field;
        const value = profile?.[field] === "" ? null : profile?.[field] ?? null;
        const [state,reason] = leaf(row, rule, value, now);
        trace.push({field:rule.field,state,reason,evidence:rule.evidence || "",input_field:field,
          provided:value != null,role,path,locator:path+".evidence"});
        return [state, reason === "no_profile" ? [field] : [],
          [U,C].includes(state) ? [rule.field] : [], state===T];
      }
      if (!["not","if","all","any","waiver"].includes(rule.op)
        || rule.args.length > 32 || (({not:1,if:2,waiver:2})[rule.op] || rule.args.length) !== rule.args.length)
        return [U,[],["extraction_failed"]];
      const states = [], gaps = [], checks = [];
      let satisfied = false;
      for (const [i,child] of rule.args.entries()) {
        let label = ({not:"exclusion",any:"alternative"})[rule.op] || role;
        if (rule.op === "waiver") label = i ? "waiver" : "alternative";
        if (role === "condition" || rule.op === "if" && !i) label = "condition";
        if (rule.op === "if" && i && states[0] !== T) {
          states.push(N);
          continue;
        }
        const [state,gap,check,passed] = visit(child,path+".args."+i,label,depth+1);
        // A true guard or a discarded alternative proves nothing. Keep progress
        // inside a viable but incomplete route (OCB v1 graduation window).
        if (passed && (rule.op==="all" || rule.op==="if" && i===1 ||
          ["any","waiver"].includes(rule.op) && state===U)) satisfied = true;
        states.push(state);
        gaps.push(...gap);
        checks.push(...check);
      }
      const state = order(rule.op,states);
      return [T,N].includes(state) ? [state,[],[],state===T] : [state,gaps,checks,state===U && satisfied];
    }
    let [state,gaps,checks,partial] = semantic?.required ? visit(semantic.required,"required") : [U,[],["not_stated"]];
    if (row.conflicts?.length) {
      state = C;
      checks.push(...row.conflicts);
    }
    if (semantic?.preferences) semantic.preferences.forEach((rule,i)=>visit(rule,"preferences."+i,"preference"));
    const overall = ({TRUE:"met",FALSE:"ineligible",CONFLICT:"conflict"})[state]
      || (partial && state === U ? "partial" : "unknown");
    return {overall,trace,missing:gaps.length>1 ? [...new Set(gaps)].sort() : gaps,
      review:checks.length>1 ? [...new Set(checks)].sort() : checks,url:row.url};
  }

  // This measures the notice, independently of a local profile. An if-guard alone
  // is not a requirement. An unrestricted or unparsed term cannot qualify a row.
  function computable(rule,now,depth=0) {
    if (!rule || depth>16 || rule.conflict || !current(rule,now)) return false;
    if (rule.args?.length) {
      if (!["not","all","any","if","waiver"].includes(rule.op) || rule.args.length>32) return false;
      return rule.args.some((arg,i)=>(rule.op!=="if" || i>0) && computable(arg,now,depth+1));
    }
    if (!rule.evidence?.trim() || !rule.field || ["fee","funding"].includes(rule.field)) return false;
    return rule.op==="in" && !!rule.values?.length || rule.op==="range" && (rule.min!=null || rule.max!=null);
  }
  const proofs = {
    cost:["fee","application_fee","registration_fee","tuition","insurance","accommodation"],
    materials:["cv","transcript","references","statement","proposal","portfolio","enrollment",
      "language","id","nomination","photo","motivation","other","material"],
    funding_evidence:["stipend","travel","housing_support","grant","scholarship","funding","award",
      "prize_pool","funding_cap","reimbursement","salary","living_allowance","budget"]
  };
  function applicationLink(fact,now) {
    if (fact.field!=="apply_url" || !current(fact,now) || !/^https:\/\//i.test(fact.value)
      || fact.value.length>2048 || /[\x00-\x20\x7f\\]/.test(fact.value)) return false;
    try {
      const url = new URL(fact.value);
      const host = url.hostname.replace(/\.$/,"");
      return url.protocol==="https:" && !url.username && !url.password && !url.port &&
        host.includes(".") && host.length<=253 && !/^\d+(?:\.\d+){3}$/.test(host) &&
        !/\.(?:localhost|local|internal|lan|home\.arpa)$/.test(host) &&
        host.split(".").every(part=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(part));
    } catch { return false; }
  }
  function coverage(row,semantic,now,verified) {
    if (!semantic || row.conflicts?.length || row.status==="unavailable" ||
      !(instant(row.observed)<=now && now<instant(row.expires))) return {};
    const has = (values,key)=>!!values?.length && semantic.facts.some(f=>
      proofs[key].includes(f.field) && !!f.value && current(f,now));
    const requirements = computable(semantic.required,now);
    return {requirements,actionable:verified && requirements,cost:has(semantic.costs,"cost"),
      materials:has(semantic.materials,"materials"),funding_evidence:has(semantic.funding,"funding_evidence"),
      apply:semantic.facts.find(f=>applicationLink(f,now))?.value || ""};
  }
  globalThis.Cognition = Object.freeze({evaluate,coverage});
})();
