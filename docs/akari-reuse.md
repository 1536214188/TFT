# League Akari v1.5.1 → 弈册：可复用功能

以 v1.5.1（`14557723706ccc0e0a9d62c470141d4cb7190fcd`）为基准。复用 MIT 代码时保留原作者和许可；不移植 LoL 数据源、游戏写入或原生输入模块。

| 功能 | 上游源码 | 弈册落点 |
| --- | --- | --- |
| 顶栏调色盘 | `CommonButtons.vue`、`app-theme.ts`、`theme-system.css` | v0.4.0：系统/亮色/暗色分组、九项预设、当前项勾选；独立保存外观。 |
| 搜索和多棋手标签 | `SearchPane*`、`PlayerTabsTitle.vue` | v0.4.0：搜索浮层、近期访问与置顶、中键后台开标签/关闭标签。搜索只覆盖本机可读数据。 |
| 高级条件筛选与预设 | `widgets/match-history-filters/{AdvancedMatchHistoryFilter.vue,CombinatorComp.vue,combinator-runtime.ts,presets/}` | 优先移植组合逻辑和预设，条件换成棋子、装备、羁绊、海克斯、名次。客户端没返回海克斯时标为未知，不按未选处理。当前只做队列、名次筛选。 |
| 串流隐私 / 复制控件 / 设置布局 | `StreamerModeMaskedText.vue`、`CopyableText.vue`、`SettingsRow.vue`、`SettingsSection.vue` | 可移植遮名、复制反馈、设置分组控件；遮名需覆盖房间、标签、搜索、战绩及提示。 |
| 对局数据图表 | `match-card/widgets/{StatsBarChart.vue,RadarChart.vue}`、`champion-analysis/ChampionPositionChart.vue` | 可借紧凑图表交互；数据改为名次分布、阵容/羁绊出场及按已记录装备统计。不要移植 KDA、分路或直接换皮 Akari Score。 |
| 辅助小窗 | `src/renderer/src-aux-window/components/AuxWindowTitlebar.vue`、`views/{Lounge.vue,Indicator.vue}` | 可借布局与状态切换；弈册另做普通窗口的大厅摘要和匹配提示。不开游戏内注入，不复制主进程逻辑。 |
| 工具集 | `views/toolkit/Toolkit.vue`、`toolkit-styles.css` | 可复用工具页壳和反馈；客户端操作、领奖、好友变更、局内发送不移植。 |

推荐顺序：**棋子/装备/海克斯组合筛选 → 串流遮名 → 大厅小窗**。不把 LoL 的 BP、符文、回放时间轴、自动接受/排队视为独立端已支持的功能。
