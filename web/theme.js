/* League Akari v1.5.1 (MIT, Hanxven): app-theme.ts theme IDs/resolution,
 * CommonButtons.vue groups/checkmark and zh-CN/renderer/shell.yaml labels.
 */
'use strict';
(() => {
  const BUILTIN_LIGHT_THEME_IDS = ['light', 'sakura', 'butter', 'mint'];
  const BUILTIN_DARK_THEME_IDS = ['dark', 'graphite', 'cyber', 'aurora'];
  const groups = [['系统', ['default']], ['亮色', BUILTIN_LIGHT_THEME_IDS], ['暗色', BUILTIN_DARK_THEME_IDS]];
  const labels = Object.freeze({default:'跟随系统', light:'亮色', sakura:'樱花粉', butter:'奶油黄', mint:'薄荷绿',
    dark:'暗色', graphite:'石墨青蓝', cyber:'赛博荧光', aurora:'极光紫'});
  const root = document.documentElement;
  const trigger = document.getElementById('theme');
  const menu = document.getElementById('theme-menu');
  const notice = document.getElementById('theme-error');
  const systemTheme = matchMedia('(prefers-color-scheme: dark)');
  const headers = {'X-TFT-Desk':'1','Content-Type':'application/json'};
  const buttons = [];
  let preset = 'light', pending = false, noticeTimer;

  function apply(value) {
    if (!Object.hasOwn(labels,value)) return;
    preset = value;
    const themeId = value === 'default' ? (systemTheme.matches ? 'dark' : 'light') : value;
    root.dataset.themeId = themeId;
    root.dataset.theme = BUILTIN_LIGHT_THEME_IDS.includes(themeId) ? 'light' : 'dark';
    for (const option of buttons) option.setAttribute('aria-checked', String(option.dataset.preset === value));
  }
  function close(returnFocus = false) {
    menu.hidden = true;
    trigger.setAttribute('aria-expanded','false');
    if (returnFocus) trigger.focus();
  }
  function open() {
    menu.hidden = false;
    trigger.setAttribute('aria-expanded','true');
    buttons.find(option => option.dataset.preset === preset)?.focus({preventScroll:true});
  }
  async function select(value) {
    if (pending) return;
    close(true);
    if (value === preset) return;
    const previous = preset;
    pending = true;
    trigger.setAttribute('aria-busy','true');
    apply(value);
    try {
      const response = await fetch('/api/appearance',{method:'PUT',headers,body:JSON.stringify({theme:value})});
      if (!response.ok || (await response.json()).theme !== value) throw Error();
    } catch {
      apply(previous);
      notice.textContent = '无法保存主题配色，已恢复原主题。';
      notice.hidden = false;
      clearTimeout(noticeTimer);
      noticeTimer = setTimeout(() => {notice.hidden = true;}, 3500);
    } finally {
      pending = false;
      trigger.removeAttribute('aria-busy');
    }
  }
  for (const [title, ids] of groups) {
    const group = document.createElement('div');
    group.setAttribute('role','group');
    group.setAttribute('aria-label',title);
    const heading = document.createElement('div');
    heading.className = 'theme-group-label';
    heading.setAttribute('aria-hidden','true');
    heading.textContent = title;
    group.append(heading);
    for (const id of ids) {
      const option = document.createElement('button');
      option.type = 'button';
      option.setAttribute('role','menuitemradio');
      option.tabIndex = -1;
      option.dataset.preset = id;
      const check = document.createElement('span');
      check.className = 'theme-check';
      check.setAttribute('aria-hidden','true');
      check.textContent = '✓';
      option.append(check, labels[id]);
      option.addEventListener('click', () => select(id));
      group.append(option);
      buttons.push(option);
    }
    menu.append(group);
  }
  apply(preset);
  trigger.disabled = true;
  fetch('/api/appearance',{headers}).then(r => r.ok ? r.json() : {}).then(data => apply(data.theme))
    .catch(() => {}).finally(() => {trigger.disabled = false;});
  systemTheme.addEventListener('change', () => {if (preset === 'default') apply(preset);});
  trigger.addEventListener('click', () => {if (!pending) {if (menu.hidden) open(); else close();}});
  trigger.addEventListener('keydown', e => {
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && !pending) { e.preventDefault(); open(); }
  });
  document.addEventListener('pointerdown', e => {
    if (!menu.hidden && !menu.contains(e.target) && !trigger.contains(e.target)) close();
  });
  menu.addEventListener('keydown', e => {
    const current = buttons.indexOf(document.activeElement);
    if (e.key === 'Escape') {e.preventDefault(); close(true);}
    if (e.key === 'Tab') close(true);
    const next = {ArrowDown:(current+1)%buttons.length, ArrowUp:(current+buttons.length-1)%buttons.length,
      Home:0, End:buttons.length-1}[e.key];
    if (Number.isInteger(next)) {e.preventDefault(); buttons[next].focus();}
  });
})();
