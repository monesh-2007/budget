import { useEffect, useMemo, useRef, useState } from "react";
import { getHealth, importPerformance, importRequests, listRequests, resetPerformance, runCase, runEvals } from "./api.js";

const COLORS = ["var(--ac)", "var(--ac2)", "var(--ok)", "var(--wn)"];
const label = (s) => s.replace(/_/g, " ");

function Icon({ name, size = 18 }) {
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></>,
    chart: <><path d="M4 19V9"/><path d="M10 19V5"/><path d="M16 19v-7"/><path d="M22 19H2"/></>,
    database: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"/></>,
    upload: <><path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M5 20h14"/></>,
    search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
    spark: <><path d="m12 3-1.7 4.3L6 9l4.3 1.7L12 15l1.7-4.3L18 9l-4.3-1.7L12 3Z"/><path d="m5 16-.8 2.2L2 19l2.2.8L5 22l.8-2.2L8 19l-2.2-.8L5 16Z"/></>,
    copy: <><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/></>,
    download: <><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></>,
    shield: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    filter: <><path d="M4 5h16"/><path d="M7 12h10"/><path d="M10 19h4"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>;
}

function Ribbon({ plan, budget }) {
  return (
    <div className="ribbon">
      {plan.alloc.map((a, i) => (
        <div key={a.ad + a.market} className="seg" style={{ width: `${(a.usd / budget) * 100}%`, background: COLORS[i % 4], animationDelay: `${i * 0.12}s` }}>
          {a.ad} · {a.market} · ${a.usd}
        </div>
      ))}
      {plan.unallocated > 0 && <div className="seg un" style={{ width: `${(plan.unallocated / budget) * 100}%` }}>${plan.unallocated} unallocated</div>}
    </div>
  );
}

function Detail({ data }) {
  const { request: r, plan, checks, passed } = data;
  const [tab, setTab] = useState("recommendation");
  const [copied, setCopied] = useState(false);
  const skipped = useMemo(() => Object.fromEntries(plan.skipped.map((s) => [s.ad + s.market, s.why])), [plan]);
  const proj = plan.alloc.reduce((s, a) => s + a.proj, 0);
  const spent = plan.used;
  const remaining = r.budget_usd - spent;
  const checksPassed = Object.values(checks).filter(Boolean).length;
  const confidence = Math.round((checksPassed / Object.keys(checks).length) * 100);
  const recommendation = plan.alloc.length
    ? `Fund ${plan.alloc.map((a) => `${a.ad} in ${a.market}`).join(" and ")} with $${spent.toLocaleString()}`
    : `Hold the full $${r.budget_usd.toLocaleString()} budget`;

  const copyBrief = async () => {
    await navigator.clipboard?.writeText(`${recommendation}. ${r.question}`);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <>
      <div className="detail-heading">
        <div>
          <div className="breadcrumb"><span>Campaigns</span><b>/</b><span>{r.campaign_id}</span><b>/</b><span>{r.case_id}</span></div>
          <h2>{r.question}</h2>
        </div>
        <div className="detail-actions">
          <button className="text-button" onClick={copyBrief}><Icon name="copy" size={15} />{copied ? "Copied" : "Copy brief"}</button>
          <button className="text-button" onClick={() => window.print()}><Icon name="download" size={15} />Export</button>
        </div>
      </div>

      <div className="recommendation-card">
        <div className="recommendation-main">
          <div className={`decision-icon ${passed ? "approved" : "hold"}`}><Icon name={passed ? "shield" : "clock"} size={21} /></div>
          <div>
            <span>Decision recommendation</span>
            <h3>{recommendation}</h3>
            <p>{plan.alloc.length ? `Projected ${proj.toLocaleString()} qualifying outcomes within the active guardrail.` : plan.note || "No eligible cell clears the current evidence and guardrail thresholds."}</p>
          </div>
        </div>
        <div className="confidence">
          <span>Confidence</span>
          <strong>{confidence}%</strong>
          <div><i style={{ width: `${confidence}%` }} /></div>
        </div>
      </div>

      <div className="metric-grid">
        <div className="metric"><span>Budget</span><strong>${r.budget_usd.toLocaleString()}</strong></div>
        <div className="metric"><span>Allocated</span><strong>${spent.toLocaleString()}</strong></div>
        <div className="metric"><span>Remaining</span><strong>${remaining.toLocaleString()}</strong></div>
        <div className="metric"><span>Projected outcome</span><strong>{proj.toLocaleString()}</strong></div>
      </div>
      <div className="tabs" role="tablist">
        <button className={tab === "recommendation" ? "active" : ""} onClick={() => setTab("recommendation")}>Recommendation</button>
        <button className={tab === "evidence" ? "active" : ""} onClick={() => setTab("evidence")}>Evidence <span>{plan.performance.length}</span></button>
        <button className={tab === "trace" ? "active" : ""} onClick={() => setTab("trace")}>Agent trace</button>
      </div>

      {tab === "recommendation" && (
        <>
      <Ribbon plan={plan} budget={r.budget_usd} />
      <div className="allocation-heading"><h3>Allocation plan</h3><span>{plan.alloc.length} funded {plan.alloc.length === 1 ? "cell" : "cells"}</span></div>
      {plan.alloc.length ? (
        <div className="allocation-list">
          {plan.alloc.map((a, i) => (
            <div className="allocation-row" key={a.ad + a.market}>
              <span className="allocation-color" style={{ background: COLORS[i % 4] }} />
              <div><strong>{a.ad}</strong><small>{a.market}</small></div>
              <div><span>Allocation</span><strong>${a.usd.toLocaleString()}</strong></div>
              <div><span>Projected outcomes</span><strong>{a.proj.toLocaleString()}</strong></div>
            </div>
          ))}
        </div>
      ) : <div className="hold-callout"><Icon name="shield" /><div><strong>No funding action</strong><span>{plan.note || "Evidence does not meet the required floor and guardrail."}</span></div></div>}
      <div className="eb">
        {Object.entries(checks).map(([k, v]) => <span key={k} className={`chip ${v ? "good" : "bad"}`}>{v ? "✓" : "✗"} {k}</span>)}
        <span className={`chip ${passed ? "good" : "bad"}`}>{passed ? "passes evals" : "fails evals"}</span>
      </div>
      <div className="change-panel">
        <h3>What would change this decision</h3>
        {plan.change.length ? plan.change.map((c, i) => <div className="change-row" key={i}><span>{i + 1}</span><p>{c}</p></div>) : <div className="change-row"><span>✓</span><p>Evidence is settled and no pending condition was identified.</p></div>}
      </div>
        </>
      )}

      {tab === "evidence" && (
        <div className="evidence-panel">
          <table>
            <thead><tr><th>Ad · market</th><th>Spend</th><th>Out</th><th>Cost/out</th><th>Guard</th></tr></thead>
            <tbody>
              {plan.performance.map((c) => {
                const why = skipped[c.ad + c.market];
                return (
                  <tr key={c.ad + c.market} title={why || "eligible"}>
                    <td>{c.ad.slice(3)} · {c.market}{c.pend ? " ⏳" : ""}</td><td>${c.spend}</td><td>{c.out}</td><td>${c.cpo}</td>
                    <td className={why && why.startsWith("guardrail") ? "bad" : "good"}>{c.sec}%</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {tab === "trace" && (
        <div className="trace-panel">
          {plan.trace.map((t, i) => <div className="tr" key={i} style={{ animationDelay: `${i * 0.08}s` }}><code>{t.tool}</code><span>{t.arg}</span></div>)}
          {plan.creative.map((c) => <div className="tr" key={c.ad}><span>{c.ad} {c.ver}: “{c.copy}”. {c.note}.</span></div>)}
        </div>
      )}
    </>
  );
}

function Evals({ ev, onPick }) {
  const pct = ev ? Math.round((ev.passed / ev.total) * 100) : 0;
  return (
    <aside className="card evaluator-card">
      <div className="panel-heading"><h3>Evaluator</h3><Icon name="chart" /></div>
      <div className="ring" style={{ "--p": pct }}><div>{ev ? `${pct}%` : "–"}</div></div>
      {ev && Object.entries(ev.checks).map(([k, v]) => (
        <div className="bar" key={k}><p><span>{k}</span><span>{v}/{ev.total}</span></p><div><i style={{ width: `${(v / ev.total) * 100}%` }} /></div></div>
      ))}
      <div className="fails">
        {ev && (ev.failed.length ? ev.failed.map((id) => <div key={id} onClick={() => onPick(id)}>✗ {id}</div>) : <span className="good">All requests pass.</span>)}
      </div>
      {ev && <p className="mu small">{ev.total} requests checked in {ev.ms} ms.</p>}
      <p className="mu small">The evaluator re-reads the raw data itself. It never trusts the agent’s own numbers.</p>
    </aside>
  );
}

const OBJ = ["", "cost_per_outcome", "net_value", "max_confirmed_outcomes"];

export default function App() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [obj, setObj] = useState("");
  const [tick, setTick] = useState(0);
  const [sel, setSel] = useState(null);
  const [data, setData] = useState(null);
  const [ev, setEv] = useState(null);
  const [health, setHealth] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const selRef = useRef(null), forceRef = useRef(false);
  const fail = (e) => setErr(e.message);

  const pick = (id) => { selRef.current = id; setSel(id); runCase(id).then((d) => { setData(d); setErr(""); }).catch(fail); };
  const evalAll = () => runEvals().then(setEv).catch(fail);
  const fetchPage = (p) => listRequests({ q: q.trim(), objective: obj, page: p, size: 50 });

  // debounced server-side search; re-runs after any import
  useEffect(() => {
    const t = setTimeout(() => {
      fetchPage(1).then((r) => {
        setItems(r.items); setTotal(r.total); setPage(1);
        if (r.items[0] && (!selRef.current || forceRef.current)) { forceRef.current = false; pick(r.items[0].case_id); }
      }).catch(fail);
    }, 250);
    return () => clearTimeout(t);
  }, [q, obj, tick]);
  useEffect(() => { getHealth().then(setHealth).catch(fail); evalAll(); }, [tick]);

  const more = () => fetchPage(page + 1).then((r) => { setItems((p) => [...p, ...r.items]); setPage(page + 1); }).catch(fail);
  const afterImport = () => { forceRef.current = true; selRef.current = null; setTick((t) => t + 1); };
  const onFile = (fn) => async (e) => {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    setBusy(true);
    try { await fn(await f.text()); afterImport(); } catch (x) { setErr(x.message); } finally { setBusy(false); }
  };
  const reset = () => resetPerformance().then(afterImport).catch(fail);
  const hasMore = useMemo(() => items.length < total, [items, total]);

  return (
    <>
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark"><Icon name="spark" size={20} /></div><span>Budget<span>Agent</span></span></div>
        <nav>
          <button className="nav-item active"><Icon name="grid" /><span>Workspace</span></button>
          <button className="nav-item"><Icon name="chart" /><span>Analytics</span></button>
          <button className="nav-item"><Icon name="database" /><span>Data sources</span></button>
        </nav>
        <div className="sidebar-status">
          <span className="live-dot" />
          <div><b>System online</b><small>{health ? `${health.requests} requests` : "Connecting…"}</small></div>
        </div>
      </aside>
      <div className="app-shell">
        <header className="topbar">
          <div><span className="eyebrow">Decision workspace</span><h1>Allocation overview</h1></div>
          <div className="top-actions">
            <label className="action-button">Requests CSV<input type="file" accept=".csv" hidden onChange={onFile(importRequests)} /></label>
            <label className="action-button"><Icon name="upload" />Performance CSV<input type="file" accept=".csv" hidden onChange={onFile(importPerformance)} /></label>
            <button className="icon-button" onClick={reset} title="Use synthetic data" aria-label="Use synthetic data"><Icon name="database" /></button>
            <button className="primary-button" onClick={() => runEvals().then(setEv).catch(fail)}><Icon name="spark" />Run evals</button>
          </div>
        </header>
        {busy && <div className="notice">Importing data…</div>}
        {err && <div className="error notice">{err}</div>}
        <section className="summary-strip" aria-label="Workspace summary">
          <div className="summary-card">
            <div className="summary-icon violet"><Icon name="database" /></div>
            <div><span>Available requests</span><strong>{health ? health.requests : "—"}</strong></div>
            <small>Live dataset</small>
          </div>
          <div className="summary-card">
            <div className="summary-icon blue"><Icon name="grid" /></div>
            <div><span>Selected request</span><strong>{sel || "None"}</strong></div>
            <small>{data ? data.request.campaign_id : "Choose a case"}</small>
          </div>
          <div className="summary-card">
            <div className="summary-icon green"><Icon name="chart" /></div>
            <div><span>Evaluation pass</span><strong>{ev ? `${Math.round((ev.passed / ev.total) * 100)}%` : "—"}</strong></div>
            <small>{ev ? `${ev.passed} of ${ev.total} passed` : "Run evaluation"}</small>
          </div>
          <div className="summary-card">
            <div className="summary-icon amber"><Icon name="spark" /></div>
            <div><span>Data mode</span><strong>{health?.campaigns_imported ? "Imported" : "Synthetic"}</strong></div>
            <small>{health ? `${health.campaigns_imported + health.campaigns_synthetic} campaigns` : "Connecting"}</small>
          </div>
        </section>
        <main>
          <section className="card request-panel">
            <div className="panel-heading"><h3>Requests</h3><span className="count-badge">{total}</span></div>
            <div className="search-box"><Icon name="search" /><input placeholder="Search requests" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search requests" /></div>
            <select className="sel" value={obj} onChange={(e) => setObj(e.target.value)} aria-label="Filter by objective">
              {OBJ.map((o) => <option key={o} value={o}>{o ? o.replace(/_/g, " ") : "All objectives"}</option>)}
            </select>
          <ul className="request-list">{items.map((r) => (
            <li key={r.case_id} className={r.case_id === sel ? "on" : ""} tabIndex={0} onClick={() => pick(r.case_id)} onKeyDown={(e) => e.key === "Enter" && pick(r.case_id)}>
              <div className="request-top"><b>{r.case_id}</b><span>${r.budget_usd}</span></div>
              <small>{r.question}</small>
              <div className="request-meta"><span>{r.campaign_id}</span><span>{label(r.objective)}</span></div>
            </li>))}</ul>
            <p className="mu small">Showing {items.length} of {total}</p>
            {hasMore && <button className="load-button" onClick={more}>Load more</button>}
          </section>
          <section className="card detail-card">{data ? <Detail data={data} /> : <div className="empty-state"><Icon name="spark" size={28} /><h2>No request selected</h2><p>Choose a request to run the budget agent.</p></div>}</section>
          <Evals ev={ev} onPick={pick} />
        </main>
      </div>
    </>
  );
}
