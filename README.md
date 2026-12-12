# 弈册 · TFT Desk

面向国服云顶独立客户端的 Windows 只读战绩面板。v0.4.4 压缩了战绩卡片，支持 S18、S19 本地图标：用星级颜色区分棋子边框和上方星级，悬停棋子、装备或羁绊查看可用说明。无需 Akari 或第三方账号，不是 Riot 或腾讯的官方工具。

大厅每名已核实队员各显示一张横向信息卡：可读的账号等级和公开 Riot ID 后缀、前四率、平均名次、吃鸡率与常见弈子。最近七局各显示该棋手的全部结算弈子、星级、人口和可读的羁绊；悬停弈子可查装备，点击对局可跳到八人结算。布局参考 League Akari v1.5.1 的 `PlayerInfoCard`，并依据其 MIT 许可证作适配；见 `THIRD-PARTY-NOTICES.md`。

## 启动

1. 打开国服云顶独立客户端并登录。
2. 双击 `TFTDesk-v0.4.4.exe`。它用本机 Microsoft Edge 或 Google Chrome 打开独立应用窗口，不显示地址栏和浏览器标签。关闭主窗口即可退出。
3. 顶部页签可切换当前大厅棋手；点击「搜索」或按 Ctrl+K，可在本机大厅和已读取的近期对局中搜索，不能搜索全服玩家。点击某局展开八人结算阵容、弈子星级、装备、羁绊和可读取的海克斯。左侧可切换战绩、对局、自动化和工具集。
4. 右上角调色盘和 Akari 一样按系统、亮色、暗色分组。主题会保存到 `%LOCALAPPDATA%\TFTDesk\appearance.json`，不写入游戏配置；重新启动时保留。
5. 大厅自动同步默认开启，可在「自动化 → 对局流程」关闭。弈册约每秒检查房间，只有成员变化才按需补读资料。匹配确认提醒与跳转默认关闭，不能代为确认。
6. 「工具集」提供连接诊断、离线图鉴、名次分布和手动 CSV 导出。导出仅包含日期、队列编号、赛季、名次和时长，不含棋手名与标识。
7. 右上角 **OP.GG** 打开独立小窗；图钉可切换置顶。阵容梯队和强化图鉴按需从 OP.GG 公共 MCP 读取，不用登录、不带任何本机战绩或棋手标识。上游未提供国服分区筛选；强化图鉴不是胜率榜，未提供的站位不会补造。S19 名称与图标从单独的离线图鉴读取，不影响原战绩页。

8. 右上角 **Mini** 打开参考 Akari Mini 的深紫大厅辅助窗，支持单独置顶。它读取当前队列和大厅，并在日志中检测到匹配确认时提示手动接受，不显示服务器倒计时。「知道了」只收起本次提醒。自动接受和自动匹配均不可用。

源码版在项目目录执行 `python app.py`（Windows Python 3.10+，运行时仅使用标准库）。`python app.py --check` 仅输出一次脱敏的连接、队列与战绩检查，不启动窗口。`python -m unittest discover -s tests -v` 运行测试。构建 EXE 和运行 Windows 浏览器界面验收前，执行 `python -m pip install -r requirements-dev.txt`。

## 当前边界

- 大厅状态和队列来自 TFT.log；完整名单来自日志快照，经本地 LCU 关联队伍 ID 后才展示。同步速度受客户端日志更新时间限制，不保证每次成员变更都有事件；没有确认时只显示本人战绩，不用 LoL 房间补数据。
- 本人及已确认同队成员按本机 API 查询。搜索只匹配这些已验证的大厅棋手及本人近期历史中精确识别的棋手；使用模糊昵称或无法唯一识别的名字不会发起全服查询。客户端可能拒绝某位棋手的资料或历史查询，界面直接显示不可用。历史列表以接口返回为准，不保证最新。战绩统计只对逐局精确匹配棋手身份的结果计算。
- 对局详情是历史结算数据，不抓当前对局对手、不同步实时棋盘。自动接受、自动排队和自动重连的独立端动作未验证，不执行，也不模拟输入、开机自启或复刻仅适用于英雄联盟的工具。
- 本机浏览器服务只监听 `127.0.0.1`，不上传、不落盘战绩，仅 GET 请求有限的本机 LCU 接口。游戏本机接口不是公开承诺的 API，客户端更新可能不兼容。
- 原离线中文资源名与棋子头像来自 [CommunityDragon 16.17](https://raw.communitydragon.org/16.17/cdragon/tft/zh_cn.json)。S18 战绩的图标与说明来自 CommunityDragon 16.18；私人构建可运行 `python scripts/build_history_s18.py`。S19 战绩优先使用可选的本机图鉴：Riot Data Dragon 16.24.1 提供名称与图标，另可在生成时传入本地整理的 OP.GG S19 描述记录。其他赛季使用原头像与名称，缺少资源时回退为文字；战绩页不联网补图。
- 界面布局参考 [League Akari v1.5.1](https://github.com/LeagueAkari/LeagueAkari/tree/v1.5.1)，是弈册独立实现，不使用 Akari 标志或客户端功能。

## 构建 Windows 便携版

在 Windows 源码目录执行：

```powershell
python -m pip install -r requirements-dev.txt
$data = @('--add-data', "$($PWD.Path)\web:web", '--add-data', "$($PWD.Path)\THIRD-PARTY-NOTICES.md:.")
if (Test-Path -LiteralPath assets -PathType Container) { $data += @('--add-data', "$($PWD.Path)\assets:assets") }
python -m PyInstaller --noconfirm --onefile --windowed --name TFTDesk-v0.4.4 @data app.py
```

产物为 `dist/TFTDesk-v0.4.4.exe`。不需要管理员权限或用户安装 Python。私人构建可先执行 `python scripts/build_history_catalog.py` 生成可选 S19 资源；如已有本地提取的 OP.GG S19 JSON 记录流，可加 `--opgg-rsc 路径` 补充说明。未确认授权的资源与含资源的安装包不要公开分发。

## 源码与分发

公开源码不包含本地图鉴数据与头像；缺少这些可选文件时，程序仍可运行，但离线图鉴和部分本地化名称、图标不可用。便携 EXE 的资源包也须先确认素材再分发权限。`THIRD-PARTY-NOTICES.md` 中的 MIT 条款只适用于 League Akari 复用部分，不等于本项目整体采用 MIT 许可。本项目尚无统一开源许可证，公开发布前应由作者选定许可证并核对全部第三方声明。
