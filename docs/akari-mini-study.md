# Akari Mini 源码精读：大厅、匹配与接受

上游：[League Akari v1.5.1](https://github.com/LeagueAkari/LeagueAkari/tree/14557723706ccc0e0a9d62c470141d4cb7190fcd)。图中是「League Akari - Mini」的大厅视图，不是 OP.GG 窗。以下将源码行为、国服云顶独立端既有观察和拟复用范围分开。

## 小窗与数据流

- `src/main/shards/window-manager/aux-window/{window,state}.ts`：默认和最小窗口尺寸均为 `340 × 420`，无框、不可最大化，记录位置和尺寸，默认置顶及按阶段显隐。自动显隐观察 LoL `gameflow.phase`，大厅、匹配中、待确认、非观战选人显示；断开客户端则隐藏。标题栏关闭是隐藏，不是关闭主进程或停用自动化。
- `src/renderer/src-aux-window/App.vue` → `components/AuxWindowTitlebar.vue` + `views/Indicator.vue`。`Indicator` 负责在大厅、选人和占位页之间切换；`views/Lounge.vue` 负责中央模式图标、状态、倒计时、取消等内容；`components/LoungeOperations.vue` 负责底部的设置，匹配一行展开后可设置最低人数、等待时间、是否等待已邀请成员。显示用的倒计时依据主进程 `willAcceptAt` / `willSearchMatchAt`，不是服务器剩余时间。
- `src/main/shards/league-client/index.ts:503` 订阅 `OnJsonApiEvent`，按 URI 分发。`lc-state/index.ts:106,139,429` 在连接时初始化 LoL 阶段/会话与大厅，后续由事件更新；`readyCheck` 与匹配搜索状态在这段逻辑仅由事件更新，断线清空。`src/renderer-shared/shards/auto-gameflow/index.ts:53,69` 的底部开关修改设置，不模拟鼠标。`src/main/shards/league-client-ux/context.ts` 的 Windows 自动发现目标为 `LeagueClientUx.exe`，并非 `TFTTencentClient.exe`。

## 两个独立控制器

| 动作 | 原版触发与取消 | 实际 LoL 客户端调用 |
| --- | --- | --- |
| 自动匹配 | `auto-gameflow/state.ts:145`：有大厅、非自定义、本人为房主、无正在等待的惩罚、满足最低人数、视设置等待邀请、且 `canStartActivity` 决定可开始。`matchmaking-controller.ts:52,153` 在条件满足后启动计时，条件消失或开关关闭时取消。源码默认关闭、等待 5 秒、最低 1 人、等待邀请中成员开启。 | `POST /lol-lobby/v2/lobby/matchmaking/search`。原版停止排队用同一路径的 `DELETE`。 |
| 自动接受 | `auto-gameflow/lobby-flow-controller.ts:25` 在阶段进入 `ReadyCheck` 且开关已打开时安排；离开该阶段、收到本人已接受或拒绝、关闭开关、取消本次都会清掉未发送的任务。默认关闭，延时 0 秒。 | `action-controller.ts:65` 到点调用 `POST /lol-matchmaking/v1/ready-check/accept`。接受和拒绝还有独立手动入口。 |

HTTP 封装在 `src/shared/http-api-axios-helper/league-client/{lobby,matchmaking}.ts`。这里的路由是引用上游源码，不是国服独立端接口验证结果。

### 不适合照抄的行为

- 自动接受的调度 watcher 只看阶段；在已弹出的 `ReadyCheck` 内才把开关拨开，不会因开关变化新建该次任务。点击「取消本次自动接受」不会关总开关；`Lounge.vue:196` 的「取消本次自动匹配」却先关总开关。关闭小窗本身也不会关任一开关。
- 排队/接受的计时回调发请求前没有再次读取并核对房间或该次确认身份，不应把这套定时逻辑误当成可确认当前对象的通用控制器。原版还有自动重排与聊天倒计时等额外行为，不属于弈册小窗的复用范围。

## 弈册对应能力与缺口

| 项目 | 已有证据 | 暂不能断言 |
| --- | --- | --- |
| 大厅与模式 | `tft_client.py:144` 用 `/lol-lobby/v1/parties/player` 和 TFT 自己的日志互证，`/api/room` 给出模式、房态和可确认的人数。 | 人数、房主身份不能推导出 `canStartActivity`、未完成邀请、惩罚状态或当前可排队。 |
| 对局确认 | `/api/activity` 从本机日志识别 `Match found, showing AFK Check Modal`；`tft_model.py:64` 有时间戳、过期与清除规则；`tests/test_activity.py` 覆盖合成信号。 | 30 秒是弈册的提醒有效窗口，不是服务器倒计时或实机确认截止；未验实机待确认、取消、匹配阶段事件。 |
| LoL 路由与事件 | 既有只读探测在非确认阶段见 `gameflow-phase = None`，旧大厅与 ready-check GET 返回 404；WebSocket 有过 101 握手。 | 404 不能证明活跃阶段无兼容接口，101 也不能证明 TFT 投递 `Lobby / Matchmaking / ReadyCheck` 或其等价事件。没有发送排队、接受或拒绝请求。 |

## 复用结论

保留 Mini 的紧凑布局（标题栏、中央模式/阶段、底部两行）、阶段驱动结构与清楚的取消语义。弈册 `app_window.py` 的 `Companion` 可提供独立进程与原生置顶，但现在路径、尺寸和窗口标题绑定 OP.GG，需要参数化并保留两窗独立身份；Edge/Chrome 的原生边框不等于 Akari 无框窗口，不能称像素级一致。数据只接 `/api/room` 和 `/api/activity`，不加载战绩也不点击游戏；自动化没有支持时不显示成可操作状态。要验证独立端流程，下一次应由用户正常操作，旁读房间 → 匹配 → 待确认 → 手动响应的最小脱敏状态与时间，再判断有无可靠接口，不从空闲状态推断。

验证：本轮核对上游固定提交并确认工作树无改动；弈册现有测试 `python -m unittest discover -s tests -q` 为 39/39。测试不是独立端真实比赛验证。只新增此调研文档，不改弈册程序或设置，不部署、不操作游戏。
