"use strict";
const $ = id => document.getElementById(id);
const phases = {Frontend:'客户端首页', SoloMode:'单人大厅', SocialMode:'组队大厅', Matchmaking:'匹配中'};
const dt = new Intl.DateTimeFormat('zh-CN', {dateStyle:'short',timeStyle:'short'});
const svg = 'http://www.w3.org/2000/svg';
let snapshot = null, memberIndex = 0, selectedQueue = 'all', activeView = 'history', busy = false;
const views = ['history','lobby','automation','tools'];
let historyKey = '', selectedPlacement = 'all', searchedMember = null;
const playerTabs = new Map(), closedMembers = new Set();
function playerKey(m) { return JSON.stringify([m.name,m.profile?.tag || '']); }
function selectedPlayer() { return searchedMember || ((roomState?.membersRevision === snapshot?.membersRevision) ? snapshot?.members?.[memberIndex] : null); }
function displayedGames() { return (selectedPlayer()?.history || []).filter(g => (selectedQueue === 'all' || String(g.queue) === selectedQueue) && (selectedPlacement === 'all' || (selectedPlacement === 'top4' && g.placement <= 4) || (selectedPlacement === 'win' && g.placement === 1) || (selectedPlacement === 'bottom4' && g.placement > 4))); }
let rosterKey = '', roomState = null, roomEpoch = 0, roomTimer;

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = String(text);
  return node;
}
function date(ms) { return ms ? dt.format(ms) : '未知时间'; }
function initial(name) { return Array.from(name || '弈')[0]; }
function metric(label, value, desc) {
  const card = el('div','metric');
  card.append(el('span','',label),el('b','',value ?? '—'));
  if (desc) card.append(el('small','',desc));
  return card;
}
function portrait(unit, stars = false) {
  const tile = el('span','portrait');
  tile.title = [unit.name, unit.tier ? `${unit.tier} 星` : '', ...unit.items].filter(Boolean).join(' · ');
  if (Number.isInteger(unit.portrait) && unit.portrait >= 0 && unit.portrait < 400) {
    const x = unit.portrait % 20 * 36, y = Math.floor(unit.portrait / 20) * 36;
    const frame = document.createElementNS(svg,'svg');
    frame.setAttribute('viewBox',`${x} ${y} 36 36`);
    frame.setAttribute('aria-hidden','true');
    const img = document.createElementNS(svg,'image');
    img.setAttribute('href','/portraits.webp');
    img.setAttribute('width','720');
    img.setAttribute('height','720');
    frame.append(img);
    tile.append(frame);
  } else {
    tile.append(el('span','initial',initial(unit.name)));
  }
  if (stars && unit.tier > 1) tile.append(el('span','tier',`★${unit.tier}`));
  return tile;
}
function strip(units, limit = 10) {
  const list = el('span','unit-strip');
  for (const unit of units.slice(0,limit)) list.append(portrait(unit,true));
  if (units.length > limit) list.append(el('span','overflow-label',`+${units.length-limit}`));
  return list;
}
function resultClass(placement) {
  return placement === 1 ? 'win' : placement <= 4 ? 'good' : 'low';
}
function playedUnits(history) {
  const counts = new Map();
  for (const match of history) {
    const units = match.participants.find(p => p.queried)?.units || [];
    const unique = new Map(units.map(unit => [unit.name,unit]));
    for (const [name,unit] of unique) {
      if (!counts.has(name)) counts.set(name,{unit,count:0});
      counts.get(name).count++;
    }
  }
  return [...counts.values()].sort((a,b)=>b.count-a.count).slice(0,6);
}
// Layout adapted from League Akari v1.5.1 PlayerInfoCard (MIT, Hanxven).
function rosterCard(member, index) {
  const {name,role,isSelf,error,history,summary,profile={}} = member;
  const card = el('article','roster-card');
  card.setAttribute('aria-label',name);
  const header = el('button','roster-open');
  header.type = 'button';
  header.title = `查看 ${name} 的战绩`;
  header.setAttribute('aria-label',header.title);
  const avatar = el('span','roster-avatar',initial(name));
  avatar.setAttribute('aria-hidden','true');
  const identity = el('span','roster-identity');
  const display = el('span','roster-display');
  display.append(el('strong','roster-name',name));
  if (profile.tag) display.append(el('span','roster-tag',`#${profile.tag}`));
  const detail = el('small','muted',[profile.level ? `Lv.${profile.level}` : '',isSelf && role !== '本人' ? '我' : '',role].filter(Boolean).join(' · '));
  if (profile.level) detail.classList.add('roster-level');
  identity.append(display,detail);
  const arrow = el('span','roster-arrow','›');
  arrow.setAttribute('aria-hidden','true');
  header.append(avatar,identity,arrow);
  header.addEventListener('click',()=>selectMember(index,true));
  const top = el('div','roster-top');
  top.append(header);
  card.append(top);
  if (role === '房主') card.classList.add('roster-leader');
  if (!history.length) {
    card.append(el('p','roster-empty muted',error ? '战绩暂不可读' : '暂无战绩'));
    return card;
  }

  const stats = el('div','roster-stats');
  stats.setAttribute('aria-label',`最近 ${summary.count} 局统计`);
  for (const [label,value] of [
    ['前四率',`${(summary.top4 * 100 / summary.count).toFixed(0)}%`],
    ['平均名次',summary.average.toFixed(2)],
    ['吃鸡率',`${(summary.wins * 100 / summary.count).toFixed(0)}%`]
  ]) {
    const stat = el('div','roster-stat');
    stat.append(el('strong','',value),el('small','',label));
    stats.append(stat);
  }
  top.append(stats);
  const common = playedUnits(history);
  if (common.length) {
    const group = el('div','roster-common');
    group.append(el('span','muted','常见弈子'));
    for (const {unit,count} of common) {
      const tile = portrait(unit);
      tile.title = `${unit.name} · 出现于 ${count}/${summary.count} 局`;
      tile.setAttribute('role','img');
      tile.setAttribute('aria-label',tile.title);
      tile.classList.add('roster-unit');
      group.append(tile);
    }
    top.append(group);
  }
  const recent = el('div','roster-recent');
  recent.append(el('h3','roster-recent-heading',`最近 ${Math.min(7,history.length)} 局 · 共 ${summary.count} 局`));
  history.slice(0,7).forEach((match,matchIndex)=>{
    const row = el('button',`roster-recent-row ${resultClass(match.placement)}`);
    row.type = 'button';
    row.dataset.matchIndex = String(matchIndex);
    const player = match.participants.find(p=>p.queried);
    const units = player?.units || [];
    const meta = el('span','roster-match-meta'), board = el('span','roster-board'), lineup = el('span','roster-lineup');
    meta.append(el('strong','',match.mode),el('small','',date(match.at)));
    for (const unit of units) {
      const slot = el('span','roster-board-unit');
      slot.append(portrait(unit,true),el('span','roster-unit-name',unit.name));
      if (unit.items.length) slot.append(el('span','roster-unit-items','▪'.repeat(unit.items.length)));
      slot.title = [unit.name,unit.tier ? `${unit.tier} 星` : '',...unit.items].filter(Boolean).join(' · ');
      lineup.append(slot);
    }
    if (!units.length) lineup.append(el('span','muted','此局未返回阵容'));
    board.append(lineup);
    const traits = [player?.level ? `人口 ${player.level}` : '', ...(player?.traits || []).map(t=>`${t.name}${t.size ? ' '+t.size : ''}`)].filter(Boolean);
    if (traits.length) board.append(el('small','roster-board-traits',traits.join(' · ')));
    row.setAttribute('aria-label',`${name}，${match.mode}，第 ${match.placement} 名，${date(match.at)}，${units.map(u=>u.name).join('、')}，查看结算`);
    row.append(el('strong','roster-place',`#${match.placement}`),meta,board,el('span','roster-arrow','›'));
    row.addEventListener('click',()=>{
      selectedQueue = selectedPlacement = 'all';
      selectMember(index,false);
      const detail = $('matches').children[member.history.indexOf(match)];
      if (!detail) return;
      detail.open = true;
      detail.querySelector('summary').focus({preventScroll:true});
      detail.scrollIntoView({block:'nearest'});
    });
    recent.append(row);
  });
  card.append(recent);
  return card;
}
function motion(node, frames, duration = 240) {
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return node.animate(frames, {duration, easing:'cubic-bezier(.19,1,.22,1)'});
  }
}
function animateDetails(node, heading) {
  let running;
  heading.addEventListener('click', e => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const content = node.children[1];
    if (!node.open || !content) return;
    e.preventDefault();
    if (running) { running.cancel(); running = null; return; }
    const a = motion(content,[{height:`${content.getBoundingClientRect().height}px`,opacity:1},{height:'0px',opacity:0}],200);
    if (!a) {node.open = false; return;}
    running = a;
    content.classList.add('animating-detail');
    a.oncancel = () => content.classList.remove('animating-detail');
    a.onfinish = () => { node.open = false; running = null; content.classList.remove('animating-detail'); };
  });
  node.addEventListener('toggle', () => {
    const body = node.children[1];
    if (node.open && body) motion(body,[{opacity:0,transform:'translateY(-5px)'},{opacity:1,transform:'translateY(0)'}],200);
  });
}
function go(view) {
  const previous = activeView;
  activeView = view;
  for (const id of views) {
    $(`view-${id}`).hidden = id !== view;
    if (id === view) $(`nav-${id}`).setAttribute('aria-current','page');
    else $(`nav-${id}`).removeAttribute('aria-current');
  }
  if (previous !== view) {
    $('main').scrollTop = 0;
    motion($(`view-${view}`),[{opacity:0,transform:'translateY(12px)'},{opacity:1,transform:'translateY(0)'}],300);
  }
  renderTabs(roomState?.membersRevision === snapshot?.membersRevision ? snapshot?.members || [] : []);
  document.dispatchEvent(new Event('desk:view'));
}
function selectMember(i, focus) {
  if (memberIndex !== i || searchedMember) selectedQueue = selectedPlacement = 'all';
  searchedMember = null;
  memberIndex = i;
  if (snapshot?.members?.[i]) closedMembers.delete(playerKey(snapshot.members[i]));
  go('history');
  render();
  if (focus) $('members').querySelector('.member[aria-pressed=true]')?.focus();
}
function showEmpty(text) { $('empty').textContent = text; $('empty').hidden = !text; }
function render() {
  const data = roomState || snapshot || {}, party = data.party || {};
  const pending = data.membersRevision !== snapshot?.membersRevision;
  const members = pending ? [] : (snapshot?.members || []);
  $('status').dataset.connected = String(Boolean(data.connected));
  $('status').textContent = data.connected ? '已连接' : '未连接';
  $('checked').textContent = data.checkedAt ? `读取于 ${date(data.checkedAt)}` : '';
  $('lobby-mode').textContent = $('mode').textContent = party.mode || (party.queue ? `队列 ${party.queue}` : '未选择队列');
  $('lobby-phase').textContent = $('phase').textContent = data.connected ? `${phases[party.phase] || '大厅状态未知'}${party.queue ? ' · '+party.queue : ''}` : '请登录云顶独立客户端';
  $('roster-note').textContent = party.quality === 'snapshot' ? `小队 ${party.count} 人` : '此时没有已核实的组队名单。';
  if (!members[memberIndex]) memberIndex = 0;
  renderTabs(members);
  const team = party.quality === 'snapshot' ? members : [];
  const nextRosterKey = JSON.stringify([data.membersRevision,party.quality,team.map(m=>[m.name,m.profile,m.role,m.error,m.history])]);
  if (nextRosterKey !== rosterKey) {
    rosterKey = nextRosterKey;
    if (team.length) $('roster').replaceChildren(...team.map(rosterCard));
    else $('roster').replaceChildren(el('p','roster-empty muted',party.quality === 'snapshot' ? '正在读取成员资料…' : '当前没有已核实的小队成员'));
  }
  const member = selectedPlayer(), games = member?.history || [];
  const options = new Map(games.map(g => [String(g.queue),g.mode]));
  if (party.queue) options.set(String(party.queue),`${party.mode || `队列 ${party.queue}`}（当前）`);
  if (selectedQueue !== 'all' && !options.has(selectedQueue)) selectedQueue = 'all';
  if (!games.some(g=>selectedPlacement==='all'||selectedPlacement==='top4'&&g.placement<=4||selectedPlacement==='win'&&g.placement===1||selectedPlacement==='bottom4'&&g.placement>4)) selectedPlacement='all';
  const select = $('queue');
  select.replaceChildren(new Option('全部队列','all'),...Array.from(options,([k,v])=>new Option(v,k)));
  select.value = selectedQueue; select.disabled = !games.length;
  $('placement').disabled = !games.length;
  $('placement').value = selectedPlacement;
  $('profile-image').textContent = initial(member?.name);
  $('history-title').textContent = member?.name || '棋手战绩';
  $('history-tag').textContent = member?.profile?.tag ? `#${member.profile.tag}` : '';
  $('history-level').textContent = member?.profile?.level != null ? `Lv. ${member.profile.level}` : '';
  $('freshness').textContent = games.length ? `${member.isSelf ? '本人' : member.role || '棋手'} · 最新记录 ${date(games[0].at)}` : '暂无已核实的对局';
  const filtered = displayedGames();
  const n = filtered.length, top4 = filtered.filter(g=>g.placement<=4).length, wins = filtered.filter(g=>g.placement===1).length;
  const percent = score => n ? `${(score*100/n).toFixed(0)}%` : '';
  $('visible-count').textContent = `${n} / ${games.length} 局`;
  $('metrics').replaceChildren(metric('场次',member && !member.error ? n : null),
    metric('平均名次',n ? (filtered.reduce((a,g)=>a+g.placement,0)/n).toFixed(2) : null),
    metric('前四',n ? top4 : null,percent(top4)),metric('吃鸡',n ? wins : null,percent(wins)));
  showEmpty(!member && !data.connected ? data.error || '当前没有连接。' : pending && !member ? '正在读取棋手资料…' : member?.error ? `这位棋手的战绩暂不可读：${member.error}` : n ? '' : '此筛选没有已核实的对局。');
  const key = JSON.stringify([member && playerKey(member),selectedQueue,selectedPlacement,filtered]);
  if (historyKey !== key) {
    historyKey = key;
    $('matches').replaceChildren(...filtered.map(tftMatchRow));
    motion($('matches'),[{opacity:.35},{opacity:1}],200);
  }
  drawHistoryAside(games);
  if (searchedMember && member) renderTabs(members);
  document.dispatchEvent(new Event('desk:data'));
}
async function refresh(manual = false) {
  if (busy) return;
  busy = true; $('refresh').disabled = true; $('refresh').setAttribute('aria-busy','true');
  try {
    const res = await fetch('/api/snapshot'+(manual ? '?refresh=1' : ''),{headers:{'X-TFT-Desk':'1'},signal:AbortSignal.timeout(40000)});
    if (!res.ok) throw new Error();
    const incoming = await res.json();
    if (incoming.membersRevision < roomState?.membersRevision) return;
    const previous = snapshot?.members?.[memberIndex];
    snapshot = incoming;
    if (!roomState || incoming.revision >= roomState.revision) roomState = incoming;
    const found = previous ? snapshot.members?.findIndex(m => m.name === previous.name && m.isSelf === previous.isSelf && m.profile?.tag === previous.profile?.tag) : -1;
    memberIndex = found >= 0 ? found : 0;
  } catch {
    if (!snapshot) snapshot = {connected:false,error:'无法连接弈册本机服务，请重新打开程序。'};
  } finally {
    busy = false; $('refresh').disabled = false; $('refresh').setAttribute('aria-busy','false'); render();
  }
}
function setRoomSync(enabled) {
  clearTimeout(roomTimer);
  roomEpoch++;
  if (enabled) pollRoom(roomEpoch);
}
async function pollRoom(epoch) {
  try {
    const res = await fetch('/api/room',{headers:{'X-TFT-Desk':'1'},signal:AbortSignal.timeout(6000)});
    if (!res.ok) throw new Error();
    const next = await res.json();
    if (epoch !== roomEpoch || !Number.isInteger(next.revision) || next.revision < roomState?.revision) return;
    const changed = next.revision !== roomState?.revision;
    roomState = next;
    if (changed) render();
    if (next.membersRevision !== snapshot?.membersRevision) refresh();
  } catch {
    // Retry the dashboard transport at the next tick.
  } finally {
    if (epoch === roomEpoch) roomTimer = setTimeout(()=>pollRoom(epoch),1000);
  }
}

for (const v of views) $(`nav-${v}`).addEventListener('click',()=>go(v));
$('go-lobby').addEventListener('click',()=>{go('lobby');$('nav-lobby').focus();});
$('refresh').addEventListener('click',()=>refresh(true));
$('queue').addEventListener('change',e=>{selectedQueue=e.target.value;render();$('queue').focus();});
$('placement').addEventListener('change',e=>{selectedPlacement=e.target.value;render();});
$('collapse-matches').addEventListener('click',()=>{ for(const row of $('matches').querySelectorAll('.match[open]')) row.open=false; });
refresh();
setRoomSync($('auto-refresh').checked);
document.addEventListener('visibilitychange',()=>{
  if (!document.hidden && $('auto-refresh').checked) setRoomSync(true);
});
