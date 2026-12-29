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
  function leaf(row, rule, input, now) {
    if (row.conflicts?.length || rule.conflict) return [C,"conflict"];
    if (row.status === "unavailable") return [U,"unavailable"];
    if (!rule.evidence?.trim()) return [U,"missing_evidence"];
    if (!(Date.parse(row.observed) <= now && now < Date.parse(row.expires))
      || (rule.observed && !(Date.parse(rule.observed) <= now))
      || (rule.expires && !(now < Date.parse(rule.expires)))) return [U,"expired"];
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
    const trace = [];
    function visit(rule, role = "required", depth = 0) {
      if (!rule || depth > 16) return [U,[],["extraction_failed"]];
      if (!rule.args?.length) {
        const field = rule.as_of ? "birth_date" : rule.field;
        const value = profile?.[field] === "" ? null : profile?.[field] ?? null;
        const [state,reason] = leaf(row, rule, value, now);
        trace.push({field:rule.field,state,reason,evidence:rule.evidence || "",input_field:field,provided:value != null,role});
        return [state, reason === "no_profile" ? [field] : [], [U,C].includes(state) ? [rule.field] : []];
      }
      if (!["not","if","all","any","waiver"].includes(rule.op)
        || rule.args.length > 32 || (({not:1,if:2,waiver:2})[rule.op] || rule.args.length) !== rule.args.length)
        return [U,[],["extraction_failed"]];
      const states = [], gaps = [], checks = [];
      for (const [i,child] of rule.args.entries()) {
        let label = ({not:"exclusion",any:"alternative"})[rule.op] || role;
        if (rule.op === "if" && !i) label = "condition";
        if (rule.op === "waiver" && i) label = "waiver";
        if (rule.op === "if" && i && states[0] !== T) {
          states.push(N);
          continue;
        }
        const [state,gap,check] = visit(child,label,depth+1);
        states.push(state);
        gaps.push(...gap);
        checks.push(...check);
      }
      const state = order(rule.op,states);
      return [T,N].includes(state) ? [state,[],[]] : [state,gaps,checks];
    }
    let [state,gaps,checks] = semantic?.required ? visit(semantic.required) : [U,[],["not_stated"]];
    if (row.conflicts?.length) {
      state = C;
      checks.push(...row.conflicts);
    }
    const partial = trace.some(t=>t.state === T && !["condition","exclusion"].includes(t.role));
    for (const rule of semantic?.preferences || []) visit(rule,"preference");
    const overall = ({TRUE:"met",FALSE:"ineligible",CONFLICT:"conflict"})[state]
      || (partial && state === U ? "partial" : "unknown");
    return {overall,trace,missing:[...new Set(gaps)].sort(),review:[...new Set(checks)].sort(),url:row.url};
  }
  globalThis.Cognition = Object.freeze({evaluate});
})();
