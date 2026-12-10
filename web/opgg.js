"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const rows = {decks:null, augments:null};
  const fetching = new Map();
  const grades = {silver:'银',gold:'金',prismatic:'彩'};
  const sorts = {decks:[['','默认'],['top4Rate','前四率'],['winRate','吃鸡率'],['pickRate','登场率'],['avgPlacement','平均名次']], augments:[['','默认'],['name','名称']]};
  const stageButtons = [...$('stage-tabs').querySelectorAll('button')];
  const augmentButtons = [...$('augment-tabs').querySelectorAll('button')];
  const pct = v => v == null ? '—' : `${(v*100).toFixed(2)}%`;
  const decimal = v => v == null ? '—' : v.toFixed(2);
  const norm = s => s.toLowerCase().trim();
  let selected = '', stage = 'final', quality = '', pinError = '';
  const mode = () => $('view').value;
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  function avatar(unit) {
    const n = el('span','avatar',Array.from(unit?.name || '—')[0]);
    n.setAttribute('aria-hidden','true');
    if (!Number.isInteger(unit?.portrait) || unit.portrait < 0 || unit.portrait >= 400) return n;
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns,'svg'), image = document.createElementNS(ns,'image');
    svg.setAttribute('viewBox',`${unit.portrait%20*36} ${Math.floor(unit.portrait/20)*36} 36 36`);
    image.setAttribute('href','/opgg-portraits.webp');
    image.setAttribute('width','720'); image.setAttribute('height','720');
    svg.append(image); n.replaceChildren(svg);
    return n;
  }
  const core = d => d.units.find(u=>u.core && u.items.length) || d.units.find(u=>u.core) || d.units.find(u=>u.items.length) || d.units[0];
  function metric(label,value) {
    const n = el('div','metric'); n.append(el('small','',label),el('b','',value)); return n;
  }
  function tag(text, grade) {
    const n = el('span','tier',text); n.dataset.grade = grade || ''; return n;
  }
  function unitTitle(unit) {return [unit.name,unit.tier ? `${unit.tier} 星` : '', ...unit.items].filter(Boolean).join(' · ');}
  function renderOverview(deck) {
    $('overview').hidden = $('stages').hidden = !deck;
    if (!deck) { $('overview').replaceChildren(); $('stage-content').replaceChildren(); return; }
    const hero = el('div','hero'), name = el('div','hero-name'), title = el('strong','name',deck.name);
    title.title = deck.name;
    name.append(title,el('small','',deck.tier ? `${deck.tier} 级别` : '等级未提供'));
    hero.append(avatar(core(deck)),name);
    const s = deck.stats;
    $('overview').replaceChildren(hero,metric('前四率',pct(s.top4Rate)),metric('吃鸡率',pct(s.winRate)),metric('登场率',pct(s.pickRate)));
    if (stage !== 'final' && !deck[stage]) stage='final';
    for (const b of stageButtons) {
      b.disabled = b.dataset.stage !== 'final' && !deck[b.dataset.stage];
      b.setAttribute('aria-pressed',String(b.dataset.stage===stage));
    }
    const previousBoard = $('stage-content').querySelector('.board');
    const active = stage==='final' ? deck : deck[stage];
    const targets = [];
    if (active.level) targets.push(el('p','subtitle',`${active.level} 人口`));
    const traits = el('div','traits');
    for (const t of active.traits) traits.append(el('span',`trait${t.style > 0?' active':''}`,`${t.size ?? '—'} ${t.name}`));
    if (active.traits.length) targets.push(traits);
    const units = el('div','units');
    for (const u of active.units) {
      const tile = el('span',`unit${u.core?' core':''}`); tile.title=unitTitle(u);
      tile.append(avatar(u),el('span','name',u.name));
      if (u.items.length) tile.append(el('small','',`装${u.items.length}`));
      units.append(tile);
    }
    if (active.units.length) targets.push(units);
    const equipped = active.units.filter(u=>u.items.length);
    if (equipped.length) {
      const summary = el('div','gear');
      for (const u of equipped) {
        const line = el('div','gear-line'); line.append(el('strong','',u.name),el('span','',u.items.join('、'))); summary.append(line);
      }
      targets.push(summary);
    }
    const board = el('details','board'); board.dataset.key = `${deck.id}:${stage}`;
    if (previousBoard?.dataset.key === board.dataset.key) board.open = previousBoard.open;
    const cells = new Map();
    for (const u of active.units) if (u.cell) {
      const k = u.cell.join(','); if (!cells.has(k)) cells.set(k,[]); cells.get(k).push(u);
    }
    const positioned = active.units.filter(u=>u.cell).length;
    board.append(el('summary','',`棋盘站位 · ${positioned}/${active.units.length}`));
    if (positioned) {
      const grid = el('div','cells'); grid.setAttribute('aria-label','OP.GG 提供的站位');
      for (let y=1;y<=4;y++) for (let x=1;x<=7;x++) {
        const at = cells.get(`${x},${y}`) || [], cell = el('div',`cell${at.length?' filled':''}`);
        for (const u of at) {const p=avatar(u);p.title=unitTitle(u);cell.append(p);}
        if (at.length) cell.setAttribute('aria-label',at.map(unitTitle).join('；'));
        grid.append(cell);
      }
      board.append(grid);
    }
    if (positioned < active.units.length) board.append(el('p','subtitle','未提供坐标的弈子只列在上方。'));
    targets.push(board);
    $('stage-content').replaceChildren(...targets);
  }
  function render() {
    const kind = mode(), isDeck = kind==='decks', result = rows[kind];
    $('deck-filters').hidden = $('pick').hidden = !isDeck;
    $('augment-query').hidden = isDeck;
    $('augment-tabs').hidden = $('all-toggle').hidden = isDeck;
    $('detail-toggle').hidden = !isDeck;
    $('official').href='https://op.gg/zh-cn/tft/meta-trends/'+(isDeck?'comps':'augments');
    $('refresh').disabled = fetching.has(kind);
    $('refresh').setAttribute('aria-busy',String(fetching.has(kind)));
    $('status').textContent = pinError || (!result ? (fetching.has(kind) ? '正在读取 OP.GG…' : '无法连接 OP.GG，请点击刷新重试。') : (result.stale ? '刷新失败，正在显示上次获取的数据。' : ''));
    $('list-section').hidden = !result;
    const data = result?.rows || [];
    const time = Date.parse(result?.asOf || '');
    const timeLabel = Number.isFinite(time) ? ' · ' + new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(time) : '';
    $('source').textContent = `OP.GG · 公开数据${timeLabel}`;
    if (!isDeck) {
      renderOverview(null);
      const query = norm($('augment-query').value);
      const filtered = data.filter(a=>(!quality || a.tier===quality) && norm(a.name+' '+a.id).includes(query));
      if ($('sort').value==='name') filtered.sort((a,b)=>a.name.localeCompare(b.name,'zh-CN'));
      const visible = $('show-all').checked || query ? filtered : filtered.slice(0,16);
      $('list-title').textContent = `强化图鉴 ${visible.length}/${filtered.length}`;
      for (const b of augmentButtons) b.setAttribute('aria-pressed',String(b.dataset.tier===quality));
      $('rows').replaceChildren(...(visible.length ? visible.map((a,i)=>row(a,i,false)) : [el('p','empty','未找到对应强化。')]));
      return;
    }
    const oldTier = $('tier').value, tiers = [...new Set(data.map(d=>d.tier).filter(Boolean))];
    $('tier').replaceChildren(new Option('全部梯队',''),...tiers.map(t=>new Option(`${t} 级别`,t)));
    $('tier').value = tiers.includes(oldTier) ? oldTier : '';
    const sets = [...new Set(data.map(d=>d.set).filter(Boolean))];
    $('season').textContent = sets.length===1 ? `S${sets[0]}` : '赛季 —';
    $('season').title = 'OP.GG 提供的赛季标识，不代表国服补丁';
    const query = norm($('deck-query').value), tier = $('tier').value;
    const visible = data.filter(d=>(!tier || d.tier===tier) && norm([d.name,...d.units.map(u=>u.name+' '+u.id),...d.traits.map(t=>t.name)].join(' ')).includes(query));
    const sort = $('sort').value;
    if (sort) visible.sort((a,b)=>a.stats[sort]==null ? (b.stats[sort]==null?0:1) : (b.stats[sort]==null?-1:(sort==='avgPlacement'?1:-1)*(a.stats[sort]-b.stats[sort])));
    const deck = visible.find(d=>d.id===selected) || visible[0];
    if (deck && deck.id !== selected) {selected=deck.id;stage='final';}
    $('pick').replaceChildren(...(visible.length ? visible.map(d=>new Option(d.name,d.id)) : [new Option('暂无阵容','')]));
    $('pick').value = deck?.id || ''; $('pick').disabled = !visible.length;
    renderOverview(deck);
    $('list-title').textContent = `阵容梯队 ${visible.length}`;
    $('rows').replaceChildren(...(visible.length ? visible.map((d,i)=>row(d,i,true)) : [el('p','empty','未找到对应阵容。')]));
  }
  function row(item,i,isDeck) {
    const b=el('button','row'); b.type='button'; b.dataset.id = item.id;
    b.append(el('span','rank',`#${i+1}`),tag(isDeck ? item.tier || '—' : grades[item.tier] || '—',item.tier),avatar(isDeck?core(item):item));
    const info=el('span','rowinfo'), name=el('strong','name',item.name); name.title=item.name;
    info.append(name);
    if (isDeck && $('details').checked) info.append(el('small','',`均名 ${decimal(item.stats.avgPlacement)} · 前四 ${pct(item.stats.top4Rate)}`));
    b.append(info);
    if (isDeck) b.setAttribute('aria-pressed',String(item.id===selected));
    b.onclick = () => {
      if (isDeck) {
        selected=item.id; stage='final'; render();
        [...$('rows').children].find(n=>n.dataset.id===item.id)?.focus({preventScroll:true});
        $('content').scrollTop=0;
      } else {
        $('augment-title').textContent=item.name; $('augment-desc').textContent=item.desc || 'OP.GG 未提供说明。'; $('augment-detail').showModal();
      }
    };
    return b;
  }
  async function api(route, method='GET') {
    const response=await fetch(`/api/opgg/${route}`,{method,headers:{'X-TFT-Desk':'1'},signal:AbortSignal.timeout(26000)});
    if (!response.ok) throw Error();
    return response.json();
  }
  async function load(kind, force=false) {
    if (fetching.has(kind)) return;
    fetching.set(kind,true); render();
    try {
      const result=await api(kind+(force?'?refresh=1':''));
      if (!Array.isArray(result.rows)) throw Error();
      rows[kind]=result;
    } catch {
      if (rows[kind]) rows[kind]={...rows[kind],stale:true};
    } finally {fetching.delete(kind); render();}
  }
  function view() {
    const kind=mode();
    $('sort').replaceChildren(...sorts[kind].map(([value,label])=>new Option(label,value)));
    $('content').scrollTop=0;
    if (!rows[kind]) load(kind); else render();
  }
  $('view').onchange=view;
  $('refresh').onclick=()=>load(mode(),true);
  $('settings').onclick=()=>{const panel=$('options');panel.hidden=!panel.hidden;$('settings').setAttribute('aria-expanded',String(!panel.hidden));};
  $('compact').onchange=()=>document.body.classList.toggle('compact',$('compact').checked);
  $('tier').onchange=$('sort').onchange=$('details').onchange=$('show-all').onchange=render;
  $('deck-query').oninput=$('augment-query').oninput=render;
  $('pick').onchange=()=>{selected=$('pick').value;stage='final';render();};
  for (const b of stageButtons) b.onclick=()=>{stage=b.dataset.stage;render();};
  for (const b of augmentButtons) b.onclick=()=>{quality=b.dataset.tier;render();};
  $('augment-close').onclick=()=>$('augment-detail').close();
  function pinned(state) {$('pin').setAttribute('aria-pressed',String(state));$('pin').title=state?'取消置顶':'始终置顶';}
  api('window').then(({native,pinned:state})=>{ if (native) {$('pin').hidden=false;pinned(state);} }).catch(()=>{});
  $('pin').onclick=async()=>{
    $('pin').disabled=true;
    try {pinned((await api('window/pin','POST')).pinned);pinError='';}
    catch {pinError='无法切换置顶，请重试。';}
    finally {$('pin').disabled=false;render();}
  };
  view();
})();
