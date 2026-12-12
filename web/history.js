/* League Akari v1.5.1 layout port (MIT, Copyright (c) 2026 Hanxven).
 * MatchCard.vue, MatchCardOverview.vue, MatchCardDetails.vue, and
 * tabs/MatchCardSummaryTab.vue → widgets/TeamTable.vue. See docs/history-akari.md.
 */
'use strict';

// Classic script: app.js supplies el, portrait, date and animateDetails at call time.
function historyIcon(path, className, alt = '', onError = () => {}) {
  if (!/^(units|items|traits)\/[A-Za-z0-9_-]+\.png$/.test(path || '')) return null;
  const img = document.createElement('img');
  img.className = className;
  img.loading = 'lazy';
  img.decoding = 'async';
  img.alt = alt;
  img.src = `/history-icons/${path}`;
  img.addEventListener('error', () => { img.remove(); onError(); }, {once:true});
  return img;
}

function historyTooltip(kind, data) {
  const tip = el('span', `tft-tooltip tft-tooltip-${kind}`);
  tip.setAttribute('role', 'tooltip');
  const heading = el('strong', 'tft-tooltip-title', data.name);
  tip.append(heading);
  if (kind === 'unit') {
    const ability = data.ability || {};
    const stats = [data.cost ? `${data.cost} 费` : '', data.tier > 0 ? `${data.tier} 星` : ''].filter(Boolean);
    if (stats.length) tip.append(el('span', 'tft-tooltip-copy', stats.join(' · ')));
    if (ability.name) tip.append(el('b', 'tft-tooltip-subtitle', ability.name));
    if (ability.description) tip.append(el('span', 'tft-tooltip-copy', ability.description));
    if (data.traits?.length) tip.append(el('span', 'tft-tooltip-copy', `羁绊：${data.traits.join(' · ')}`));
    if (data.items?.length) tip.append(el('span', 'tft-tooltip-copy', `装备：${data.items.join('、')}`));
    return tip;
  }
  if (data.description) tip.append(el('span', 'tft-tooltip-copy', data.description));
  const active = (data.levels || []).filter(x => Number(x.count) <= Number(data.size)).reduce((max, x) => Math.max(max, Number(x.count)), 0);
  for (const level of data.levels || []) {
    if (level.description) tip.append(el('span', `tft-tooltip-copy${Number(level.count) === active ? ' tft-tooltip-active' : ''}`,
      `(${level.count}) ${level.description.replace(/^\s*\(\d+\)\s*/, '')}`));
  }
  if (data.champions?.length) {
    const members = el('span', 'tft-tooltip-champions');
    for (const champ of data.champions) {
      const member = el('span', 'tft-tooltip-champion');
      const icon = historyIcon(champ.icon, 'tft-tooltip-champion-icon');
      if (icon) member.append(icon);
      member.append(el('span', '', champ.name));
      members.append(member);
    }
    tip.append(members);
  }
  return tip;
}

let currentHistoryTip;
function closeHistoryTip() {
  if (!currentHistoryTip) return;
  currentHistoryTip.node.removeAttribute('aria-describedby');
  currentHistoryTip.tip.remove();
  currentHistoryTip = null;
}
function appendHistoryTooltip(node, kind, data) {
  node.tabIndex = 0;
  node.setAttribute('aria-label', data.name);
  const open = () => {
    if (currentHistoryTip?.node === node) return;
    closeHistoryTip();
    const tip = historyTooltip(kind, data);
    tip.id = 'tft-history-tooltip';
    document.body.append(tip);
    node.setAttribute('aria-describedby', tip.id);
    currentHistoryTip = {node, tip};
    const anchor = node.getBoundingClientRect();
    const {width, height} = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(anchor.left, innerWidth - width - 8))}px`;
    const above = anchor.top - height - 6;
    tip.style.top = `${Math.max(8, Math.min(above >= 8 ? above : anchor.bottom + 6, innerHeight - height - 8))}px`;
  };
  const close = () => { if (currentHistoryTip?.node === node) closeHistoryTip(); };
  node.addEventListener('pointerenter', open);
  node.addEventListener('pointerleave', () => { if (document.activeElement !== node) close(); });
  node.addEventListener('focus', open);
  node.addEventListener('blur', close);
  node.addEventListener('keydown', e => {
    if (e.key === 'Escape') close();
    if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); open(); }
  });
}
window.addEventListener('scroll', closeHistoryTip, true);
window.addEventListener('resize', closeHistoryTip);
document.addEventListener('desk:view', closeHistoryTip);

function tftMatchRow(match) {
  const players = [...match.participants].sort((a, b) => a.placement - b.placement);
  const queried = players.find(p => p.queried);
  const topFour = match.placement >= 1 && match.placement <= 4;
  const tone = topFour ? 'shadow-win' : match.placement > 4 ? 'shadow-loss' : 'shadow-remake';
  const result = match.placement === 1 ? 'win' : topFour ? 'good' : 'low';
  const placement = `#${match.placement || '?'}`;
  const rankLabel = match.placement === 1 ? '吃鸡' : topFour ? '前四' : '名次';
  const mode = match.mode;
  const set = match.set ? `S${match.set} · 云顶之弈` : '云顶之弈';
  const at = date(match.at);
  const duration = match.duration ? `${Math.floor(match.duration / 60)} 分 ${match.duration % 60} 秒` : '时长未知';

  const root = el('details', `match tft-match ${result} ${tone}`);
  const heading = el('summary', 'tft-overview');
  const rank = el('span', 'place', placement);
  rank.append(el('small', '', rankLabel));
  const resultColumn = el('span', 'tft-overview-result');
  const meta = el('span', 'meta');
  meta.append(el('strong', '', mode), el('small', '', set));
  const time = el('span', 'match-time');
  time.append(el('span', '', at), el('small', '', duration));
  time.title = `${at} · ${duration}`;
  resultColumn.append(rank, meta, time);

  const main = el('span', 'tft-overview-main');
  const board = el('span', 'tft-board tft-overview-board');
  board.setAttribute('aria-label', '所选棋手的最终阵容');
  if (queried?.units.length) {
    for (const unit of queried.units) board.append(tftHistoryUnit(unit));
  } else {
    board.append(el('span', 'tft-unknown', '此记录未返回阵容。'));
  }
  const facts = el('span', 'tft-overview-facts');
  if (queried?.level) facts.append(el('span', 'tft-level', `人口 ${queried.level}`));
  if (queried) facts.append(...tftHistoryFacts(queried));
  main.append(board, facts);

  // MatchCardOverview's two compact columns; placements are not teams.
  const roster = el('span', 'tft-overview-roster');
  roster.setAttribute('aria-label', '对局名次概览');
  for (const player of players) {
    const row = el('span', `tft-overview-player${player.queried ? ' queried' : ''}`);
    row.append(el('span', 'tft-roster-rank', `#${player.placement}`));
    if (player.units.length) {
      const icon = portrait(player.units[0]);
      icon.setAttribute('aria-hidden', 'true');
      row.append(icon);
    }
    const name = el('span', 'fighter-name', player.name);
    name.title = tftHistoryPlayerTitle(player);
    row.append(name);
    roster.append(row);
  }
  const arrow = el('span', 'tft-expand');
  arrow.setAttribute('aria-hidden', 'true');
  heading.append(resultColumn, main, roster, arrow);

  root.append(heading);

  // MatchCard's KeepAlive behavior: defer the complete table until first open.
  root.addEventListener('toggle', () => {
    if (!root.open || root.children.length > 1) return;
    const detail = el('section', 'detail tft-detail');
    const title = el('h3', 'tft-detail-title', `对局结算 · ${players.length} 人`);
    title.title = '只显示结算阵容；此记录不提供棋盘站位。';
    const boards = el('div', 'tft-player-boards');
    for (const player of players) boards.append(tftHistoryPlayerBoard(player));
    detail.append(title, boards);
    root.append(detail);
  });
  animateDetails(root, heading);
  return root;
}

function tftHistoryUnit(unit) {
  const card = el('span', 'unit-card tft-unit-card');
  if (unit.tier >= 1 && unit.tier <= 4) card.dataset.stars = String(unit.tier);
  const face = el('span', 'tft-unit-face');
  const frame = el('span', 'tft-unit-frame');
  const icon = portrait(unit);
  icon.removeAttribute('title');
  const name = el('span', 'tft-unit-name', unit.name);
  if (unit.tier > 0) {
    const stars = el('span', 'tft-unit-stars', '★'.repeat(Math.min(4, unit.tier)));
    stars.setAttribute('aria-hidden', 'true');
    face.append(stars);
  }
  frame.append(icon);
  face.append(frame, name);
  appendHistoryTooltip(icon, 'unit', unit);

  if (unit.items.length) {
    const equipment = el('span', 'tft-equipment');
    equipment.setAttribute('aria-label', '装备');
    for (const [index, item] of unit.items.slice(0, 3).entries()) {
      const data = {...unit.itemMetadata?.[index], name: item};
      const tag = el('span', 'tft-item');
      const icon = historyIcon(data.icon, 'tft-item-icon', '', () => {
        tag.classList.remove('has-icon'); tag.textContent = '·';
      });
      if (icon) { tag.classList.add('has-icon'); tag.append(icon); }
      else tag.textContent = '·';
      appendHistoryTooltip(tag, 'item', data);
      equipment.append(tag);
    }
    frame.append(equipment);
  }
  card.append(face);
  return card;
}

// MatchCardOverview's compact augments and ManyTags, without LoL asset assumptions.
function tftHistoryFacts(player, expanded = false) {
  const groups = [];
  const traits = player.traits.filter(trait => trait.tier > 0);
  const augments = player.augments;
  function addGroup(kind, label, values, emptyText) {
    if (!values.length && !expanded) return;
    const group = el('span', `tft-fact-group ${kind}`);
    group.append(el('span', 'tft-fact-label', label));
    for (const entry of values) {
      const tag = el('span', 'tft-fact-chip');
      if (typeof entry === 'string') {
        tag.textContent = tag.title = entry;
      } else {
        const caption = el('span', '', entry.name);
        const icon = historyIcon(entry.icon, 'tft-trait-icon', '', () => { caption.hidden = false; });
        if (icon) { caption.hidden = true; tag.append(icon); }
        tag.append(caption);
        if (entry.size > 0) tag.append(el('span', 'tft-trait-count', entry.size));
        appendHistoryTooltip(tag, 'trait', entry);
      }
      group.append(tag);
    }
    if (!values.length) group.append(el('span', 'tft-unknown', emptyText));
    groups.push(group);
  }
  addGroup('tft-augments', '强化', augments ?? [],
    augments == null ? '未返回' : '无');
  addGroup('tft-traits', '羁绊', traits, '无已激活羁绊');
  return groups;
}

function tftHistoryPlayerTitle(player) {
  return [player.name + (player.queried && player.tag ? `#${player.tag}` : ''),
    `第 ${player.placement} 名`, player.queried ? '所选棋手' : ''].filter(Boolean).join(' · ');
}

function tftHistoryPlayerBoard(player) {
  const article = el('article', `fighter${player.queried ? ' queried' : ''}`);
  const header = el('header', 'tft-fighter-head');
  const name = el('h4', 'fighter-name', player.name);
  name.title = tftHistoryPlayerTitle(player);
  header.append(el('span', 'fighter-rank', `#${player.placement}`), name);
  if (player.level) header.append(el('span', 'tft-level', `人口 ${player.level}`));
  if (player.queried) header.append(el('span', 'tft-queried', '所选棋手'));
  const body = el('div', 'fighter-body tft-fighter-body');
  const board = el('div', 'unit-grid tft-board');
  for (const unit of player.units) board.append(tftHistoryUnit(unit));
  if (!player.units.length) board.append(el('span', 'tft-unknown', '此记录未返回阵容。'));
  body.append(board, ...tftHistoryFacts(player, true));
  article.append(header, body);
  return article;
}
