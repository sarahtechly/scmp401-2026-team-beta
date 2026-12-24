import { useEffect, useState } from 'react';
import { api, money } from './api.js';
import { useDialog, ErrorBanner } from './Dialog.jsx';

/** Virtual cards: issue, freeze, daily limit, reveal (needs password), simulated purchase. */
export function Cards({ toast, refresh }) {
  const [cards, setCards] = useState(null); const [shown, setShown] = useState({});
  const ask = useDialog(); const [err, setErr] = useState('');
  const load = () => api('/cards').then((c) => { setCards(c); setErr(''); }).catch((e) => { setCards([]); setErr(e.message); }); useEffect(() => { load(); }, []);
  const act = async (fn, ok) => { try { await fn(); if (ok) toast(ok); load(); refresh?.(); } catch (e) { toast(e.message, 'bad'); } };
  const money5k = { type: 'number', step: '0.01', min: '0.01', max: '5000' };
  const add = async () => { const v = await ask({ title: 'New virtual card', confirmLabel: 'Create card', fields: [{ name: 'label', label: 'Card name', value: 'Online shopping', input: { maxLength: 30 } }] }); if (v) act(() => api('/cards', v), 'Card issued'); };
  const reveal = async (c) => { const v = await ask({ title: 'Show card number', message: 'Enter your password to continue.', confirmLabel: 'Show number', fields: [{ name: 'password', label: 'Password', input: { type: 'password', autoComplete: 'current-password' } }] });
    if (!v) return; try { const d = await api(`/cards/${c.id}/reveal`, v); setShown((s) => ({ ...s, [c.id]: d })); } catch (e) { toast(e.message, 'bad'); } };
  const pay = async (c) => { const v = await ask({ title: 'Pay with card', message: `Card ending ${c.last4}. Payments cannot be undone.`, confirmLabel: 'Pay now', fields: [{ name: 'merchant', label: 'Merchant', value: 'Coffee Shop', input: { maxLength: 40 } }, { name: 'amount', label: 'Amount (USD)', value: '12.50', input: money5k }] });
    if (v) act(() => api(`/cards/${c.id}/pay`, { merchant: v.merchant, amount: Number(v.amount) }), 'Payment approved'); };
  const limit = async (c) => { const v = await ask({ title: 'Daily card limit', confirmLabel: 'Save limit', fields: [{ name: 'limit', label: 'Limit (USD)', value: c.dailyLimit / 100, input: { ...money5k, min: '1' } }] }); if (v) act(() => api(`/cards/${c.id}/limit`, { limit: Number(v.limit) }), 'Limit updated'); };
  const close = async (c) => { if (await ask({ title: 'Close this card?', message: `Card ending ${c.last4} will stop working. This cannot be undone.`, confirmLabel: 'Close card', danger: true })) act(() => api(`/cards/${c.id}`, null, 'DELETE'), 'Card closed'); };
  return (<section><div className="pg-head"><div><h3>Virtual cards</h3><small>Up to 3 cards. Freeze instantly, set a daily limit.</small></div><button className="btn" onClick={add}>+ New card</button></div>
    <ErrorBanner message={err} onRetry={load} />
    {cards === null ? <div className="skel" /> : !cards.length ? <p className="panel">No cards yet. Create your first virtual card.</p> :
      <div className="pg-grid">{cards.map((c) => (<div key={c.id} className="panel"><div className={'vcard' + (c.frozen ? ' off' : '')}><div className="row2"><b>{c.label}</b><span>{c.frozen ? 'FROZEN' : 'VISA'}</span></div><div className="chip" />
        <div className="pan">{shown[c.id]?.pan || `•••• •••• •••• ${c.last4}`}</div><div className="row2"><span>Exp {c.expiry}</span><span>Daily {money(c.dailyLimit)}</span></div></div>
        <div className="bar"><i style={{ width: Math.min(100, (c.spentToday / c.dailyLimit) * 100) + '%' }} /></div><small>Spent today {money(c.spentToday)}</small>
        <div className="tools-row"><button className="btn" onClick={() => pay(c)}>Pay</button><button className="btn ghost" onClick={() => act(() => api(`/cards/${c.id}/freeze`, { frozen: !c.frozen }), c.frozen ? 'Card unfrozen' : 'Card frozen')}>{c.frozen ? 'Unfreeze' : 'Freeze'}</button>
          <button className="btn ghost" onClick={() => limit(c)}>Limit</button><button className="btn ghost" onClick={() => reveal(c)}>Show number</button>
          <button className="btn ghost" onClick={() => close(c)}>Close</button></div></div>))}</div>}</section>);
}

/** Savings goals: money moves atomically between the account and a goal pot. */
export function Goals({ toast, refresh }) {
  const [goals, setGoals] = useState(null); const [f, setF] = useState({ name: '', target: '' }); const [amt, setAmt] = useState({});
  const ask = useDialog(); const [err, setErr] = useState('');
  const load = () => api('/goals').then((g) => { setGoals(g); setErr(''); }).catch((e) => { setGoals([]); setErr(e.message); }); useEffect(() => { load(); }, []);
  const act = async (fn, ok) => { try { await fn(); if (ok) toast(ok); load(); refresh?.(); } catch (e) { toast(e.message, 'bad'); } };
  return (<section><div className="pg-head"><div><h3>Savings goals</h3><small>Set money aside for what matters.</small></div></div>
    <ErrorBanner message={err} onRetry={load} />
    <form className="panel form" onSubmit={(e) => { e.preventDefault(); act(() => api('/goals', { name: f.name, target: Number(f.target) }), 'Goal created').then(() => setF({ name: '', target: '' })); }}>
      <div className="mini-in"><input aria-label="Goal name" placeholder="Goal name (e.g. New laptop)" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required maxLength="40" />
        <input type="number" min="1" aria-label="Target amount in US dollars" placeholder="Target USD" value={f.target} onChange={(e) => setF({ ...f, target: e.target.value })} required /><button className="btn">Create</button></div></form>
    <div className="pg-grid" style={{ marginTop: 20 }}>{(goals || []).map((g) => (<div key={g._id} className="panel"><div className="between"><h3>{g.name}</h3><b>{Math.round((g.saved / g.target) * 100)}%</b></div>
      <div className="bar"><i style={{ width: Math.min(100, (g.saved / g.target) * 100) + '%' }} /></div><small>{money(g.saved)} of {money(g.target)}</small>
      <div className="mini-in"><input type="number" step="0.01" min="0.01" aria-label={`Amount for ${g.name} in US dollars`} placeholder="USD" value={amt[g._id] || ''} onChange={(e) => setAmt({ ...amt, [g._id]: e.target.value })} />
        <button className="btn" onClick={() => act(() => api(`/goals/${g._id}/add`, { amount: Number(amt[g._id]) }), 'Added to goal')}>Add</button>
        <button className="btn ghost" onClick={() => act(() => api(`/goals/${g._id}/withdraw`, { amount: Number(amt[g._id]) }), 'Moved back')}>Take</button>
        <button className="btn ghost" aria-label={`Delete goal ${g.name}`} onClick={async () => { if (await ask({ title: 'Delete goal?', message: `"${g.name}" will be removed.`, confirmLabel: 'Delete', danger: true })) act(() => api(`/goals/${g._id}`, null, 'DELETE'), 'Goal deleted'); }}>✕</button></div></div>))}</div></section>);
}
