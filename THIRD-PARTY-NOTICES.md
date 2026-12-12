# Third-Party Notices

## League Akari

The title-bar palette menu and preset resolver are adapted from `src/renderer/src-main-window/components/titlebar/CommonButtons.vue`, `src/shared/types/app-theme.ts`, and `src/shared/i18n/zh-CN/renderer/shell.yaml`. The eight concrete palettes reuse tokens from `src/renderer-shared/assets/css/theme-system.css` (v1.5.1).

The navigation layout, player tabs and search workspace are adapted from `src/renderer/src-main-window/components/sidebar/{Sidebar.vue,SidebarMenu.vue}`, `src/renderer/src-main-window/components/titlebar/{PlayerTabsTitle.vue,MainWindowTitlebar.vue}`, and `src/renderer/src-main-window/components/search-pane/{SearchPane.vue,SearchPaneSidebar.vue,SearchPaneSearchArea.vue}` in League Akari v1.5.1, by Hanxven. The TFT history row is adapted from `src/renderer-shared/components/match-card/{MatchCard.vue,MatchCardOverview.vue,MatchCardDetails.vue}` and `src/renderer-shared/components/match-card/widgets/TeamTable.vue`. The squad-member card is adapted from `src/renderer-shared/components/ongoing-game-panel/widgets/player-info-card/PlayerInfoCard.vue`, `PlayerInfoCardHeader.vue`, and `PlayerInfoCardMatchHistory.vue`.

The OP.GG companion toolbar and compact list/detail layout are adapted from the v1.5.1 OP.GG window and `src/renderer/src-opgg-window/opgg/OpggTabAndFilters.vue`. Its TFT data adapter is independent of Akari's LoL integration.

The Mini companion layout is adapted from `src/renderer/src-aux-window/views/Lounge.vue` and `src/renderer/src-aux-window/components/{AuxWindowTitlebar.vue,LoungeOperations.vue}`. It does not incorporate the upstream auto-gameflow controllers.

The original portions are licensed under the MIT License:

Copyright (c) 2026 Hanxven

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## TFT data and game artwork

Public composition statistics and augment descriptions load on demand from OP.GG MCP. The optional companion S19 name and icon lookup uses MetaTFT's public TFTSet19 zh_CN lookup and image CDN. The optional private S19 history catalog uses Riot Data Dragon 16.24.1 for names and artwork and can use locally supplied OP.GG S19 descriptions. These generated files are excluded from source control; do not redistribute them or binaries that bundle them without checking the applicable permissions. TFT game artwork belongs to the respective rights holders. TFT Desk is not endorsed by Riot Games, Tencent, MetaTFT, or OP.GG.

The optional private S18 history catalog uses the pinned CommunityDragon 16.18 zh_CN TFT data and artwork. Some calculated spell values are not present in the source. The same local-only distribution restrictions apply.
