/* League Akari v1.5.1 layout port (MIT, Copyright (c) 2026 Hanxven).
 * MatchCard.vue, MatchCardOverview.vue, MatchCardDetails.vue, and
 * tabs/MatchCardSummaryTab.vue → widgets/TeamTable.vue. See docs/history-akari.md.
 */
'use strict';

// Classic script: app.js supplies el, portrait, date and animateDetails at call time.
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
  heading.title = [mode, set, placement, at, duration].join(' · ');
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

function tftHistoryUnit(unit, expanded = false) {
  const card = el('span', 'unit-card tft-unit-card');
  const icon = portrait(unit);
  card.title = icon.title;
  icon.setAttribute('aria-hidden', 'true');
  const name = el('span', 'tft-unit-name', unit.name);
  if (unit.tier > 0) {
    const stars = el('span', 'tft-unit-stars', `★${unit.tier}`);
    stars.setAttribute('aria-label', `${unit.tier} 星`);
    icon.append(stars);
  }
  card.append(icon, name);
  if (unit.items.length) {
    const equipment = el('span', 'tft-equipment');
    equipment.setAttribute('aria-label', '装备');
    for (const item of unit.items) {
      const tag = el('span', 'tft-item', item);
      tag.title = item;
      equipment.append(tag);
    }
    card.append(equipment);
  } else if (expanded) {
    card.append(el('span', 'tft-no-items', '无装备'));
  }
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
    for (const [value, description] of values) {
      const tag = el('span', 'tft-fact-chip', value);
      tag.title = description;
      group.append(tag);
    }
    if (!values.length) group.append(el('span', 'tft-unknown', emptyText));
    groups.push(group);
  }
  addGroup('tft-augments', '强化', (augments ?? []).map(value => [value, value]),
    augments == null ? '未返回' : '无');
  addGroup('tft-traits', '羁绊', traits.map(t => [
    `${t.name}${t.size > 0 ? ` ${t.size}` : ''}`, `${t.name} · ${t.tier} 阶${t.size > 0 ? ` · ${t.size} 个弈子` : ''}`
  ]), '无已激活羁绊');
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
  for (const unit of player.units) board.append(tftHistoryUnit(unit, true));
  if (!player.units.length) board.append(el('span', 'tft-unknown', '此记录未返回阵容。'));
  body.append(board, ...tftHistoryFacts(player, true));
  article.append(header, body);
  return article;
}
