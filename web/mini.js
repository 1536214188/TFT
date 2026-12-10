"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const request = async (name, method = 'GET') => {
    const response = await fetch(`/api/${name}`, {method, headers:{'X-TFT-Desk':'1'}, signal:AbortSignal.timeout(4500)});
    if (!response.ok) throw Error('unavailable');
    return response.json();
  };
  const phases = {Frontend:'客户端首页', SoloMode:'单人大厅', SocialMode:'组队大厅', Matchmaking:'匹配中'};
  const queues = {1090:'匹配', 1100:'排位', 1130:'狂暴模式', 1160:'双人作战'};
  const display = (state, title, note) => {
    document.querySelector('.lounge').dataset.state = state;
    if ($('mode').textContent !== title) $('mode').textContent = title;
    if ($('phase').textContent !== note) $('phase').textContent = note;
    $('dismiss').hidden = state !== 'ready';
  };
  let dismissed = 0, shown = 0, timer, epoch = 0;
  $('dismiss').addEventListener('click', () => { dismissed = shown; refresh(); });
  async function refresh() {
    clearTimeout(timer);
    const stamp = ++epoch;
    const [room, events] = await Promise.allSettled([request('room'), request('activity')]);
    if (stamp !== epoch) return;
    const snapshot = room.value, activity = events.value;
    const party = snapshot?.party || {}, signal = activity?.activity || {};
    const mode = party.mode || queues[party.queue] || (party.queue ? `队列 ${party.queue}` : '云顶之弈');
    const note = phases[party.phase] || '未读取到大厅阶段';
    const count = party.quality === 'snapshot' && Number.isInteger(party.count) && party.count > 0 ? ` · ${party.count} 人` : '';
    const age = Date.now() - signal.at;
    if (!snapshot) display('unavailable', '无法读取大厅', '正在重试本机连接');
    else if (!snapshot.connected) display('offline', '等待云顶客户端', '请启动并登录国服云顶独立端');
    else if (party.phase !== 'Frontend' && activity?.connected && Number.isFinite(age) && age >= 0 &&
             signal.state === 'ready' && age <= 30000 && signal.at !== dismissed) {
      shown = signal.at;
      display('ready', '等待接受对局', '检测到匹配确认，请在云顶客户端手动接受');
    } else if (party.phase !== 'Frontend' && activity?.connected && Number.isFinite(age) && age >= 0 &&
               signal.state === 'accepted' && age <= 180000) display('accepted', '已接受对局', '来自客户端日志');
    else display(party.phase === 'Matchmaking' ? 'matching' : 'room', mode, note + count);
    timer = setTimeout(refresh, 1250);
  }
  function updatePin(pinned) {
    $('pin').setAttribute('aria-pressed', String(pinned));
    $('pin').title = pinned ? '取消置顶' : '窗口置顶';
  }
  request('mini/window').then(data => {
    if (data.native) { updatePin(data.pinned); $('pin').hidden = false; }
  }).catch(() => {});
  $('pin').addEventListener('click', async () => {
    $('pin').disabled = true;
    $('feedback').hidden = true;
    try { updatePin((await request('mini/window/pin','POST')).pinned); }
    catch { $('feedback').textContent = '无法切换窗口置顶'; $('feedback').hidden = false; }
    finally { $('pin').disabled = false; }
  });
  refresh();
})();
