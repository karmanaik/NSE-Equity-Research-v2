'use strict';

const state = { data: null, view: 'overview', technical: [], fundamental: [] };
const $ = (id) => document.getElementById(id);
const number = (value, digits = 1) => value === null || value === undefined || value === '' || !Number.isFinite(Number(value)) ? '—' : Number(value).toFixed(digits);
const pct = (value, digits = 1) => value === null || value === undefined || value === '' || !Number.isFinite(Number(value)) ? '—' : `${Number(value).toFixed(digits)}%`;
const text = (value) => value === null || value === undefined || value === '' ? '—' : String(value);
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const label = (value) => String(value || '').replaceAll('_',' ').toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
const valid = (value) => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value));
const numericSort = (rows, key) => rows.sort((a, b) => {
  const av = valid(a[key]) ? Number(a[key]) : null;
  const bv = valid(b[key]) ? Number(b[key]) : null;
  if (av === null && bv === null) return String(a.ticker || '').localeCompare(String(b.ticker || ''));
  if (av === null) return 1;
  if (bv === null) return -1;
  return bv - av;
});
const csvCell = (value) => {
  let raw = value === null || value === undefined ? '' : (typeof value === 'object' ? JSON.stringify(value) : String(value));
  if (/^[\s\u0000-\u001f]*[=+\-@]/.test(raw)) raw = `'${raw}`;
  return `"${raw.replaceAll('"','""')}"`;
};

async function loadData() {
  $('data-status').classList.remove('ready');
  $('data-status').innerHTML = '<i></i> Loading data';
  try {
    const response = await fetch(`./data/dashboard.json?ts=${Date.now()}`, { cache: 'no-store' });
    if (!response.ok) throw new Error(`Dashboard data unavailable (${response.status})`);
    state.data = await response.json();
    state.technical = Array.isArray(state.data.technical?.rows) ? state.data.technical.rows : [];
    state.fundamental = Array.isArray(state.data.fundamental?.rows) ? state.data.fundamental.rows : [];
    $('data-status').classList.add('ready');
    $('data-status').innerHTML = '<i></i> Data loaded';
    renderAll();
  } catch (error) {
    state.data = null; state.technical = []; state.fundamental = [];
    $('data-status').innerHTML = '<i></i> No data payload';
    $('scope-notice').textContent = 'Dashboard data has not been generated. Run scripts/build_dashboard_data.py after creating technical or fundamental research reports.';
    renderAll();
  }
}

function runLabel(run, countKey) {
  if (!run || !Object.keys(run).length) return 'Not generated';
  const count = run[countKey];
  const failed = run.failed;
  return `${count ?? '—'} records${failed !== undefined ? ` · ${failed} failed` : ''}`;
}
function renderOverview() {
  $('overview-technical-count').textContent = state.technical.length;
  $('overview-fundamental-count').textContent = state.fundamental.length;
  $('overview-technical-run').textContent = runLabel(state.data?.technical?.run, 'successful');
  $('overview-fundamental-run').textContent = runLabel(state.data?.fundamental?.run, 'tickers_analysed');
  $('scope-notice').textContent = state.data?.scope_notice || 'The current candidate universe is not a verified complete list of NSE equities.';
  $('last-updated').textContent = state.data?.generated_at_utc ? new Date(state.data.generated_at_utc).toLocaleString() : 'Not available';
  const limitations = state.data?.limitations || ['No data payload is available yet.'];
  $('limitations-list').innerHTML = limitations.map(item => `<div class="limitation-item">${esc(item)}</div>`).join('');
}
function fillSelect(id, values, firstLabel) {
  const select = $(id); const current = select.value;
  const unique = [...new Set(values.filter(v => v !== null && v !== undefined && String(v).trim()).map(String))].sort();
  select.innerHTML = `<option value="">${esc(firstLabel)}</option>` + unique.map(v => `<option value="${esc(v)}">${esc(label(v))}</option>`).join('');
  if (unique.includes(current)) select.value = current;
}
function pillClass(value) {
  const v = String(value || '').toUpperCase();
  if (v.includes('STRONG') || v.includes('LEADER') || v.includes('PASS')) return 'good';
  if (v.includes('WATCH') || v.includes('MEDIAN') || v.includes('INSUFFICIENT')) return 'warn';
  if (v.includes('WEAK') || v.includes('AVOID') || v.includes('FAIL')) return 'bad';
  return '';
}
function renderTechnical() {
  const rows = state.technical;
  $('technical-total').textContent = rows.length;
  $('technical-complete').textContent = rows.filter(r => valid(r.score)).length;
  $('technical-flags').textContent = rows.reduce((sum,r) => sum + (Number(r.active_strategy_count) || Object.values(r.strategies || {}).filter(Boolean).length), 0);
  const bench = state.data?.technical?.run?.benchmark_return_63d_pct;
  $('technical-benchmark').textContent = valid(bench) ? pct(bench) : 'Unavailable';
  fillSelect('technical-class-filter', rows.map(r => r.classification), 'All classifications');
  const query = $('technical-search').value.trim().toLowerCase();
  const cls = $('technical-class-filter').value;
  const strategy = $('technical-strategy-filter').value;
  const sort = $('technical-sort').value;
  const filtered = rows.filter(r => (!query || `${r.ticker} ${r.symbol}`.toLowerCase().includes(query)) && (!cls || r.classification === cls) && (!strategy || r.strategies?.[strategy] === true));
  numericSort(filtered, sort);
  $('technical-result-count').textContent = `${filtered.length} of ${rows.length} candidates`;
  $('technical-table').innerHTML = filtered.length ? filtered.map(r => `<tr data-kind="technical" data-ticker="${esc(r.ticker)}" tabindex="0" role="button" aria-label="Open technical research for ${esc(r.ticker)}"><td><div class="security-cell"><b>${esc(r.symbol || r.ticker)}</b><small>${esc(r.ticker)}</small></div></td><td class="score-cell">${valid(r.score) ? number(r.score,0) : '—'}<small class="subtle"> · ${esc(pct(r.score_coverage_pct,0))} coverage</small></td><td><span class="pill ${pillClass(r.classification)}">${esc(label(r.classification))}</span></td><td>${pct(r.stock_return_63d_pct)}</td><td>${number(r.latest_rsi_14)}</td><td>${pct(r.latest_atr_pct)}</td><td><span class="strategy-count">${Number(r.active_strategy_count) || Object.values(r.strategies || {}).filter(Boolean).length}</span></td></tr>`).join('') : '<tr><td colspan="7" class="empty-cell">No matching technical records. Generate a technical report or change the filters.</td></tr>';
}
function renderFundamental() {
  const rows = state.fundamental;
  $('fundamental-total').textContent = rows.length;
  $('fundamental-peer-count').textContent = rows.filter(r => valid(r.peer_score)).length;
  $('fundamental-sectors').textContent = new Set(rows.map(r => r.sector).filter(Boolean)).size;
  $('fundamental-filter-passes').textContent = rows.filter(r => r.filter_status === 'PASS').length;
  fillSelect('fundamental-sector-filter', rows.map(r => r.sector), 'All sectors');
  fillSelect('fundamental-class-filter', rows.map(r => r.peer_classification), 'All peer classifications');
  const query = $('fundamental-search').value.trim().toLowerCase();
  const sector = $('fundamental-sector-filter').value;
  const cls = $('fundamental-class-filter').value;
  const sort = $('fundamental-sort').value;
  const filtered = rows.filter(r => (!query || `${r.ticker} ${r.company_name} ${r.industry}`.toLowerCase().includes(query)) && (!sector || r.sector === sector) && (!cls || r.peer_classification === cls));
  numericSort(filtered, sort);
  $('fundamental-result-count').textContent = `${filtered.length} of ${rows.length} companies`;
  $('fundamental-table').innerHTML = filtered.length ? filtered.map(r => `<tr data-kind="fundamental" data-ticker="${esc(r.ticker)}" tabindex="0" role="button" aria-label="Open fundamental research for ${esc(r.ticker)}"><td><div class="security-cell"><b>${esc(r.company_name || r.ticker)}</b><small>${esc(r.ticker)}</small></div></td><td>${esc(r.sector || '—')}</td><td><span class="score-cell">${valid(r.peer_score) ? number(r.peer_score) : '—'}</span>${r.peer_classification ? `<small class="subtle"> · ${esc(label(r.peer_classification))}</small>` : ''}</td><td>${pct(r.revenue_cagr_3y === null ? null : Number(r.revenue_cagr_3y) * 100)}</td><td>${pct(r.roe === null ? null : Number(r.roe) * 100)}</td><td>${number(r.debt_to_equity,2)}</td><td>${number(r.trailing_pe,1)}</td><td><span class="pill">${esc(label(r.statement_basis || 'unknown'))}</span></td></tr>`).join('') : '<tr><td colspan="8" class="empty-cell">No matching fundamental records. Generate a fundamental report or change the filters.</td></tr>';
}
function renderAll() { renderOverview(); renderTechnical(); renderFundamental(); }
function showView(view) {
  state.view = view;
  document.querySelectorAll('.view').forEach(el => el.classList.toggle('active', el.id === `view-${view}`));
  document.querySelectorAll('.nav-item').forEach(el => el.classList.toggle('active', el.dataset.view === view));
  $('breadcrumb-current').textContent = ({overview:'Overview',technical:'Technical screener',fundamental:'Fundamental screener'})[view];
}
function showDetail(kind, ticker) {
  const rows = kind === 'technical' ? state.technical : state.fundamental;
  const row = rows.find(r => r.ticker === ticker); if (!row) return;
  $('detail-kicker').textContent = kind === 'technical' ? 'TECHNICAL RESEARCH' : 'FUNDAMENTAL RESEARCH';
  $('detail-title').textContent = row.symbol || row.company_name || row.ticker;
  $('detail-subtitle').textContent = row.ticker + (row.sector ? ` · ${row.sector}` : '');
  if (kind === 'technical') {
    const stats = [['Technical score', valid(row.score) ? number(row.score,0) : 'Unavailable'],['Score coverage',pct(row.score_coverage_pct,0)],['Latest close',number(row.latest_close,2)],['RSI (14)',number(row.latest_rsi_14)],['ATR %',pct(row.latest_atr_pct)],['63D return',pct(row.stock_return_63d_pct)]];
    const risk = row.risk_levels || {}; const strategies = row.strategies || {};
    $('detail-content').innerHTML = `<section class="detail-section"><h3>Latest observations</h3><div class="detail-grid">${stats.map(([k,v])=>`<div class="detail-stat"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('')}</div></section><section class="detail-section"><h3>Strategy flags</h3><div class="detail-list">${Object.entries(strategies).map(([k,v])=>`<div class="detail-row"><span>${esc(label(k))}</span><b>${v ? 'Active' : 'Inactive'}</b></div>`).join('') || '<div class="detail-row">No strategy data available</div>'}</div></section><section class="detail-section"><h3>Indicative risk references</h3><div class="detail-list">${[['Reference close',risk.reference_close],['Stop reference',risk.stop_loss_reference],['Risk per share',risk.risk_per_share],['2R target',risk.target_2r],['3R target',risk.target_3r]].map(([k,v])=>`<div class="detail-row"><span>${esc(k)}</span><b>${valid(v) ? number(v,2) : 'Unavailable'}</b></div>`).join('')}</div><p class="detail-note">${esc(risk.note || 'Indicative calculation only; not an executable order or guaranteed execution price.')}</p></section>`;
  } else {
    const stats = [['Peer-relative score',number(row.peer_score)],['Revenue CAGR (3Y)',pct(row.revenue_cagr_3y === null ? null : Number(row.revenue_cagr_3y) * 100)],['PAT CAGR (3Y)',pct(row.pat_cagr_3y === null ? null : Number(row.pat_cagr_3y) * 100)],['ROE',pct(row.roe === null ? null : Number(row.roe) * 100)],['Operating margin',pct(row.operating_margin === null ? null : Number(row.operating_margin) * 100)],['Debt / equity',number(row.debt_to_equity,2)],['Trailing P/E',number(row.trailing_pe,1)],['Price / book',number(row.price_to_book,2)]];
    $('detail-content').innerHTML = `<section class="detail-section"><h3>Financial observations</h3><div class="detail-grid">${stats.map(([k,v])=>`<div class="detail-stat"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('')}</div></section><section class="detail-section"><h3>Peer comparison</h3><div class="detail-list">${[['Peer group',row.peer_group],['Peer count',row.peer_count],['Peer rank',row.peer_rank],['Peer classification',label(row.peer_classification)],['Dimension coverage',pct(row.peer_dimension_coverage_pct)],['Configured filters',label(row.filter_status)]].map(([k,v])=>`<div class="detail-row"><span>${esc(k)}</span><b>${esc(text(v))}</b></div>`).join('')}</div></section><section class="detail-section"><h3>Statement context</h3><div class="detail-row"><span>Statement basis</span><b>${esc(label(row.statement_basis))}</b></div><p class="detail-note">Unavailable values remain unknown. Ratios and peer rankings may not be comparable where provider definitions or statement bases differ.</p></section>`;
  }
  document.body.classList.add('detail-open'); $('detail-panel').setAttribute('aria-hidden','false');
}
function closeDetail(){document.body.classList.remove('detail-open');$('detail-panel').setAttribute('aria-hidden','true')}
function exportCsv(kind) {
  const rows = kind === 'technical' ? state.technical : state.fundamental;
  if (!rows.length) return;
  const keys = [...new Set(rows.flatMap(row => Object.keys(row)))];
  const csv = [keys.map(csvCell).join(','), ...rows.map(row => keys.map(key => csvCell(row[key])).join(','))].join('\r\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8;'}); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href=url; a.download=`${kind}_research_export.csv`; a.click(); URL.revokeObjectURL(url);
}

document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => showView(button.dataset.view)));
document.querySelectorAll('[data-open]').forEach(button => button.addEventListener('click', () => showView(button.dataset.open)));
['technical-search','technical-class-filter','technical-strategy-filter','technical-sort'].forEach(id => $(id).addEventListener('input', renderTechnical));
['fundamental-search','fundamental-sector-filter','fundamental-class-filter','fundamental-sort'].forEach(id => $(id).addEventListener('input', renderFundamental));
$('technical-reset').addEventListener('click',()=>{['technical-search','technical-class-filter','technical-strategy-filter'].forEach(id=>$(id).value='');$('technical-sort').value='score';renderTechnical()});
$('fundamental-reset').addEventListener('click',()=>{['fundamental-search','fundamental-sector-filter','fundamental-class-filter'].forEach(id=>$(id).value='');$('fundamental-sort').value='peer_score';renderFundamental()});
$('export-technical').addEventListener('click',()=>exportCsv('technical'));
$('export-fundamental').addEventListener('click',()=>exportCsv('fundamental'));
$('refresh-button').addEventListener('click',loadData);
$('detail-close').addEventListener('click',closeDetail);$('detail-backdrop').addEventListener('click',closeDetail);
document.addEventListener('keydown',event=>{if(event.key==='Escape')closeDetail()});
document.addEventListener('click',event=>{const row=event.target.closest('tr[data-kind]');if(row)showDetail(row.dataset.kind,row.dataset.ticker)});
document.addEventListener('keydown',event=>{if((event.key==='Enter'||event.key===' ') && event.target.matches('tr[data-kind]')){event.preventDefault();showDetail(event.target.dataset.kind,event.target.dataset.ticker)}});
loadData();
