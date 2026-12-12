/**
 * Reconcile a bounded estate snapshot against STAP assets.
 * Input is trusted connector readback, never instructions or opaque provider payloads.
 * No API calls or writes. Coverage applies only to an explicitly enumerated scope.
 */
export function reconcile(observed, registered, { complete = false, scopes = [] } = {}) {
  const keyOf = x => {
    for (const k of ['provider', 'scope', 'native_id', 'kind']) {
      if (typeof x?.[k] !== 'string' || !x[k] || x[k].trim() !== x[k]) {
        throw new TypeError(`invalid identity field: ${k}`);
      }
    }
    return JSON.stringify([x.provider, x.scope, x.native_id]);
  };
  const scan = new Map();
  const duplicates = new Set();
  const allowed = new Set(scopes.map(({provider, scope}) => JSON.stringify([provider, scope])));
  for (const value of observed) {
    const key = keyOf(value);
    if (!allowed.has(JSON.stringify([value.provider, value.scope]))) {
      throw new Error('observed asset outside enumerated scan scope');
    }
    if (typeof value.source_ref !== 'string' || !value.source_ref.trim()) {
      throw new Error('observation requires provenance');
    }
    if (scan.has(key)) duplicates.add(key);
    else scan.set(key, value);
  }
  const registry = new Map();
  for (const value of registered) {
    const key = keyOf(value);
    if (!allowed.has(JSON.stringify([value.provider, value.scope]))) continue;
    if (registry.has(key)) duplicates.add(key);
    else registry.set(key, value);
  }
  const matched = [], missing = [], unobserved = [], conflicts = [];
  for (const [key,value] of scan) {
    if (duplicates.has(key)) continue;
    const current = registry.get(key);
    if (!current) missing.push(key);
    else if (current.kind !== value.kind || current.identity_quality !== 'native_id') conflicts.push(key);
    else matched.push(key);
  }
  const covered = complete === true && allowed.size > 0 && duplicates.size === 0;
  // An incomplete or ambiguous scan cannot declare an asset absent.
  if (covered) for (const key of registry.keys()) {
    if (!scan.has(key) && !duplicates.has(key)) unobserved.push(key);
  }
  const result = { coverage: covered ? 'complete' : 'partial', matched, missing, unobserved, conflicts,
    duplicates: [...duplicates] };
  for (const value of Object.values(result)) if (Array.isArray(value)) value.sort();
  return result;
}

export function verifyFixtures() {
  const scope = {provider:"fixture", scope:"explicit"};
  const a = {...scope,native_id:"a",kind:"project",source_ref:"fixture:a",identity_quality:"native_id"};
  const b = {...a,native_id:"b",source_ref:"fixture:b"};
  const c = {...b,native_id:"c"};
  const opts = {scopes:[scope]};
  const outcome = [
    reconcile([a,b],[a,c],opts).unobserved.length === 0,
    reconcile([a,b],[a,c],{...opts,complete:true}).unobserved.length === 1,
    reconcile([a],[{...a,kind:"other"}],opts).conflicts.length === 1,
    reconcile([a,b],[a],opts).missing.length === 1,
    reconcile([a,a],[c],{...opts,complete:true}).duplicates.length === 1,
    reconcile([a,a],[c],{...opts,complete:true}).coverage === "partial",
    JSON.stringify(reconcile([b,a],[c,a],opts)) === JSON.stringify(reconcile([a,b],[a,c],opts)),
  ];
  for (const invalid of [{...a,scope:"other"},{...a,source_ref:""}]) {
    try {reconcile([invalid],[a],opts); outcome.push(false);} catch {outcome.push(true);}
  }
  if (!outcome.every(Boolean)) throw new Error("reconciliation fixture failed");
  return outcome.length;
}
