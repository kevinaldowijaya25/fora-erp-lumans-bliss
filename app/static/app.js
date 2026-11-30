const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = n => n == null ? '-' : Number(n).toLocaleString('id-ID', {maximumFractionDigits: 2});
const ROLE = {manager: 'Manajer', warehouse: 'Staf Gudang', production: 'Staf Produksi'};
let token = sessionStorage.getItem('token'), me = JSON.parse(sessionStorage.getItem('me') || 'null');

async function api(path, opt = {}) {
  const r = await fetch('/api' + path, {
    method: opt.method || 'GET',
    headers: {'Content-Type': 'application/json', ...(token ? {Authorization: 'Bearer ' + token} : {})},
    body: opt.body ? JSON.stringify(opt.body) : undefined
  });
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== '/auth/login') { logout(); }
  if (!r.ok) throw Object.assign(new Error(d.error || 'Terjadi kesalahan'), {data: d, status: r.status});
  return d;
}
function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); setTimeout(() => t.classList.remove('on'), 2800); }
const pill = s => `<span class="pill ${{'Tersedia':'ok','Stok Menipis':'warn','Habis':'bad','Aman':'ok','Waspada':'warn','done':'ok','failed':'bad','ok':'ok','pending':'warn','approved':'ok','rejected':'bad'}[s] || ''}">${esc({done:'Selesai',failed:'Gagal / Stok Tidak Cukup',ok:'Sesuai',pending:'Menunggu Persetujuan',approved:'Disetujui',rejected:'Ditolak'}[s] || s)}</span>`;
const dt = s => s ? new Date(s.replace(' ', 'T') + 'Z').toLocaleString('id-ID', {dateStyle: 'medium', timeStyle: 'short'}) : '-';
const can = (...roles) => me && roles.includes(me.role);

function form(title, html, submit, mount) {
  const d = $('#dlg');
  d.innerHTML = `<form class="modal"><h3>${esc(title)}</h3>${html}<p class="err" id="ferr"></p><div class="row"><button type="button" class="btn ghost" id="fcancel">Batal</button><button class="btn">Simpan</button></div></form>`;
  const f = d.querySelector('form');
  d.showModal(); if (mount) mount(f);
  $('#fcancel').onclick = () => d.close();
  f.onsubmit = async e => {
    e.preventDefault();
    try { await submit(Object.fromEntries(new FormData(f)), f); d.close(); render(); }
    catch (err) { $('#ferr').textContent = err.message; }
  };
}
const opts = (arr, v = x => x.id, l = x => x.name) => arr.map(x => `<option value="${esc(v(x))}">${esc(l(x))}</option>`).join('');

// ---------- Halaman ----------
const PAGES = {
  dashboard: {label: 'Dashboard', title: 'Dashboard', async run() {
    const [d, fc] = await Promise.all([api('/dashboard'), can('manager', 'warehouse') ? api('/forecast?horizon=30') : null]);
    const max = Math.max(1, ...d.production_per_day.map(x => x.count));
    const bars = d.production_per_day.map((x, i) => `<rect x="${10 + i * 22}" y="${110 - x.count / max * 100}" width="14" height="${x.count / max * 100}" rx="3" fill="#4f5b9e"/><text x="${10 + i * 22}" y="124">${x.date.slice(8)}</text>`).join('');
    return `<div class="notice">Selamat datang, <b>${esc(me.full_name)}</b>. Berikut ringkasan aktivitas produksi dan persediaan hari ini.</div>
    <div class="grid g4">
      <div class="card stat"><b>${fmt(d.total_material_kg)} kg</b><span>Total stok bahan baku (satuan kg)</span></div>
      <div class="card stat"><b>${fmt(d.total_product)} unit</b><span>Total produk jadi</span></div>
      <div class="card stat"><b>${d.batches_done} batch</b><span>Produksi selesai</span></div>
      <div class="card stat"><b style="color:var(--warn)">${d.low_count} bahan</b><span>Menipis / habis</span></div></div>
    <div class="grid g2" style="margin-top:14px">
      <div class="card"><h3>Aktivitas produksi (14 hari)</h3><svg viewBox="0 0 320 130" width="100%">${bars}</svg></div>
      <div class="card"><h3>Persediaan terhadap minimum (bahan kg)</h3><ul class="list">${d.stock_vs_min.map(x => `<li><span>${esc(x.name)}</span><b>${x.pct == null ? '-' : x.pct + '%'}</b></li>`).join('')}</ul></div>
      <div class="card"><h3>Notifikasi stok menipis</h3><ul class="list">${d.low_stock.map(x => `<li><span>${esc(x.name)}<br><small>Stok ${fmt(x.stock)} ${esc(x.unit)}, minimum ${fmt(x.min_stock)}</small></span>${pill(x.status)}</li>`).join('') || '<li>Semua stok aman</li>'}</ul></div>
      <div class="card"><h3>Aktivitas terbaru</h3><ul class="list">${d.recent.map(x => `<li><span><b>${esc(x.action)}</b> ${esc(x.item_name)}<br><small>${esc(x.username)} · ${dt(x.created_at)}</small></span><b>${x.change_qty == null ? '' : (x.change_qty > 0 ? '+' : '') + fmt(x.change_qty)}</b></li>`).join('')}</ul></div>
      ${fc ? `<div class="card" style="grid-column:1/-1"><h3>Ringkasan prediksi kebutuhan (30 hari)</h3><ul class="list">${fc.items.filter(i => i.status !== 'Aman').slice(0, 4).map(i => `<li><span>${esc(i.name)}<br><small>Estimasi habis ${i.days_left ? '±' + i.days_left + ' hari' : '>30 hari'} · ${esc(i.recommendation)}</small></span>${pill(i.status)}</li>`).join('') || '<li>Tidak ada bahan berisiko</li>'}</ul></div>` : ''}
    </div>`;
  }},

  produksi: {label: 'Kelola Produksi', title: 'Manajemen Produksi', async run() {
    const o = await api('/production');
    const n = s => o.filter(x => x.status === s).length;
    window._prodActions = true;
    return `<div class="bar"><span class="muted">Kelola batch produksi dan penggunaan bahan baku Lumans Bliss.</span><div>
      <button class="btn ghost" onclick="bomDialog()">Master BOM</button>
      ${can('manager', 'production') ? '<button class="btn" onclick="prodDialog()">+ Tambah Produksi</button>' : ''}</div></div>
    <div class="grid g4" style="margin-bottom:14px"><div class="card stat"><b>${o.length}</b><span>Total batch</span></div><div class="card stat"><b>${n('done')}</b><span>Produksi selesai</span></div><div class="card stat"><b>${n('failed')}</b><span>Gagal (stok kurang)</span></div><div class="card stat"><b>${fmt(o.filter(x => x.status === 'done').reduce((a, x) => a + x.qty, 0))}</b><span>Unit dihasilkan</span></div></div>
    <div class="wrap"><table><tr><th>ID</th><th>Produk</th><th>Jumlah</th><th>Tanggal</th><th>Pembuat</th><th>Status</th><th>Catatan</th></tr>
    ${o.map(x => `<tr><td>${esc(x.code)}</td><td>${esc(x.product_name)}</td><td>${fmt(x.qty)} unit</td><td>${dt(x.created_at)}</td><td>${esc(x.created_by_name)}</td><td>${pill(x.status)}</td><td><small>${esc(x.note)}</small></td></tr>`).join('') || '<tr><td colspan="7">Belum ada produksi</td></tr>'}</table></div>`;
  }},

  inventaris: {label: 'Kelola Inventaris', title: 'Manajemen Inventaris', async run() {
    const kind = window._kind || 'material', q = window._q || '';
    const items = await api(`/inventory?kind=${kind}&q=${encodeURIComponent(q)}`);
    return `<div class="bar"><div><div class="tabs"><button class="${kind === 'material' ? 'on' : ''}" onclick="setKind('material')">Bahan Baku</button><button class="${kind === 'product' ? 'on' : ''}" onclick="setKind('product')">Produk Jadi</button></div>
      <input id="q" placeholder="Cari nama atau kode..." value="${esc(q)}" onchange="window._q=this.value;render()"></div>
      ${can('manager', 'warehouse') ? '<div><button class="btn ghost" onclick="mutDialog(\'in\')">Barang Masuk</button><button class="btn ghost" onclick="mutDialog(\'out\')">Barang Keluar</button><button class="btn" onclick="itemDialog()">+ Tambah Barang</button></div>' : ''}</div>
    <div class="wrap"><table><tr><th>Kode</th><th>Nama</th><th>Kategori</th><th>Satuan</th><th>Stok</th><th>Minimum</th><th>Status</th><th>Terakhir</th></tr>
    ${items.map(i => `<tr><td>${esc(i.code)}</td><td>${esc(i.name)}</td><td>${esc(i.category)}</td><td>${esc(i.unit)}</td><td><b>${fmt(i.stock)}</b></td><td>${fmt(i.min_stock)}</td><td>${pill(i.status)}</td><td><small>${dt(i.updated_at)}</small></td></tr>`).join('') || '<tr><td colspan="8">Tidak ada data</td></tr>'}</table></div>`;
  }},

  opname: {label: 'Stock Opname', title: 'Stock Opname', async run() {
    const o = await api('/stock-opname');
    const n = s => o.filter(x => x.status === s).length;
    return `<div class="bar"><span class="muted">Bandingkan stok fisik gudang dengan data persediaan yang tercatat di sistem.</span>${can('manager', 'warehouse') ? '<button class="btn" onclick="opnameDialog()">+ Mulai Stock Opname</button>' : ''}</div>
    <div class="grid g4" style="margin-bottom:14px"><div class="card stat"><b>${o.length}</b><span>Total diperiksa</span></div><div class="card stat"><b>${n('ok') + n('approved')}</b><span>Sesuai / disetujui</span></div><div class="card stat"><b>${o.filter(x => x.diff !== 0).length}</b><span>Ada selisih</span></div><div class="card stat"><b>${n('pending')}</b><span>Menunggu persetujuan</span></div></div>
    <div class="wrap"><table><tr><th>Barang</th><th>Stok sistem</th><th>Stok fisik</th><th>Selisih</th><th>Status</th><th>Oleh</th><th>Aksi</th></tr>
    ${o.map(x => `<tr><td>${esc(x.item_name)}<br><small>${esc(x.item_code)}</small></td><td>${fmt(x.system_qty)} ${esc(x.unit)}</td><td>${fmt(x.physical_qty)} ${esc(x.unit)}</td><td style="color:${x.diff < 0 ? 'var(--bad)' : x.diff > 0 ? 'var(--ok)' : 'inherit'}"><b>${x.diff > 0 ? '+' : ''}${fmt(x.diff)}</b></td><td>${pill(x.status)}</td><td><small>${esc(x.created_by_name)}<br>${dt(x.created_at)}</small></td>
      <td>${x.status === 'pending' && can('manager') ? `<button class="btn sm ok" onclick="decide(${x.id},true)">Setujui</button> <button class="btn sm bad" onclick="decide(${x.id},false)">Tolak</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="7">Belum ada opname</td></tr>'}</table></div>`;
  }},

  riwayat: {label: 'Riwayat Aktivitas', title: 'Riwayat Aktivitas', async run() {
    const q = window._lq || '', a = window._la || '';
    const logs = await api(`/activity-logs?q=${encodeURIComponent(q)}&action=${encodeURIComponent(a)}`);
    window._logs = logs;
    const acts = ['Barang Masuk', 'Barang Keluar', 'Pemakaian Produksi', 'Hasil Produksi', 'Produksi Gagal', 'Stock Opname', 'Penyesuaian Opname', 'Ubah BOM', 'Login'];
    return `<div class="notice">Audit trail bersifat hanya-baca. Data riwayat tidak dapat diubah atau dihapus (dilindungi di level database).</div>
    <div class="bar"><div><input placeholder="Cari barang, pengguna, keterangan..." value="${esc(q)}" onchange="window._lq=this.value;render()"><select onchange="window._la=this.value;render()"><option value="">Semua aktivitas</option>${acts.map(x => `<option ${x === a ? 'selected' : ''}>${x}</option>`).join('')}</select></div><button class="btn ghost" onclick="exportCsv()">Ekspor CSV</button></div>
    <div class="wrap"><table><tr><th>ID</th><th>Pengguna</th><th>Aktivitas</th><th>Barang</th><th>Sebelum</th><th>Perubahan</th><th>Sesudah</th><th>Waktu</th><th>Keterangan</th></tr>
    ${logs.map(x => `<tr><td>LOG-${x.id}</td><td>${esc(x.username)}</td><td><span class="pill">${esc(x.action)}</span></td><td>${esc(x.item_name)}</td><td>${fmt(x.before_qty)}</td><td><b style="color:${x.change_qty < 0 ? 'var(--bad)' : 'var(--ok)'}">${x.change_qty == null ? '-' : (x.change_qty > 0 ? '+' : '') + fmt(x.change_qty)}</b></td><td>${fmt(x.after_qty)}</td><td><small>${dt(x.created_at)}</small></td><td><small>${esc(x.note)}</small></td></tr>`).join('')}</table></div>`;
  }},

  prediksi: {label: 'Prediksi Kebutuhan Stok', title: 'Prediksi Kebutuhan Stok', async run() {
    const h = window._h || 30, d = await api('/forecast?horizon=' + h), s = d.summary;
    const hist = d.chart.history, fc = d.chart.forecast, all = hist.concat(fc), mx = Math.max(1, ...all) * 1.15;
    const X = i => 40 + i * (600 / (all.length - 1)), Y = v => 190 - v / mx * 170;
    const line = (arr, off) => arr.map((v, i) => `${X(i + off)},${Y(v)}`).join(' ');
    return `<div class="bar"><span class="muted">Analisis data historis produksi dan inventaris untuk memproyeksikan kebutuhan bahan baku.</span><div class="tabs">${[7, 30, 90, 180].map(x => `<button class="${x === h ? 'on' : ''}" onclick="window._h=${x};render()">${x} Hari</button>`).join('')}</div></div>
    <div class="grid g4" style="margin-bottom:14px"><div class="card stat"><b>${fmt(s.total_need_kg)} kg</b><span>Total estimasi kebutuhan (bahan kg)</span></div><div class="card stat"><b>${s.at_risk.length} bahan</b><span>${esc(s.at_risk.slice(0, 3).join(', '))}</span></div><div class="card stat"><b>${d.horizon} hari</b><span>Periode prediksi</span></div><div class="card stat"><b>${fmt(s.recommended_purchase_kg)} kg</b><span>Rekomendasi pengadaan</span></div></div>
    <div class="notice warn">Data riwayat: <b>${s.data_days} hari</b>, ${Math.round(s.simulated_share * 100)}% di antaranya data <b>simulasi</b>. Evaluasi (backtest 7 hari): MAE rata-rata ${s.mae_kg_avg ?? '-'} kg/hari, MAPE rata-rata ${s.mape_avg ?? '-'}%. ${esc(d.note)}</div>
    <div class="grid g2"><div class="card"><h3>Pemakaian harian bahan kg (30 hari terakhir + prediksi)</h3>
      <svg viewBox="0 0 660 215" width="100%"><line x1="40" y1="190" x2="640" y2="190" stroke="#e1e4f2"/><text x="4" y="24">${fmt(mx)} kg</text><text x="4" y="190">0</text>
      <polyline fill="none" stroke="#3b2f7a" stroke-width="2" points="${line(hist, 0)}"/><polyline fill="none" stroke="#4f5b9e" stroke-width="2" stroke-dasharray="5 4" points="${line([hist[hist.length - 1]].concat(fc), hist.length - 1)}"/>
      <line x1="${X(hist.length - 1)}" y1="10" x2="${X(hist.length - 1)}" y2="190" stroke="#9aa0d0" stroke-dasharray="2 3"/><text x="${X(hist.length - 1) - 18}" y="205">Hari ini</text></svg></div>
      <div class="card"><h3>Rekomendasi</h3><ul class="list">${d.items.filter(i => i.status !== 'Aman').map(i => `<li><span><b>${esc(i.name)}</b> (${fmt(i.stock)} ${esc(i.unit)})<br><small>Cukup ${i.days_left ? '±' + i.days_left + ' hari' : '>' + d.horizon + ' hari'}. ${esc(i.recommendation)}</small></span>${pill(i.status)}</li>`).join('') || '<li>Semua bahan aman</li>'}</ul></div></div>
    <h3 style="margin-top:16px">Tabel prediksi kebutuhan</h3><div class="wrap"><table><tr><th>Bahan</th><th>Stok</th><th>Rata-rata/hari</th><th>Estimasi kebutuhan</th><th>Kekurangan</th><th>Habis dalam</th><th>Rekomendasi</th><th>MAE</th><th>MAPE</th></tr>
    ${d.items.map(i => `<tr><td>${esc(i.name)}</td><td>${fmt(i.stock)} ${esc(i.unit)}</td><td>${fmt(i.daily_avg)}</td><td>${fmt(i.need)}</td><td style="color:${i.shortage ? 'var(--bad)' : 'inherit'}">${fmt(i.shortage)}</td><td>${i.days_left ? '±' + i.days_left + ' hari' : '-'}</td><td>${pill(i.status)} <small>${esc(i.recommendation)}</small></td><td>${fmt(i.mae)}</td><td>${i.mape == null ? '-' : i.mape + '%'}</td></tr>`).join('')}</table></div>`;
  }}
};
const MENU = [['dashboard'], ['produksi'], ['inventaris'], ['opname'], ['riwayat'], ['prediksi', 'manager', 'warehouse']];

// ---------- Aksi ----------
window.setKind = k => { window._kind = k; render(); };
window.exportCsv = () => {
  const rows = [['ID', 'Pengguna', 'Aktivitas', 'Barang', 'Sebelum', 'Perubahan', 'Sesudah', 'Waktu', 'Keterangan']].concat(window._logs.map(x => [x.id, x.username, x.action, x.item_name, x.before_qty, x.change_qty, x.after_qty, x.created_at, x.note]));
  const csv = rows.map(r => r.map(v => '"' + String(v ?? '').replace(/"/g, '""') + '"').join(',')).join('\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'})); a.download = 'riwayat-aktivitas.csv'; a.click();
};
window.decide = async (id, approve) => { try { await api(`/stock-opname/${id}/decision`, {method: 'POST', body: {approve}}); toast(approve ? 'Opname disetujui, stok disesuaikan' : 'Opname ditolak'); render(); } catch (e) { toast(e.message); } };
window.mutDialog = async type => { const items = await api('/inventory'); form(type === 'in' ? 'Barang Masuk' : 'Barang Keluar', `<label>Barang<select name="item_id">${opts(items, x => x.id, x => `${x.name} (stok ${fmt(x.stock)} ${x.unit})`)}</select></label><label>Jumlah<input name="qty" type="number" step="any" min="0" required></label><label>Keterangan<input name="note" maxlength="200"></label>`, async d => { await api('/inventory/mutation', {method: 'POST', body: {...d, type, item_id: +d.item_id}}); toast('Mutasi tercatat'); }); };
window.itemDialog = () => form('Tambah Barang', `<label>Kode<input name="code" required></label><label>Nama<input name="name" required></label><label>Kategori<input name="category"></label><label>Satuan<input name="unit" placeholder="kg / pcs / unit" required></label><label>Jenis<select name="kind"><option value="material">Bahan baku</option><option value="product">Produk jadi</option></select></label><label>Stok awal<input name="stock" type="number" step="any" min="0" value="0"></label><label>Stok minimum<input name="min_stock" type="number" step="any" min="0" value="0"></label>`, async d => { await api('/inventory', {method: 'POST', body: d}); toast('Barang ditambahkan'); });
window.opnameDialog = async () => { const items = await api('/inventory'); form('Mulai Stock Opname', `<label>Barang<select name="item_id">${opts(items, x => x.id, x => `${x.name} (sistem: ${fmt(x.stock)} ${x.unit})`)}</select></label><label>Stok fisik hasil hitung<input name="physical_qty" type="number" step="any" min="0" required></label><label>Catatan<input name="note" maxlength="200"></label>`, async d => { const r = await api('/stock-opname', {method: 'POST', body: {...d, item_id: +d.item_id}}); toast(r.status === 'ok' ? 'Stok sesuai' : 'Selisih ditemukan, menunggu persetujuan manajer'); }); };
window.prodDialog = async () => { const items = (await api('/inventory?kind=product')); form('Tambah Produksi', `<label>Produk<select name="product_id">${opts(items)}</select></label><label>Jumlah produksi (unit)<input name="qty" type="number" step="any" min="0" required></label><p class="muted">Bahan baku akan terpotong otomatis sesuai BOM.</p>`, async d => {
  try { await api('/production', {method: 'POST', body: {product_id: +d.product_id, qty: d.qty}}); toast('Produksi selesai, stok diperbarui'); }
  catch (e) { if (e.data && e.data.shortages) { render(); throw new Error('Stok tidak cukup: ' + e.data.shortages.map(s => `${s.material} kurang ${fmt(s.lack)} ${s.unit}`).join('; ')); } throw e; } }); };
window.bomDialog = async () => {
  const [boms, mats] = await Promise.all([api('/bom'), api('/inventory?kind=material')]); const edit = can('manager');
  const draw = f => { const b = boms.find(x => x.product_id == f.product_id.value); const cur = Object.fromEntries(b.materials.map(m => [m.material_id, m.qty_per_unit]));
    f.querySelector('#bomrows').innerHTML = mats.map(m => `<div class="bomrow"><span>${esc(m.name)} <small>/${esc(m.unit)}</small></span><input name="m_${m.id}" type="number" step="any" min="0" value="${cur[m.id] ?? ''}" ${edit ? '' : 'disabled'} placeholder="0"></div>`).join(''); };
  form('Master BOM (jumlah bahan per 1 unit produk)', `<label>Produk<select name="product_id">${opts(boms, x => x.product_id, x => x.product_name)}</select></label><div id="bomrows"></div>${edit ? '' : '<p class="muted">Hanya Manajer yang dapat mengubah BOM.</p>'}`,
    async (d) => { if (!edit) return; const materials = Object.entries(d).filter(([k, v]) => k.startsWith('m_') && +v > 0).map(([k, v]) => ({material_id: +k.slice(2), qty: +v})); await api('/bom', {method: 'POST', body: {product_id: +d.product_id, materials}}); toast('BOM disimpan'); },
    f => { draw(f); f.product_id.onchange = () => draw(f); });
};

// ---------- Router ----------
function logout() { sessionStorage.clear(); token = me = null; show(); }
function show() {
  $('#login').hidden = !!token; $('#app').hidden = !token;
  if (!token) { $('#demoBox').hidden = !['localhost', '127.0.0.1'].includes(location.hostname); return; }
  $('#av').textContent = me.full_name[0]; $('#meName').textContent = me.full_name; $('#meRole').textContent = ROLE[me.role];
  $('#nav').innerHTML = MENU.filter(m => !m[1] || can(...m.slice(1))).map(m => `<a href="#/${m[0]}" data-p="${m[0]}">${PAGES[m[0]].label}</a>`).join('');
  render();
}
async function render() {
  if (!token) return;
  let p = location.hash.replace('#/', ''); if (!PAGES[p] || (p === 'prediksi' && !can('manager', 'warehouse'))) p = 'dashboard';
  document.querySelectorAll('#nav a').forEach(a => a.classList.toggle('on', a.dataset.p === p));
  $('#title').textContent = PAGES[p].title;
  try { $('#view').innerHTML = await PAGES[p].run(); } catch (e) { $('#view').innerHTML = `<div class="notice warn">${esc(e.message)}</div>`; }
}
window.addEventListener('hashchange', render);
$('#logout').onclick = logout;
$('#loginForm').onsubmit = async e => {
  e.preventDefault(); const f = e.target;
  try { const r = await api('/auth/login', {method: 'POST', body: {username: f.username.value, password: f.password.value}}); token = r.token; me = r.user; sessionStorage.setItem('token', token); sessionStorage.setItem('me', JSON.stringify(me)); location.hash = '#/dashboard'; show(); f.reset(); $('#loginErr').textContent = ''; }
  catch (err) { $('#loginErr').textContent = err.message; }
};
document.querySelectorAll('.demo button').forEach(b => b.onclick = () => { const f = $('#loginForm'); f.username.value = b.dataset.u; f.password.value = 'Lumans1234'; });
show();
