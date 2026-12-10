"use strict";
(() => {
  let toastTimer, watchTimer, watchEpoch = 0, lastReady = 0, catalog, lookupLoading = false;
  const request = async (name, timeout=10000) => {
    const r = await fetch(`/api/${name}`, {headers:{'X-TFT-Desk':'1'},signal:AbortSignal.timeout(timeout)});
    if (!r.ok) throw Error('request failed');
    return r.json();
  };
  function toast(text) {
    clearTimeout(toastTimer);
    const node = $('toast'); node.textContent = text; node.hidden = false;
    motion(node,[{opacity:0,transform:'translateY(8px)'},{opacity:1,transform:'translateY(0)'}],200);
    toastTimer = setTimeout(()=>node.hidden=true,2400);
  }
  function moveMarker() {
    const current = document.querySelector('.rail [aria-current=page]');
    if (current) $('nav-marker').style.transform = `translateY(${current.offsetTop + (current.offsetHeight-18)/2}px)`;
  }
  document.addEventListener('desk:view',moveMarker);
  window.addEventListener('resize',moveMarker);
  moveMarker();
  $('collapse').addEventListener('click',()=>{
    const root=document.documentElement, expanded=root.dataset.expanded!=='true';
    root.dataset.expanded=String(expanded);
    $('collapse').setAttribute('aria-expanded',String(expanded));
    $('collapse').setAttribute('aria-label',expanded?'收起侧栏':'展开侧栏');
    $('collapse').title=expanded?'收起侧栏':'展开侧栏';
  });
  for (const list of document.querySelectorAll('.subtabs')) {
    const tabs=Array.from(list.querySelectorAll('[role=tab]'));
    function activate(i) {
      const prev=tabs.findIndex(t=>t.getAttribute('aria-selected')==='true');
      const side=i>prev?24:-24;
      for (const [j,t] of tabs.entries()) {
        const pane=$(t.getAttribute('aria-controls'));
        t.setAttribute('aria-selected',String(j===i)); t.tabIndex=j===i?0:-1;
        pane.hidden=j!==i;
        if (j===i && i!==prev) motion(pane,[{opacity:0,transform:`translateX(${side}px)`},{opacity:1,transform:'translateX(0)'}],300);
      }
      if (tabs[i].id==='tab-lookup') loadCatalog();
      if (tabs[i].id==='tab-review') updateTools();
    }
    tabs.forEach((t,i)=>t.addEventListener('click',()=>activate(i)));
    list.addEventListener('keydown',e=>{
      const i=tabs.indexOf(e.target);
      if (i<0) return;
      let j=({ArrowLeft:(i+tabs.length-1)%tabs.length,ArrowRight:(i+1)%tabs.length,Home:0,End:tabs.length-1})[e.key];
      if (j===undefined) return;
      e.preventDefault(); activate(j); tabs[j].focus();
    });
  }
  function watchState(label, message) {
    $('watch-badge').textContent=label;
    if ($('watch-status').textContent!==message) $('watch-status').textContent=message;
  }
  async function pollReady(epoch) {
    try {
      const data=await request('activity',9500);
      if (epoch!==watchEpoch) return;
      const {state,at}=data.activity || {};
      if (!data.connected) watchState('等待客户端','启动并登录云顶独立端后继续监听。');
      else if (state==='ready') watchState('有待确认','检测到匹配确认日志，请在游戏中手动接受。');
      else if (state==='accepted') watchState('已确认','日志已记录手动接受。');
      else watchState('监听中','未检测到新的确认弹窗。');
      if (!data.connected || state!=='ready') $('ready-note').hidden=true;
      if (data.connected && state==='ready' && at>lastReady) {
        lastReady=at;
        if ($('auto-route').checked) go('lobby');
        $('ready-note').hidden=false;
        motion($('ready-note'),[{opacity:0,transform:'translateY(-5px)'},{opacity:1,transform:'translateY(0)'}],200);
      }
    } catch {
      if (epoch===watchEpoch) {
        $('ready-note').hidden=true; watchState('检查失败','无法读取本机监听状态，将重试。');
      }
    } finally {
      if (epoch===watchEpoch) watchTimer=setTimeout(()=>pollReady(epoch),2500);
    }
  }
  $('auto-refresh').addEventListener('change',()=>{
    const enabled = $('auto-refresh').checked;
    setRoomSync(enabled);
    toast(enabled ? '已开启大厅自动同步' : '已关闭大厅自动同步');
  });
  $('ready-alert').addEventListener('change',()=>{
    clearTimeout(watchTimer); watchEpoch++;
    const on=$('ready-alert').checked; $('auto-route').disabled=!on;
    if (on) {watchState('启动中','正在检查云顶独立端。'); pollReady(watchEpoch);}
    else { $('auto-route').checked=false; $('ready-note').hidden=true; watchState('未开启','打开上面的开关以开始监听。'); }
  });
  $('dismiss-ready').addEventListener('click',()=>$('ready-note').hidden=true);
  function filteredGames() {
    return displayedGames();
  }
  function updateTools() {
    const live=roomState || snapshot, party=live?.party || {}, connected=Boolean(live?.connected);
    $('client-badge').textContent=connected?'已连接':'未连接';
    $('client-state').textContent=connected?'国服云顶独立端在线':live?.error || '未检测到云顶客户端';
    $('client-queue').textContent=party.mode || '—';
    $('client-roster').textContent=party.quality==='snapshot' ? `${party.count} 人（快照）` : '无已核实名单';
    $('client-last').textContent=live?.checkedAt ? date(live.checkedAt) : '—';
    if ($('pane-review').hidden || activeView!=='tools') return;
    const games=filteredGames(), counts=Array(8).fill(0);
    for (const g of games) if (g.placement>=1&&g.placement<=8) counts[g.placement-1]++;
    $('review-note').textContent=games.length?`已统计 ${games.length} 局，按战绩页的队列筛选。`:'没有可复盘的对局。';
    $('export-history').disabled=!games.length;
    $('review-histogram').replaceChildren(...counts.map((n,i)=>{
      const tile=el('div','placement-cell'); tile.append(el('span','',`#${i+1}`),el('strong','',`${n} 局`)); return tile;
    }));
  }
  async function loadCatalog() {
    if (catalog) { renderLookup(); return; }
    if (lookupLoading) return;
    lookupLoading=true; $('lookup-count').textContent='正在读取离线图鉴…';
    try {
      const data=await request('catalog');
      if (!Array.isArray(data.units)||!Array.isArray(data.items)||!Array.isArray(data.traits)) throw Error();
      catalog=data; renderLookup();
    } catch { $('lookup-count').textContent='图鉴读取失败，重新打开此标签可重试。'; }
    finally { lookupLoading=false; }
  }
  function renderLookup() {
    if (!catalog) return;
    const kind=$('lookup-type').value, q=$('lookup-query').value.trim().toLowerCase();
    const rows=catalog[kind].filter(([id,name])=>id.toLowerCase().includes(q)||name.toLowerCase().includes(q));
    $('lookup-count').textContent=rows.length?`${rows.length} 条结果${rows.length>48?' · 显示前 48 条':''}`:'未找到，试试其他关键词。';
    $('lookup-results').replaceChildren(...rows.slice(0,48).map(([id,name,slot])=>{
      const row=el('div','lookup-unit'), text=el('div','',name);text.append(el('small','',id));
      if (kind==='units') row.append(portrait({name,portrait:slot,items:[]}));
      row.append(text);return row;
    }));
  }
  $('lookup-query').addEventListener('input',renderLookup);
  $('lookup-type').addEventListener('change',renderLookup);
  $('client-recheck').addEventListener('click',async()=>{
    if (busy) return;
    $('client-recheck').disabled=true;
    try { await refresh(true); toast('客户端检查已完成'); } finally { $('client-recheck').disabled=false; }
  });
  $('copy-diagnostic').addEventListener('click',async()=>{
    const data=['client-state','client-queue','client-roster','client-last'].map(id=>$(id).textContent).join('\n');
    try {await navigator.clipboard.writeText(`弈册 v0.4.1\n${data}`);toast('已复制诊断摘要');}
    catch {toast('系统未允许访问剪贴板');}
  });
  $('review-back').addEventListener('click',()=>go('history'));
  $('export-history').addEventListener('click',()=>{
    const games=filteredGames(); if (!games.length) return;
    const csv=[['开始时间 UTC','队列编号','赛季','名次','时长秒'],...games.map(g=>[g.at?new Date(g.at).toISOString():'',g.queue,g.set,g.placement,g.duration])];
    const url=URL.createObjectURL(new Blob(['\ufeff'+csv.map(r=>r.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const a=el('a'); a.href=url; a.download='TFTDesk-history.csv'; a.click(); setTimeout(()=>URL.revokeObjectURL(url),3000);
    toast('已发起 CSV 下载');
  });
  document.addEventListener('desk:view',updateTools);
  document.addEventListener('desk:data',updateTools);
})();
