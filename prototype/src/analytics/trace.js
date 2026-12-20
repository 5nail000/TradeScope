/* TradeScope • Dialog 015. Pure, offline model. Money in integer account cents. */
const Trace = (() => {
  const freeze = x => {
    if (x && typeof x === 'object' && !Object.isFrozen(x)) {
      Object.values(x).forEach(freeze);
      Object.freeze(x);
    }
    return x;
  };
  function unique(rows,evidence) {
    const byId = new Map();
    for (const r of rows) {
      if (!r.id || !r.account) throw Error('missing_identity');
      const key = JSON.stringify(evidence?[r.account,r.source,r.session,r.id]:[r.account,r.id]);
      if (byId.has(key) && JSON.stringify(byId.get(key)) !== JSON.stringify(r)) throw Error('conflict');
      if (!byId.has(key)) byId.set(key,r);
    }
    return [...byId.values()];
  }
  function model(input) {
    const m = structuredClone(input);
    if (!m.revision) throw Error('missing_cut');
    for (const type of ['deals','orders','observations']) m[type] = unique(m[type],type==='observations');
    for (const d of m.deals) {
      if (!Number.isSafeInteger(d.cash) || !Number.isSafeInteger(d.time) || !d.position ||
          !Array.isArray(d.groups) || !d.ea) throw Error('bad_deal');
    }
    for (const o of m.observations) {
      if (!o.source || !o.session || !m.deals.some(d=>d.account===o.account && d.id===o.deal)) {
        throw Error('unlinked_observation');
      }
      o.key = JSON.stringify([o.account,o.source,o.session,o.id]);
    }
    return freeze(m);
  }
  function select(m, filter) {
    const f = structuredClone(filter);
    if (!f.account || !Number.isSafeInteger(f.start) || !Number.isSafeInteger(f.end) ||
        f.end<=f.start || !Array.isArray(f.groups)) throw Error('invalid_scope');
    f.groups = [...new Set(f.groups)].sort();
    const account = m.deals.filter(d => d.account===f.account && f.start<=d.time && d.time<f.end);
    const rows = account.filter(d=>(!f.groups.length || f.groups.some(g=>d.groups.includes(g))) &&
      ['ea','symbol','magic','version','config','strategy','side'].every(k=>f[k]==null || f[k]===d[k]));
    const sum = list => list.reduce((v,r)=>v+r.cash,0);
    const groups = [...new Set(rows.flatMap(d=>d.groups))].sort()
      .filter(g=>!f.groups.length || f.groups.includes(g))
      .map(id=>{
        const group = rows.filter(d=>d.groups.includes(id));
        return {id,cash:sum(group),ids:group.map(d=>d.id)};
      });
    const overlap = rows.filter(d=>groups.filter(g=>g.ids.includes(d.id)).length>1).map(d=>d.id);
    return freeze({revision:m.revision,filter:f,accountCash:sum(account),cash:sum(rows),rows,groups,overlap});
  }
  function detail(m, view, id) {
    if (m.revision!==view.revision) throw Error('stale_cut');
    const d = view.rows.find(row=>row.id===id);
    if (!d) throw Error('outside_selection');
    const order = m.orders.find(x=>x.account===d.account && x.id===d.order) ?? null;
    const fills = order ? m.deals.filter(x=>x.account===d.account && x.order===order.id) : [];
    const observations = m.observations.filter(x=>x.account===d.account && x.deal===id);
    const elapsed = order && Number.isSafeInteger(order.registered) && d.time>=order.registered
      ? d.time-order.registered : null;
    return freeze({deal:d,order,fills,observations,elapsed,
      response:order?.response ?? null,method:'registration_to_fill',
      missing:[...(!order?['order']:[]),...(!observations.length?['observations']:[]),
               ...(elapsed===null?['interval']:[])]});
  }
  function navigate(m,view,state,action) {
    const next = structuredClone(state);
    if (action.kind==='back') {
      next.stack.pop();
    } else if (action.kind==='list') {
      const row = view.groups.find(g=>g.id===action.group);
      if (action.group!=null && !row) throw Error('unknown_group');
      next.stack.push({kind:'list',group:row?.id ?? null});
    } else {
      const prev = next.stack.at(-1);
      const id = action.id ?? prev?.id;
      const item = detail(m,view,id);
      if (action.kind==='position') {
        if (prev?.kind!=='list' || (prev.group && !item.deal.groups.includes(prev.group))) throw Error('outside_list');
      } else if (action.kind==='order') {
        if (prev?.kind!=='position' || id!==prev.id || !item.order) throw Error('missing_order');
      } else if (action.kind==='fill') {
        if (prev?.kind!=='order' || !detail(m,view,prev.id).fills.some(d=>d.id===id)) throw Error('wrong_fill');
      } else if (action.kind==='source') {
        if (prev?.kind!=='fill' || id!==prev.id ||
            !item.observations.some(o=>o.key===action.source)) throw Error('unknown_source');
      } else throw Error('invalid_action');
      next.stack.push({kind:action.kind,id,source:action.source});
    }
    return freeze(next);
  }
  return {model,select,detail,navigate};
})();
if (typeof module!=='undefined') module.exports = Trace;
