"use strict";
(() => {
  function bind(key, label) {
    const button = document.getElementById(`${key}-open`);
    const endpoint = `/api/${key}/window`;
    const message = `未能打开 ${label} 小窗`;
    fetch(endpoint, {headers:{'X-TFT-Desk':'1'}}).then(r=>r.json()).then(({native})=>{
    if (!native) return;
    button.addEventListener('click', async event => {
      event.preventDefault();
      if (button.hasAttribute('aria-busy')) return;
      button.setAttribute('aria-busy','true');
      const notice = document.getElementById('toast');
      try {
        const reply = await fetch(`${endpoint}/open`, {method:'POST', headers:{'X-TFT-Desk':'1'}, signal:AbortSignal.timeout(5000)});
        if (!reply.ok) throw Error();
      } catch {
        notice.textContent=message; notice.hidden=false;
        setTimeout(()=>{ if (notice.textContent===message) notice.hidden=true; },3000);
      } finally { button.removeAttribute('aria-busy'); }
    });
  }).catch(()=>{});
  }
  bind('opgg', 'OP.GG');
  bind('mini', 'Mini');
})();
