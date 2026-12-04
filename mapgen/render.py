"""单文件 HTML 预览：画格子地形、区域边界、物件图标、守军强度标记，带图例、统计和悬停详情。不联网。"""
import html
import json

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>__TITLE__</title>
<style>
  :root { --bg:#f6f4ef; --fg:#222; --muted:#666; --line:#d6d1c4; --panel:#fff; }
  * { box-sizing: border-box; }
  body { margin: 0; font: 14px/1.5 -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--fg); }
  header { padding: 12px 20px; border-bottom: 1px solid var(--line); background: var(--panel); }
  header h1 { font-size: 18px; margin: 0 0 4px; }
  header .meta { color: var(--muted); font-size: 13px; }
  .wrap { display: flex; gap: 16px; padding: 16px 20px; align-items: flex-start; flex-wrap: wrap; }
  .mapbox { position: relative; background: var(--panel); border: 1px solid var(--line); padding: 8px; }
  canvas { display: block; max-width: calc(100vw - 60px); height: auto; cursor: crosshair; }
  .side { flex: 1 1 340px; min-width: 300px; max-width: 520px; display: flex; flex-direction: column; gap: 12px; }
  .card { background: var(--panel); border: 1px solid var(--line); padding: 10px 12px; }
  .card h2 { font-size: 14px; margin: 0 0 8px; }
  .legend { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 3px 8px; font-size: 12px; }
  .legend .it { display: flex; align-items: center; gap: 5px; cursor: pointer; user-select: none; padding: 1px 2px; border-radius: 3px; }
  .legend .it.off { opacity: .3; }
  .legend .it:hover { background: #f0ece2; }
  .sw { display: inline-flex; width: 18px; height: 18px; border-radius: 4px; color: #fff; font-size: 12px; align-items: center; justify-content: center; flex: none; }
  .tsw { display: inline-block; width: 14px; height: 14px; border: 1px solid #0002; vertical-align: -2px; margin-right: 4px; }
  #detail { font-size: 13px; min-height: 120px; white-space: normal; }
  #detail .k { color: var(--muted); }
  #detail table { border-collapse: collapse; margin-top: 4px; }
  #detail td { padding: 1px 6px 1px 0; vertical-align: top; }
  .controls label { margin-right: 10px; font-size: 13px; white-space: nowrap; }
  #tip { position: fixed; pointer-events: none; background: rgba(30,28,24,.92); color: #fff; padding: 6px 8px; font-size: 12px; border-radius: 4px; max-width: 340px; display: none; z-index: 10; }
  section { padding: 0 20px 20px; }
  table.data { border-collapse: collapse; background: var(--panel); font-size: 12.5px; }
  table.data th, table.data td { border: 1px solid var(--line); padding: 3px 7px; text-align: right; }
  table.data th { background: #efebe2; text-align: center; }
  table.data td.l { text-align: left; }
  .ok { color: #1d7a3a; font-weight: 600; } .bad { color: #b3261e; font-weight: 600; }
  .grid2 { display: flex; gap: 16px; flex-wrap: wrap; align-items: flex-start; }
  h3 { font-size: 15px; margin: 18px 0 8px; }
  .tier { display:inline-block; width:10px; height:10px; border-radius:50%; border:1px solid #0006; vertical-align:-1px; margin-right:4px; }
</style>
</head>
<body>
<header>
  <h1>__TITLE__</h1>
  <div class="meta" id="meta"></div>
</header>
<div class="wrap">
  <div class="mapbox">
    <div class="controls" style="margin-bottom:6px">
      <label id="layerBox" style="display:none">图层 <select id="optLayer"><option value="0">地表</option><option value="1">地下</option></select></label>
      <label><input type="checkbox" id="optGround" checked> 地表类型</label>
      <label><input type="checkbox" id="optZone" checked> 区域着色</label>
      <label><input type="checkbox" id="optGuard" checked> 守军标记</label>
      <label><input type="checkbox" id="optWave" checked> 波次标记</label>
      <label><input type="checkbox" id="optPortal" checked> 传送连线</label>
      <label>波次 <select id="optWaveSel"><option value="all">全部</option><option value="0">不分波</option><option value="1">开局</option><option value="2">第二波</option><option value="3">第三波</option></select></label>
    </div>
    <canvas id="cv"></canvas>
  </div>
  <div class="side">
    <div class="card"><h2>悬停详情</h2><div id="detail">把鼠标移到地图上查看格子与物件详情。</div></div>
    <div class="card"><h2>物件图例（点击可隐藏/显示）</h2><div class="legend" id="legend"></div></div>
    <div class="card"><h2>地形与标记</h2><div id="tlegend" style="font-size:12px"></div></div>
  </div>
</div>
<section>
  <div class="grid2">
    <div><h3>物件数量汇总</h3><table class="data" id="sumtab"></table></div>
    <div>
      <h3>自动检查</h3><table class="data" id="checktab"></table>
      <h3>公平检查（fair 模式，四家：B0 / B1 / B2 / B3）</h3><table class="data" id="fairtab"></table>
      <h3>主城最短路程（行动力点）</h3><table class="data" id="disttab"></table>
      <h3>主城到中央中枢（行动力点，忽略守军）</h3><table class="data" id="hubtab"></table>
      <h3>其他统计</h3><div id="misc" style="font-size:13px;max-width:560px"></div>
    </div>
  </div>
</section>
<div id="tip"></div>
<script>
const DATA = __DATA__;
const W = DATA.width, H = DATA.height;
const CS = W > 80 ? 10 : 12;
const TERRAIN_COLOR = {'.':'#d9dfb4', '=':'#ecd9a4', 'f':'#79a463', 'h':'#b39a6e', 'x':'#77726a', '#':'#3e3a34',
  '^':'#6b5a48', '~':'#4a8fd0', '%':'#9cc9ec', 'w':'#2f6fb0', ':':'#c9a978'};
const GROUND_COLOR = {'g':'#a9cf7c', 'd':'#c9b48a', 'l':'#8a4b3c', 's':'#e8d79a', 'n':'#eef2f5', 'm':'#7f9a6a', 'r':'#a89a7c',
  'w':'#2f6fb0', 'u':'#6f6253', 'k':'#3a332c'};
const CLASS_COLOR = {'A':'#2f6db5','B':'#d9822b','C':'#8250c4','D':'#1f9a8a','E':'#c0392b','F':'#c2185b','城镇':'#2b2b2b','野怪':'#7a4b2a','关口':'#111','灵瑞':'#b8960c','水路':'#0b7285','地下':'#6741d9'};
const FAMILY_TINT = ['#e3564a','#3f8fd8','#3dae5b','#d8a92f'];
const TIER_COLOR = {'birth_mine':'#bfe3b0','birth_weak':'#7fcf6a','birth_strong':'#2f9e44','neutral_light':'#f3c93f','neutral_heavy':'#f08c00','center_yuanying':'#e03131','center_huashen':'#7b2cbf','yao_wang':'#c2255c'};
const TIER_LABEL = {'birth_mine':'出生区矿 ≈5','birth_weak':'出生较弱 ≈10.5','birth_strong':'出生较强 ≈17','neutral_light':'中立轻档 17–19','neutral_heavy':'中立重档 ≈60','center_yuanying':'中央元婴 ≈59','center_huashen':'中央化神 ≈316','yao_wang':'妖王坐镇'};
const OT = DATA.legend.object_types;
const hidden = new Set();
const cv = document.getElementById('cv');
const dpr = window.devicePixelRatio || 1;
cv.width = W*CS*dpr; cv.height = H*CS*dpr; cv.style.width = (W*CS)+'px';
const ctx = cv.getContext('2d'); ctx.scale(dpr, dpr);
let LAYER = 0;
const UG = DATA.underground || null;
const lay = () => (LAYER && UG) ? UG : DATA;
const lvOf = o => o.level || 0;
const byCell = {}; DATA.objects.forEach(o => byCell[lvOf(o)+':'+o.x+','+o.y] = o);
const objAt = (x,y) => byCell[LAYER+':'+x+','+y];
const zoneAt = (x,y) => lay().zones[y][x];
const terAt = (x,y) => lay().terrain[y][x];
const groundAt = (x,y) => lay().ground ? lay().ground[y][x] : null;
const zoneName = c => DATA.legend.zones[c];
const pocketCells = new Set(); DATA.pockets.forEach(p => p.inner.forEach(c => pocketCells.add((p.level||0)+':'+c[0]+','+c[1])));
function zoneTint(c) {
  const z = +c; if (z < 4) return FAMILY_TINT[z]; if (z < 8) return '#8a7fb8'; return '#c9a227';
}
function visible(o) {
  if (lvOf(o) !== LAYER) return false;
  if (hidden.has(o.type)) return false;
  const sel = document.getElementById('optWaveSel').value;
  if (sel === 'all') return true;
  if (sel === '0') return !o.wave;
  return String(o.wave) === sel;
}
function draw() {
  const showZone = document.getElementById('optZone').checked;
  const showGround = document.getElementById('optGround').checked;
  ctx.clearRect(0,0,W*CS,H*CS);
  for (let y=0;y<H;y++) for (let x=0;x<W;x++) {
    const t = terAt(x,y), gd = groundAt(x,y);
    const base = (showGround && gd && '.=fhx%:'.includes(t)) ? GROUND_COLOR[gd] : TERRAIN_COLOR[t];
    ctx.fillStyle = base; ctx.fillRect(x*CS,y*CS,CS,CS);
    if (t === '=' || t === ':') { ctx.fillStyle = '#ecd9a4'; ctx.globalAlpha = showGround ? .75 : 1; ctx.fillRect(x*CS+2,y*CS+2,CS-4,CS-4); ctx.globalAlpha = 1; }
    if (t === 'f') { ctx.fillStyle = showGround ? 'rgba(40,70,30,.55)' : '#4f7d3d'; ctx.beginPath(); ctx.moveTo(x*CS+CS/2,y*CS+2); ctx.lineTo(x*CS+CS-3,y*CS+CS-3); ctx.lineTo(x*CS+3,y*CS+CS-3); ctx.fill(); }
    if (t === 'h') { ctx.strokeStyle = showGround ? 'rgba(80,60,30,.7)' : '#7b6440'; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(x*CS+2,y*CS+CS-3); ctx.lineTo(x*CS+CS/2,y*CS+3); ctx.lineTo(x*CS+CS-2,y*CS+CS-3); ctx.stroke(); }
    if (t === 'x') { ctx.fillStyle = '#5b574f'; ctx.fillRect(x*CS+3,y*CS+3,CS-6,CS-6); }
    if (t === '^') { ctx.fillStyle = '#4a3d30'; ctx.beginPath(); ctx.moveTo(x*CS+CS/2,y*CS+1); ctx.lineTo(x*CS+CS-1,y*CS+CS-1); ctx.lineTo(x*CS+1,y*CS+CS-1); ctx.fill(); }
    if (t === '%') { ctx.strokeStyle = '#4a8fd0'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x*CS,y*CS+CS/2); ctx.lineTo(x*CS+CS,y*CS+CS/2); ctx.stroke(); }
    if (showZone && !'#^~w'.includes(t) && !(LAYER && t === 'x')) { ctx.fillStyle = zoneTint(zoneAt(x,y)); ctx.globalAlpha = .10; ctx.fillRect(x*CS,y*CS,CS,CS); ctx.globalAlpha = 1; }
    if (pocketCells.has(LAYER+':'+x+','+y)) { ctx.fillStyle = '#ffffff'; ctx.globalAlpha = .25; ctx.fillRect(x*CS,y*CS,CS,CS); ctx.globalAlpha = 1; }
  }
  // 区域边界
  ctx.strokeStyle = '#111'; ctx.lineWidth = DATA.params.options && DATA.params.options.symmetry === 'fair' ? 1 : 2;
  ctx.globalAlpha = .55;
  ctx.beginPath();
  for (let y=0;y<H;y++) for (let x=0;x<W;x++) {
    const z = zoneAt(x,y);
    if (x+1<W && zoneAt(x+1,y)!==z) { ctx.moveTo((x+1)*CS,y*CS); ctx.lineTo((x+1)*CS,(y+1)*CS); }
    if (y+1<H && zoneAt(x,y+1)!==z) { ctx.moveTo(x*CS,(y+1)*CS); ctx.lineTo((x+1)*CS,(y+1)*CS); }
  }
  ctx.stroke(); ctx.globalAlpha = 1;
  // 区域名
  ctx.font = 'bold 15px sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  (LAYER ? [] : DATA.zone_info).forEach(zi => {
    let sx=0, sy=0, n=0;
    for (let y=0;y<H;y++) for (let x=0;x<W;x++) if (zoneAt(x,y)===zi.char) { sx+=x; sy+=y; n++; }
    const label = zi.id + (zi.lineage ? ' '+zi.lineage : '') + (zi.element ? ' '+zi.element : '');
    // 出生区标签上移避开主城；中央区标签放到中枢上方
    const lx = (sx/n+.5)*CS, ly = (sy/n+.5)*CS - (zi.kind === 'birth' ? 3*CS : zi.kind === 'center' ? (DATA.hub.radius+2)*CS : 0);
    ctx.fillStyle = 'rgba(255,255,255,.7)'; ctx.fillText(label, lx+1, ly+1);
    ctx.fillStyle = '#222'; ctx.fillText(label, lx, ly);
  });
  // 中央中枢外框
  const hb = DATA.hub.bounds; ctx.strokeStyle = '#c9a227'; ctx.lineWidth = 2;
  if (!LAYER) ctx.strokeRect(hb[0]*CS-1, hb[1]*CS-1, (hb[2]-hb[0]+1)*CS+2, (hb[3]-hb[1]+1)*CS+2);
  // 关口
  ctx.strokeStyle = '#fff'; ctx.lineWidth = 2;
  (LAYER ? [] : DATA.connections).forEach(c => { const [a,b] = c.gate; ctx.beginPath(); ctx.moveTo((a[0]+.5)*CS,(a[1]+.5)*CS); ctx.lineTo((b[0]+.5)*CS,(b[1]+.5)*CS); ctx.stroke(); });
  if (document.getElementById('optPortal').checked && !LAYER) {
    ctx.save(); ctx.setLineDash([5,4]); ctx.strokeStyle = '#c2185b'; ctx.lineWidth = 1.5; ctx.globalAlpha = .8;
    DATA.portals.forEach(p => { const [a,b] = p.ends; ctx.beginPath(); ctx.moveTo((a[0]+.5)*CS,(a[1]+.5)*CS); ctx.lineTo((b[0]+.5)*CS,(b[1]+.5)*CS); ctx.stroke(); });
    ctx.restore();
  }
  // 地下通道两端：当前层的一端画黄圈
  if (UG) {
    ctx.save(); ctx.strokeStyle = '#ffd400'; ctx.lineWidth = 2;
    UG.passages.forEach(p => { const c = LAYER ? p.underground : p.surface; ctx.beginPath(); ctx.arc((c[0]+.5)*CS, (c[1]+.5)*CS, CS*0.9, 0, Math.PI*2); ctx.stroke(); });
    ctx.restore();
  }
  const showGuard = document.getElementById('optGuard').checked, showWave = document.getElementById('optWave').checked;
  DATA.objects.forEach(o => {
    if (!visible(o)) return;
    const meta = OT[o.type]; const px = o.x*CS, py = o.y*CS;
    ctx.fillStyle = CLASS_COLOR[meta.class] || '#444';
    if (o.type === 'town' && o.zone.startsWith('B')) ctx.fillStyle = FAMILY_TINT[+o.zone[1]];
    ctx.beginPath(); ctx.roundRect ? ctx.roundRect(px+.5,py+.5,CS-1,CS-1,3) : ctx.rect(px+.5,py+.5,CS-1,CS-1); ctx.fill();
    if (o.formation_lineage || o.adventure_id === 15) { ctx.strokeStyle = '#ffd400'; ctx.lineWidth = 2; ctx.stroke(); }
    ctx.fillStyle = '#fff'; ctx.font = (CS-3)+'px sans-serif'; ctx.textAlign='center'; ctx.textBaseline='middle';
    ctx.fillText(o.formation_lineage ? '阵' : meta.glyph, px+CS/2, py+CS/2+.5);
    if (showGuard && o.guard) {
      ctx.fillStyle = TIER_COLOR[o.guard.tier] || '#000'; ctx.strokeStyle = '#000'; ctx.lineWidth = .8;
      ctx.beginPath(); ctx.arc(px+CS-2, py+2, 2.6, 0, Math.PI*2); ctx.fill(); ctx.stroke();
    }
    if (showWave && o.wave && o.wave > 1) {
      ctx.fillStyle = '#000'; ctx.fillRect(px, py+CS-6, 6, 6);
      ctx.fillStyle = '#fff'; ctx.font = 'bold 6px sans-serif'; ctx.fillText(String(o.wave), px+3, py+CS-2.6);
    }
  });
}
function esc(s) { return String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
function fmtUnits(us) { return (us||[]).map(u => u.realm+u.name+' '+u.count).join('、'); }
function fmtReward(r) {
  if (!r) return '';
  if (r.choose_one) return '二选一：' + r.choose_one.map(x => Object.entries(x).map(([k,v]) => k+' '+(Array.isArray(v)?v.join('/'):v)).join(' ')).join(' 或 ');
  const parts = [];
  if (r.grade) parts.push(r.grade + (r.slot ? '（'+r.slot+'）' : ''));
  if (r.artifact) parts.push('另得'+r.artifact+'色法宝 1 件');
  if (r.amount) parts.push((r.resource||'')+' '+r.amount+' 份（'+(r.element||'')+'）');
  if (r.hero) parts.push(r.hero+'英雄（'+r.realm+'，'+r.lineage+'）');
  if (r.first_clear) parts.push('首通：'+r.first_clear);
  if (r.drop) parts.push(r.drop);
  return parts.join('；');
}
function describe(o) {
  const rows = [];
  const add = (k,v) => { if (v !== undefined && v !== null && v !== '') rows.push('<tr><td class="k">'+k+'</td><td>'+v+'</td></tr>'); };
  add('编号', esc(o.id)); add('类别', esc(o.class+' 类'));
  add('位置', esc(o.zone+' ('+o.x+', '+o.y+')'));
  if (o.adventure_name) add('奇遇', '#'+o.adventure_id+' '+esc(o.adventure_name));
  if (o.formation) add('阵图', esc(o.formation + (o.formation_lineage ? '（'+o.formation_lineage+'）':'')));
  if (o.lineage) add('流派', esc(o.lineage)); if (o.name_detail) add('名称', esc(o.name_detail));
  if (o.element) add('五行', esc(o.element + (o.resource ? '（'+o.resource+'）':'')));
  if (o.species) add('物种', esc(o.species + (o.realm ? '（'+o.realm+'）':'')));
  add('波次', o.wave ? (o.wave===1?'开局':'第'+o.wave+'波（R'+o.wave_round+'）') : (OT[o.type].one_time ? '' : '不分波'));
  if (o.realm_gate) add('境界门槛', esc('主英雄 '+o.realm_gate));
  if (o.open_round) add('开放', 'R'+o.open_round);
  if (o.guard) {
    const g = o.guard;
    let s = esc(g.label)+'，等效战力 <b>'+g.power+'</b><br>'+esc(fmtUnits(g.units));
    if (g.head) s += '<br>头目：'+esc(g.head.name+'（'+g.head.realm+(g.head.escort?'，护卫 '+g.head.escort:'')+'）');
    if (g.power_note) s += '<br><span class="k">'+esc(g.power_note)+'</span>';
    add('守军', s);
  } else add('守军', '无');
  add('奖励', esc(fmtReward(o.reward)));
  if (o.bounty) add('悬赏', esc(o.bounty.kind+'：'+o.bounty.need+' → '+o.bounty.reward+(o.bounty.target?'（目标 '+o.bounty.target+'）':'')));
  if (o.lairs) o.lairs.forEach(l => add(l.name, esc(l.rotation.map(r => 'R'+r.round+' '+r.boss).join('，'))));
  if (o.portal_to) add('传送到', esc('('+o.portal_to.join(', ')+')'));
  if (o.gate) add('关口', esc(o.gate.between.join(' – ')));
  if (o.info) add('说明', esc(o.info));
  if (o.mid) add('摆放', '到两侧主城路程相等');
  return '<b>'+esc(o.name)+'</b><table>'+rows.join('')+'</table>';
}
function cellInfo(x,y) {
  const t = terAt(x,y); const lt = DATA.legend.terrain[t]; const gd = groundAt(x,y);
  const gn = gd && DATA.legend.ground ? '（'+DATA.legend.ground[gd].name+'）' : '';
  return esc((LAYER ? '地下 · ' : '')+zoneName(zoneAt(x,y))+' ('+x+', '+y+') · '+lt.name+gn+(lt.cost?'，费用 '+lt.cost:''));
}
const tip = document.getElementById('tip'), detail = document.getElementById('detail');
cv.addEventListener('mousemove', e => {
  const r = cv.getBoundingClientRect();
  const x = Math.floor((e.clientX - r.left) / r.width * W), y = Math.floor((e.clientY - r.top) / r.height * H);
  if (x<0||y<0||x>=W||y>=H) return;
  const o = objAt(x,y);
  const html = (o && visible(o)) ? describe(o) + '<div class="k" style="margin-top:4px">'+cellInfo(x,y)+'</div>' : cellInfo(x,y);
  detail.innerHTML = html;
  tip.innerHTML = (o && visible(o)) ? '<b>'+esc(o.name)+'</b> '+esc(o.id)+(o.guard?'<br>守军 '+o.guard.power:'')+(o.wave&&o.wave>1?'<br>第'+o.wave+'波':'') : cellInfo(x,y);
  tip.style.display = 'block'; tip.style.left = (e.clientX+14)+'px'; tip.style.top = (e.clientY+12)+'px';
});
cv.addEventListener('mouseleave', () => tip.style.display = 'none');
['optZone','optGround','optGuard','optWave','optPortal','optWaveSel'].forEach(id => document.getElementById(id).addEventListener('change', draw));
if (UG) {
  document.getElementById('layerBox').style.display = '';
  if (/layer=1/.test(location.hash)) { LAYER = 1; document.getElementById('optLayer').value = '1'; }   // preview.html#layer=1 直接看地下
}
document.getElementById('optLayer').addEventListener('change', e => { LAYER = +e.target.value; draw(); });
// 图例
const counts = {}; DATA.objects.forEach(o => counts[o.type] = (counts[o.type]||0)+1);
const leg = document.getElementById('legend');
Object.entries(OT).forEach(([k,m]) => {
  if (!counts[k]) return;
  const d = document.createElement('div'); d.className = 'it';
  d.innerHTML = '<span class="sw" style="background:'+(CLASS_COLOR[m.class]||'#444')+'">'+m.glyph+'</span>'+esc(m.name)+' <span class="k" style="color:#888">'+counts[k]+'</span>';
  d.onclick = () => { hidden.has(k) ? hidden.delete(k) : hidden.add(k); d.classList.toggle('off'); draw(); };
  leg.appendChild(d);
});
const tl = document.getElementById('tlegend');
tl.innerHTML = Object.entries(DATA.legend.terrain).map(([c,t]) => '<span style="white-space:nowrap;margin-right:10px"><span class="tsw" style="background:'+TERRAIN_COLOR[c]+'"></span>'+esc(t.name)+(t.cost?'（'+t.cost+'）':'')+'</span>').join(' ')
  + (DATA.legend.ground ? '<div style="margin-top:6px">地表类型（勾选“地表类型”时平地、林地、山地按地表上色）：' + Object.entries(DATA.legend.ground).map(([c,t]) => '<span style="white-space:nowrap;margin-right:8px"><span class="tsw" style="background:'+GROUND_COLOR[c]+'"></span>'+esc(t.name)+'</span>').join(' ') + '</div>' : '')
  + '<div style="margin-top:6px">守军强度（右上角圆点）：' + Object.entries(TIER_LABEL).map(([k,v]) => '<span style="white-space:nowrap;margin-right:8px"><span class="tier" style="background:'+TIER_COLOR[k]+'"></span>'+v+'</span>').join(' ') + '</div>'
  + '<div style="margin-top:6px">金色方框 = 中央中枢（正中心首领双巢，四个元婴禁制内室）；黄框“阵”= 阵图奇遇；左下角黑底数字 = 第二/三波；白线 = 关口；粉色虚线 = 传送阵；浅色 3×3 = 禁制密室 / 石室。物件类别颜色：'
  + Object.entries(CLASS_COLOR).map(([k,v]) => '<span style="white-space:nowrap;margin-right:6px"><span class="tsw" style="background:'+v+'"></span>'+k+'</span>').join(' ') + '</div>';
// 元信息
document.getElementById('meta').textContent = 'seed ' + DATA.seed + ' · 第 ' + (DATA.attempt + 1) + ' 次尝试通过 · ' + DATA.width + '×' + DATA.height + ' · 开局流派 ' + DATA.params.lineages.map((l,i) => 'B'+i+' '+l.lineage+'('+l.element+')').join('，') + ' · 物件 ' + DATA.objects.length + ' 个';
// 汇总表
const st = document.getElementById('sumtab');
let h = '<tr><th>物件</th><th>类</th><th>B0</th><th>B1</th><th>B2</th><th>B3</th><th>Z0</th><th>Z1</th><th>Z2</th><th>Z3</th><th>中央</th><th>合计</th><th>预算</th></tr>';
DATA.summary.by_type.forEach(r => {
  const okb = r.budget == null ? '' : (Math.abs(r.total - r.budget) <= r.tolerance ? 'ok' : 'bad');
  h += '<tr><td class="l">'+esc(r.name)+'</td><td>'+esc(r.class)+'</td>'+r.birth.map(v=>'<td>'+v+'</td>').join('')+r.neutral.map(v=>'<td>'+v+'</td>').join('')+'<td>'+r.center+'</td><td><b>'+r.total+'</b></td><td class="'+okb+'">'+(r.budget==null?'—':r.budget+(r.tolerance?'±'+r.tolerance:''))+'</td></tr>';
});
st.innerHTML = h;
document.getElementById('checktab').innerHTML = '<tr><th>检查</th><th>结果</th><th>说明</th></tr>' + DATA.checks.map(c => '<tr><td class="l">'+esc(c.name)+'</td><td class="'+(c.ok?'ok':'bad')+'">'+(c.ok?'通过':'失败')+'</td><td class="l" style="max-width:520px">'+esc(c.detail)+'</td></tr>').join('');
const FR = DATA.fairness;
document.getElementById('fairtab').innerHTML = FR ? '<tr><th>检查项</th><th>四家数值</th><th>最大/最小</th><th>结果</th></tr>' + FR.rows.map(r => '<tr><td class="l">'+esc(r.name)+'</td><td>'+r.values.join(' / ')+'</td><td>'+r.ratio.toFixed(3)+'</td><td class="'+(r.ok?'ok':'bad')+'">'+(r.ok?'≤ ×':'超出 ×')+(r.tolerance||FR.tolerance)+'</td></tr>').join('') : '<tr><td>rotational 模式：四家按旋转对称，逐格、逐物件一致</td></tr>';
document.getElementById('disttab').innerHTML = '<tr><th>主城</th><th>流派</th><th>右邻中立区</th><th>左邻中立区</th><th>中央区</th></tr>' + DATA.town_distances.map(r => '<tr><td>'+r.family+'</td><td>'+esc(r.lineage)+'</td><td>'+r.right_neutral_zone+'：'+r.right_neutral+'</td><td>'+r.left_neutral_zone+'：'+r.left_neutral+'</td><td>'+r.center+'</td></tr>').join('');
const HF = DATA.hub.family_distances, HK = Object.keys(HF[0]).filter(k => k !== 'family');
const HN = {boss_lair: '首领双巢', seal_gates: '元婴禁制 ×4'};
document.getElementById('hubtab').innerHTML = '<tr><th>主城</th>' + HK.map(k => '<th>'+esc(HN[k]||k)+'</th>').join('') + '</tr>'
  + HF.map(r => '<tr><td>'+r.family+'</td>' + HK.map(k => '<td>'+(Array.isArray(r[k]) ? r[k].join(' / ') : r[k])+'</td>').join('') + '</tr>').join('');
const S = DATA.summary;
document.getElementById('misc').innerHTML =
  '<p><b>一次性内容分波：</b>'+esc(Object.entries(S.one_time_by_wave).map(([k,v]) => k+' '+v).join('，'))+'</p>'
  + '<p><b>阵图（含出生区保底）：</b>'+esc(Object.entries(S.formations).map(([k,v]) => k+' '+v).join('，'))+'</p>'
  + '<p><b>奇遇编号分布：</b>'+esc(Object.entries(S.adventures).map(([k,v]) => k+' '+v).join('，'))+'</p>'
  + '<p><b>守军档位：</b>'+esc(Object.entries(S.guard_tiers).map(([k,v]) => (TIER_LABEL[k]||k)+' '+v).join('，'))+'</p>'
  + (DATA.water ? '<p><b>水域：</b>水面 '+(DATA.water.ratio*100).toFixed(1)+'%；渡口 '+DATA.water.ferries.length+' 个（'+esc(DATA.water.ferries.map(f => f.zone).join('、'))+'）；海路守军 '+DATA.water.sea_guards.length+' 支；小岛 '+DATA.water.islands.length+' 个'+(DATA.water.split_zones.length ? '；被海峡切开的中立区 '+esc(DATA.water.split_zones.join('、')) : '')+'（渡口、海路守军、小岛内容不计入预算；每岛1建筑及1–2小物件）</p>' : '')
  + (UG ? '<p><b>地下层：</b>洞穴 '+UG.caves.length+' 个、地下通道 '+UG.passages.length+' 对；挪到地下 '+esc(Object.entries(UG.moved).map(([k,v]) => k+' '+v).join('，'))+'（用地图上方的“图层”切换地表 / 地下，黄圈 = 地下通道）</p>' : '')
  + (DATA.unused_yao_wang.length ? '<p><b>本局未出场妖王：</b>'+esc(DATA.unused_yao_wang.join('、'))+'（#18 祸水东引第一版未放）</p>' : '')
  + (DATA.warnings.length ? '<p><b>提示：</b>'+esc(DATA.warnings.join('；'))+'</p>' : '');
draw();
</script>
</body>
</html>
"""


def render_html(result):
    data = json.dumps(result, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    title = "%s · seed %s" % (result["title"], result["seed"])
    return TEMPLATE.replace("__TITLE__", html.escape(title)).replace("__DATA__", data)
