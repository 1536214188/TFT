/* SearchPane* and PlayerTabsTitle from League Akari v1.5.1 (MIT, Hanxven)
 * adapted to an in-memory session and the TFT Desk read-only endpoint. */
'use strict';
let tabKey = '', playerRequest;
const playerVisits = new Map();
const playerHeaders = {'X-TFT-Desk':'1'};

function renderTabs(members) {
  const local = members.map((m,i)=>({m,i,key:playerKey(m)}));
  const active = selectedPlayer();
  const tabs = local.filter(x=>x.i===memberIndex && !searchedMember || !closedMembers.has(x.key));
  for (const [key,m] of playerTabs) if (!tabs.some(tab=>tab.key===key)) tabs.push({m,key});
  const k = JSON.stringify([tabs.map(x=>[x.key,x.i,x.m.isSelf]),active && playerKey(active),activeView]);
  if (k === tabKey) return;
  tabKey = k;
  $('members').replaceChildren(...tabs.map(({m,i,key})=>{
    const tab = el('div','tab');
    const primary = el('button','member'); primary.type = 'button';
    primary.title = m.name+(m.profile?.tag ? `#${m.profile.tag}` : '');
    primary.setAttribute('aria-pressed',String(activeView==='history' && active && playerKey(active)===key || false));
    const avatar = el('span','avatar tab-icon',initial(m.name)); avatar.setAttribute('aria-hidden','true');
    primary.append(avatar,el('span','member-name',m.name));
    if (m.profile?.tag) primary.append(el('span','tag-line',`#${m.profile.tag}`));
    primary.addEventListener('click',()=>i == null ? openPlayer(playerTabs.get(key) || m) : selectMember(i,true));
    tab.append(primary);
    if (!m.isSelf) {
      const close = el('button','close-icon','×'); close.type = 'button'; close.setAttribute('aria-label',`关闭 ${m.name} 的战绩标签`);
      const remove = ()=>{
        playerTabs.delete(key); closedMembers.add(key);
        if (selectedPlayer() && playerKey(selectedPlayer()) === key) {
          const selfIndex = members.findIndex(item=>item.isSelf);
          selectMember(selfIndex < 0 ? 0 : selfIndex,true);
        } else renderTabs(members);
      };
      close.addEventListener('click',remove);
      tab.addEventListener('auxclick',e=>{if(e.button===1){ e.preventDefault(); remove(); }});
      tab.append(close);
    }
    return tab;
  }));
  if (!tabs.length) $('members').append(el('span','muted','弈册 · TFT Desk'));
}
function drawHistoryAside(games) {
  const counts = Array.from({length:8},(_,i)=>games.filter(g=>g.placement===i+1).length);
  const max = Math.max(1,...counts);
  $('profile-places').replaceChildren(...counts.map((n,i)=>{
    const node = el('span',`ak-place ${resultClass(i+1)}`);
    node.title = `第 ${i+1} 名：${n} 局`;
    const bar = el('i'); bar.style.height = `${n*30/max}px`;
    node.append(bar,el('span','',i+1)); return node;
  }));
  const common = playedUnits(games);
  $('profile-units').replaceChildren(...common.map(({unit,count})=>{
    const tile = portrait(unit); tile.title = `${unit.name} · ${count}/${games.length} 局`;
    tile.setAttribute('role','img'); tile.setAttribute('aria-label',tile.title);
    return tile;
  }));
  if (!common.length) $('profile-units').append(el('span','muted','暂无可统计弈子'));
}
function openPlayer(member, background=false) {
  const key = playerKey(member);
  const members = roomState?.membersRevision === snapshot?.membersRevision ? snapshot?.members || [] : [];
  const known = members.findIndex(m=>playerKey(m)===key);
  const visit = playerVisits.get(key);
  playerVisits.delete(key);
  playerVisits.set(key,{member,pinned:visit?.pinned || false});
  for (const [k,v] of playerVisits) if (playerVisits.size > 30 && !v.pinned) playerVisits.delete(k);
  closedMembers.delete(key);
  if (known < 0) playerTabs.set(key,member);
  if (background) {
    renderTabs(members); drawSearchSidebar(); return;
  }
  $('player-search').close();
  if (known >= 0) {selectMember(known,true);return;}
  if (!searchedMember || playerKey(searchedMember)!==key) selectedQueue = selectedPlacement = 'all';
  searchedMember = member;
  go('history'); render();
  $('main').scrollTop = 0;
  $('members').querySelector('.member[aria-pressed=true]')?.focus();
}
function searchEntry(member) {
  const btn = el('button','ak-search-entry'); btn.type = 'button';
  const name = el('span','ak-entry-person');
  name.append(el('strong','',member.name),el('small','',[
    member.profile?.tag ? '#'+member.profile.tag : '', member.profile?.level != null ? `Lv. ${member.profile.level}` : '',member.isSelf ? '本人' : ''
  ].filter(Boolean).join(' · ')));
  const icon = el('span','avatar',initial(member.name)); icon.setAttribute('aria-hidden','true');
  btn.append(icon,name);
  btn.addEventListener('click',()=>openPlayer(member));
  btn.addEventListener('auxclick',e=>{if(e.button===1){e.preventDefault();openPlayer(member,true);}});
  return btn;
}
function drawSearchSidebar() {
  const filter = (m,key)=>`${m.name}#${m.profile?.tag || ''}`.toLocaleLowerCase().includes($(key).value.trim().toLocaleLowerCase());
  const recent = [...playerVisits].reverse().filter(([,v])=>filter(v.member,'player-recent-filter'));
  const list = $('player-recent'); list.replaceChildren();
  if (!recent.length) list.append(el('div','ak-search-placeholder','暂无近期访问'));
  for (const pinned of [true,false]) {
    const rows = recent.filter(([,v])=>v.pinned===pinned);
    if (!rows.length) continue;
    list.append(el('div','ak-search-section-label',`${pinned ? '置顶' : '最近'} (${rows.length})`));
    for (const [k,v] of rows) {
      const row=el('div','ak-recent-row'), pin=el('button','ak-recent-action','⌑'), del=el('button','ak-recent-action','×');
      pin.type = del.type = 'button'; pin.setAttribute('aria-pressed',String(v.pinned)); pin.setAttribute('aria-label',v.pinned?'取消置顶':'置顶'); del.setAttribute('aria-label','移除访问记录');
      pin.addEventListener('click',()=>{v.pinned=!v.pinned;drawSearchSidebar();});
      del.addEventListener('click',()=>{playerVisits.delete(k);drawSearchSidebar();}); row.append(searchEntry(v.member),pin,del);list.append(row);
    }
  }
  const team = roomState?.membersRevision === snapshot?.membersRevision ? (snapshot?.members || []).filter(m=>filter(m,'player-team-filter')) : [];
  $('player-team').replaceChildren(...(team.length?team.map(searchEntry):[el('div','ak-search-placeholder','暂无棋手')]));
}
function searchMessage(text,hint='') {
  const msg = $('player-search-message');
  msg.replaceChildren(el('span','',text));
  if (hint) msg.append(el('small','',hint));
  msg.hidden=false; $('player-search-result').hidden=true;
}
function searchQueryChanged() {
  const term=$('player-query').value.trim(), parts=term.split('#'), good=Boolean(term && (parts.length===1 || parts.length===2 && parts.every(p=>p.trim())));
  $('player-query-kind').textContent=parts.length>1 ? '精确' : '昵称';
  $('player-query-kind').hidden=!term;
  $('player-search-submit').disabled=!good || Boolean(playerRequest);
}
function cancelPlayerQuery() {
  if (playerRequest) {playerRequest.abort();playerRequest=null;}
  $('player-search-cancel').hidden=true;searchQueryChanged();
}
function showPlayerSearch() {
  if ($('player-search').open) return;
  $('player-query').value='';$('player-recent-filter').value='';$('player-team-filter').value='';
  searchMessage('暂无搜索结果','可查大厅和近期对局中可识别的棋手。使用完整 ID 可区分重名。');
  searchQueryChanged(); drawSearchSidebar();$('player-search').showModal();$('player-query').focus();
}
async function searchPlayer(e) {
  e.preventDefault();
  if ($('player-search-submit').disabled) return;
  const controller=new AbortController(); playerRequest=controller;
  const term=$('player-query').value.trim();
  const deadline=setTimeout(()=>controller.abort(),45000);
  $('player-search-cancel').hidden=false;searchQueryChanged();searchMessage('正在读取棋手…');
  try {
    const response=await fetch('/api/player?q='+encodeURIComponent(term),{headers:playerHeaders,signal:controller.signal});
    const data=await response.json();
    if (playerRequest!==controller) return;
    if (!response.ok || !data.member) {
      searchMessage(data.error || '未找到棋手。'); return;
    }
    const result=$('player-search-result'),grid=el('div','ak-search-results-grid');
    grid.append(searchEntry(data.member));result.replaceChildren(el('h3','','搜索结果 · 1'),grid);
    result.hidden=false;$('player-search-message').hidden=true;
  } catch {
    if(playerRequest===controller) searchMessage(controller.signal.aborted?'读取超时。':'无法读取本机棋手数据。','请检查客户端连接后重试。');
  } finally {
    clearTimeout(deadline);
    if(playerRequest===controller) cancelPlayerQuery();
  }
}
document.addEventListener('DOMContentLoaded',()=>{
  $('player-search-open').addEventListener('click',showPlayerSearch);
  $('player-search-close').addEventListener('click',()=>$('player-search').close());
  $('player-search').addEventListener('close',cancelPlayerQuery);
  $('player-search').addEventListener('click',e=>{if(e.target===$('player-search')) $('player-search').close();});
  $('player-search-cancel').addEventListener('click',()=>{cancelPlayerQuery();searchMessage('已取消搜索。');});
  $('player-query').addEventListener('input',searchQueryChanged);
  $('player-search-form').addEventListener('submit',searchPlayer);
  for (const id of ['player-recent-filter','player-team-filter']) $(id).addEventListener('input',drawSearchSidebar);
  $('members').addEventListener('wheel',e=>{if ($('members').scrollWidth>$('members').clientWidth && e.deltaY){e.preventDefault();$('members').scrollLeft+=e.deltaY*.75;}},{passive:false});
  document.addEventListener('keydown',e=>{if ((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==='k'){e.preventDefault();showPlayerSearch();}});
  document.addEventListener('desk:data',()=>{if($('player-search').open)drawSearchSidebar();});
});
