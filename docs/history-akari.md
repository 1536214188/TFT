# TFT history card — League Akari v1.5.1 port

Upstream: [League Akari v1.5.1](https://github.com/LeagueAkari/LeagueAkari/tree/v1.5.1/src/renderer-shared/components/match-card), commit `14557723706ccc0e0a9d62c470141d4cb7190fcd`. `web/history.js` and `web/history.css` translate the layout and CSS below from Vue/Tailwind to classic JavaScript and scoped CSS. There is no Vue or League Akari runtime dependency.

| Upstream selector / utility cluster | TFT Desk equivalent |
| --- | --- |
| `MatchCard.vue`: `relative w-full`, `MatchCardOverview` followed by conditional `KeepAlive` + `MatchCardDetails` | `.match.tft-match` native `<details>` with overview `<summary>`; the details are created once, on first open. |
| `MatchCardOverview.vue`: `@container`, `h-29`, `rounded border border-solid bg-neutral-100/95 dark:bg-neutral-900/95`, `gap-2 px-4 py-1`, `w-17.5` left column | `.tft-overview`, `.tft-overview-result`, `.tft-overview-main`: neutral 95% base, 116 px minimum, 16 px left inset, 8 px column gap, 70 px result width on desktop. The row can grow to fit the complete board. |
| `MatchCardOverview.vue`: absolute `.shadow-win` / `.shadow-loss` / `.shadow-remake` overlay; `match-card.css` exact light/dark RGBA declarations | `.tft-match.shadow-win` / `.shadow-loss` / `.shadow-remake`: same colors layered over the summary surface. TFT top four use the blue tint; fifth through eighth use red. First place remains labeled `吃鸡`; it does not turn the row gold. |
| `MatchCardOverview.vue`: `w-42 max-w-42`, `grid-flow-col grid-cols-2`, `size-4 shrink-0 rounded`, `truncate text-xs`, selected `font-bold` / `ring-1`; end control `w-8` with divided edge and rotated icon | `.tft-overview-roster`, `.tft-overview-player.queried`, `.tft-expand`: two columns of placements, 16 px local unit portraits where present, name and queried emphasis; 32 px divided disclosure endcap. No teams or player navigation inferred. |
| `MatchCardOverview.vue`: `AugmentDisplay` (`grid-cols-3 gap-0.5`), `ItemDisplay` (`flex gap-0.5`), `ManyTags.vue` compact tag strip | `.tft-augments`, `.tft-equipment`, `.tft-traits`: narrow, wrapping label strips with 2 px gap. No LoL icon provider; all supplied labels are rendered, and equipment remains attached to its own unit. |
| `MatchCardDetails.vue`: `mt-1 ... rounded border ... p-2`; `tabs/MatchCardSummaryTab.vue` ordered `TeamTable` rendering; `widgets/TeamTable.vue`: compact `h-8` header, placement/name/level, item and augment groups, queried row tone | `.tft-detail`, `.tft-player-boards`, `.fighter`, `.tft-fighter-head`: separate 4 px-offset, 8 px-padded panel with sorted, compact headers, and all returned player loadouts expanded. No LoL-only tabs, replay, combat metrics, teams, or fabricated TFT hex positions. |

## Integration contract

Load `/history.css` after the base styles and `/history.js` as a deferred **classic** script before `/app.js`. Call `tftMatchRow(match)` in the existing history renderer; `el`, `portrait`, `date`, and `animateDetails` resolve from `app.js` at call time. A missing `augments` field is treated like `null` (not returned); `[]` means no augments in the record. The board retains the complete unit and item lists in DTO order. The queried player is determined exclusively by `queried`, not by placement fallback. The incoming DTO and local portrait atlas are the only content sources.

## MIT License (upstream portions)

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
