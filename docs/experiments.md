# 实验复现与回放

[项目首页](../README.md) · [模型推导](modeling.md)

下列命令均从 `factorio_sim/` 执行。初次运行时生成的结果和存档只在本机保存。没有历史报告时，先运行对应实验，再运行报告核验。

## 离线产能实验

在 factorio_sim 目录使用上层 uv 项目环境。离线实验只需要 Python 和 OR-Tools（实测 9.15.6755）。

```bash
uv run --no-sync python scripts/benchmark.py
uv run --no-sync python -m unittest -v
```

instance.json 来自 FLE 0.4.3 的 default_lab_scenario 和 iron_plate_throughput。`result/benchmark.json` 记录基准存档 SHA-256、每个方案预热一次后 30 次建模及求解的中位耗时和解。时间不含游戏启动、读文件或生产模拟。主配额为 16，其余为边界实验。不同机器上耗时会变化。

## 复现初始状态

使用 Factorio 2.0.73 Headless。将 [Linux 服务器压缩包](https://factorio.com/get-download/2.0.73/headless/linux64) 解压到 `.lab/`，使可执行文件位于 `.lab/factorio/bin/x64/factorio`。服务器启动日志写入 `logs/factorio.log`。运行需要本地 UDP 34291、RCON 27091。仅回环监听。专用运行目录会被写入，避免同时启动多个实验。

```bash
# 使用已有 .lab/baseline.zip，核对哈希后逐次重载副本
uv run --no-sync python scripts/capture.py --verify
```

新建基准运行 `uv run --no-sync python scripts/capture.py`，会更新 .lab/baseline.zip、instance.json 和 scripts/lab.py 生成的 Compose 配置，之后重新运行 scripts/benchmark.py。新开局的初始化耗时会改变 tick，跨实验共享原始存档及匹配的 JSON。 .lab/ 被 Git 忽略，请单独保留基准存档。

lab 蓝图已有地形。单独使用 scripts/lab.py 的命令行种子不能保证地表种子。scripts/capture.py 在 FLE 初始化前将地表生成设置改为 44340，已生成地块保持原样。初始化任务库存、科技后暂停，移除 storage 中不能存档的 Lua 函数。此存档适合读取状态，后续在线执行需重新加载 FLE 工具脚本并避免重置世界。重载比较 tick、地表种子、角色位置、库存、已研究科技数量、原点周围 256×256 区域资源总量和铁矿坐标及储量、配方、机器参数与采矿加成，不比较整个游戏内存。

## 模型范围

固定燃烧采矿机和石炉，目标最小化两类机器总台数。60 秒平均流量满足矿石产量等于铁板产量且达到配额。单机供矿 60 × 0.25 × 1.4 = 21，石炉产量 60 / 3.2 = 18.75。机器受库存限制，矿机数量另受矿格总数限制。按 4 个窗口计算矿石和初始煤炭预算，按工作占空比估算能耗。煤按能量连续计量，不含整块分配损失。未建模电力路线、占地、传输、启停和逐 tick 生产。

Greedy 按需逐台添加，GLOP 允许分数设备，SCIP 使用整数设备和连续流量。该单链问题两类设备可独立向上取整，所以可行时 Greedy 也达到整数最优。LP 给出下界。求解器限时 60 秒，SCIP 单线程、随机种子 42。模型可行不代表游戏内通过连续三个窗口的验收。

## Phase 3 单线实机验收

在已有 .lab/baseline.zip 和本地 headless 环境下运行以下命令。

```bash
uv run --no-sync python scripts/play.py
```

每次先校验存档哈希，在 .lab/factorio/saves/phase3.zip 副本上核对初始状态。libs/layout.py 枚举铁矿北缘的 2×2 矿机位置和附近石炉位置，固定向北输送，两个燃烧机械臂均朝南取料。剔除占地重叠方案，BFS 在未占用格上寻找最短传送带路径，CP-SAT 在候选中按库存约束选择设备最少、其次离原点近的方案。仅针对该地图和单条生产线。地形和已有实体由游戏 can_place_entity 最后检查，失败时停止。

scripts/play.py 通过 RCON 在暂停时直接建造，扣除库存并一次性分配 42 块煤，未模拟角色走动和建造距离。评测时不补料。预热 3600 tick，之后三个 3600 tick 窗口每个都要求石炉完成数和木箱净增量各至少 16。`result/phase3.json` 保存布局、各窗口计数和验收结果。使用独立评测器，未调用 FLE ThroughputTask.verify。成品存档停在最后一次采样，重跑覆盖该副本与报告，基准存档不变。

## Automation science pack 红瓶

运行 `uv run --no-sync python scripts/science.py`。使用相同的基准存档及 lab 库存。固定布局适用于 seed 44340 的这张地图。两台铜矿机和三台铁矿机各直接向石炉供矿，铁板制齿轮，铜板与齿轮分别从南北两侧进入三台红瓶组装机。岸边泵、锅炉和蒸汽机供电。建造时分配 250 块库存煤，没有自动补煤。沿用 RCON 部署与独立验收，预热一分钟后连续三分钟分别检查产量和入箱量。每次运行覆盖 `result/science.json` 与 .lab/factorio/saves/science.zip。报告 details 中各行依次记录机器横坐标、累计完成次数与游戏状态码。

## Logistic science pack 绿瓶

运行 `uv run --no-sync python scripts/green.py`。脚本校验原始 .lab/baseline.zip 的哈希和开局状态，覆盖独立副本 .lab/factorio/saves/green.zip 和报告 `result/green.json`。沿用红瓶的独立验收方式，预热 3600 tick，接下来三个 3600 tick 窗口每个都要求组装机完成量和木箱净增量分别至少 16。details 每行记录设备 x、y、累计完成次数与状态码。

布局针对本地图固定。两座石炉供应铜，三座供应电路板和机械臂所需的铁板，另五座供应齿轮和传送带。机械臂与传送带由现场组装，再分两路供给三台绿瓶组装机。建造通过 RCON 一次部署并扣库存，预装 450 块煤，验收期间无补料。未模拟角色走路或长期自动供煤。

## Chemical science pack 蓝瓶（未达标）

运行 `uv run --no-sync python scripts/blue.py`。脚本在原始存档副本上部署固定生产线，写入 `result/blue.json` 和 .lab/factorio/saves/blue.zip。验收失败会在保存报告后以非零状态退出。开局库存供应煤和发动机用的 60 根管道，其他中间品由生产线制造。每次蓝瓶组装完成计 2 个，独立检查木箱净增量。预热一分钟，之后三个一分钟窗口产量和入箱量均为 2、4、4。

运行 `uv run --no-sync python scripts/blue_bound.py` 检查固定配方的乐观上界。假设不增建组装机、不换配方、不手搓，忽略运输、供电、化工、熔炼、上下游等待，并允许把预热算入可生产时间。每台二级组装机四分钟有 180 配方秒。要造 48 个蓝瓶至少要 4 台蓝瓶、3 台发动机、3 台高级电路，另需齿轮、电子电路和铜线各 1 台。库存 10 台的上界是 36 个，实际布局使用 8 台。此上界不适用于切换配方或开局自行制造更多设备的方案。

## 分阶段挑战（灰、蓝、紫、黄）

在本机配置好的 headless 环境下，依次运行以下命令。每局独立加载同一原始存档，校验哈希与开局状态。各运行使用同一端口，需串行。

```bash
uv run --no-sync python scripts/campaign.py gray
uv run --no-sync python scripts/campaign.py blue
uv run --no-sync python scripts/campaign.py purple
uv run --no-sync python scripts/campaign.py yellow
```

### 两种时间口径

前面的单线实验从开局开始计时。这里的备料时间另计。每局从零开采并分批加工，备齐最终配方的原料才开始 60 秒预热和三个连续 60 秒窗口。每个窗口分别要求新产出和新入箱均不少于 16。末端由普通机械臂从原料木箱供料，组装机生产后送入空木箱，计时期间脚本只推进 tick 和读数。组装机换配方后保留历史完成计数，因此从计时开始的基线扣除历史值，再乘每批产量。

这是有限批量的独立验收，不能用来证明冷启动、无限时长稳态或 FLE 原生 verify 通过。原始单线报告保持不变。备料阶段的主要简化是用 Lua 库存表充当无容量限制的中转仓，RCON 即时搬运、部署、回收和切换配方，忽略角色距离、仓储和运输时间。开局物品从角色库存扣除，建造、投料从中转仓扣除，矿物和产品从实机输出槽取出计入。所有采矿、冶炼、流体输送、化工、组装、供电都消耗游戏时间和实际资源。部分管道与电炉来自初始库存。

### 模型与约束

- 反向展开本局游戏配方，对批次向上取整并共享余料。根据矿种复用燃烧采矿机和木箱，分批使用十座石炉，再按配方依赖顺序复用组装机。批量受输入输出堆叠上限限制。流体由固定管网供应。
- 灰瓶分配两台末端组装机，处理石砖和钢材等不同炉料，单独计入手雷用煤。
- 蓝瓶分配五台末端组装机，先生产高级电路和发动机，避免固定占用十台以上组装机。
- 紫瓶分配三台末端组装机，开局十座电炉可作为投入品，其余现场制造。每批需 30 根铁轨。
- 黄瓶保留两台处理器组装机和一台电动机组装机连接流体管道，另外七台轮换配方。重油制润滑油，轻油暂存，硫酸缓冲罐向电池和处理器供液。末端使用三台组装机。

报告 `result/campaign/staged-颜色.json` 中 setup_seconds 为额外备料游戏秒，raw 为净原料需求（不含燃料余量），work 为计划加工批次，stages 为阶段结束时的中转仓余额，measurements 为最终计时读数。存档位于 .lab/factorio/saves/staged-颜色.zip，重跑会覆盖同色结果。四局备料和布局采用固定策略，并未求解全局最优计划。

### 为什么紫瓶和黄瓶需要另计备料时间

对于不扩建、不手搓、没有模块加成的现有 10 台二级组装机，哪怕允许瞬间换配方，开局 240 秒内可用的基础配方时间最多为 10 × 0.75 × 240 = 1800 秒。下面只计组装机工时，暂时忽略原料到达顺序、冶炼、化工、供电和运输。

- 黄瓶三个窗口至少 48 个，需要 16 批。仅最终组装、低密度结构、处理器、机器人框架和电动机就需要 16 × 21 + 48 × 15 + 32 × 10 + 16 × 20 + 16 × 10 = 1856 配方秒，尚未计入电路和发动机。
- 紫瓶同样需要 16 批。用掉开局 10 座电炉后仍需再造 6 座。按最终组装、产能插件、电炉、高级电路、电子电路、铜线、铁轨、铁棒分别计算，需 336 + 240 + 30 + 660 + 150 + 335 + 120 + 60 = 1931 配方秒。

这个下界只说明现有设备下不能从空原料冷启动通过四分钟测试。它没有排除扩建、引入不同设备等可能性。分阶段实验的备料时长也并非理论最短用时。

### 成品存档核验

运行 `uv run --no-sync python scripts/verify_campaign.py`，分别重载四个成品存档的副本，读取游戏原生生产统计和箱内数量，与报告最终读数、种子和时间逐项核对，写入 `result/campaign/campaign-audit.json`。运行 `uv run --no-sync python -m unittest -q` 检查已存报告的窗口长度、产量差值、库存和黄瓶原料扣减。单元测试本身无需启动服务器。

## 黄瓶 makespan 实测比较

在项目目录串行启动三次 Factorio，再从实测记录生成交互甘特图并独立重复求解 10 次。

```bash
uv run --no-sync python scripts/yellow_run.py
uv run --no-sync python scripts/yellow_report.py
uv run --no-sync python -m unittest -q
```

单独运行可用 `uv run --no-sync python scripts/yellow_run.py milp`，参数还支持 greedy、cp_sat。各实测写入 `result/yellow/` 下对应 JSON 与 .lab/factorio/saves/yellow-方法名.zip。timeline.html 显示三次实测的相对时间。图中求解耗时为当次运行，planning-times.json 记录另外 10 次离线求解的耗时及与当次方案相同的次数。

### 目标与可行性

对同一份 .lab/baseline.zip 验证哈希、初始 tick 和游戏状态，按游戏配方重新计算 24 批黄瓶的物料清单。所有方案沿用分阶段挑战的无限容量中转仓、RCON 瞬时搬运、相同设备布局和自动供电。共用 40 台矿机、10 个矿箱、10 台石炉、7 台通用组装机、2 台处理器组装机和 1 台电动机组装机。备料分批进行，固定批量和设备组。最终三个组装机各装配 8 批，计时窗口内不搬料。

最小化从原始 tick 到第三个正式窗口结束的游戏时间。即使提前完成，仍计满 60 秒预热及 180 秒验收。每个正式窗口要求新增产量、入箱量各至少 16。单独检查游戏原生累计产量。未通过验收的排程不参与排名。游戏暂停时的脚本执行和求解器墙钟时间单独处理。

libs/yellow_schedule.py 将备料建模为作业车间调度问题。每批有开始时间、估计工期和前置批次，同设备组内不重叠，组间允许并行。组间只在整批完成时转移产出。化工部分沿用先塑料再取硫的保守顺序。两种精确模型都使用各设备组的最早释放时间、总工作量、最短后续路径之和作为下界。固定的 14400 tick 验收时间在求解后加回。

- Greedy 按最早可以开工、同时间优先最长加工时间安排批次。
- MILP 用 SCIP 建立连续开始时间、二元先后变量与大 M 互斥约束。上界取贪心工期。
- CP-SAT 用定长区间和 NoOverlap 约束。两个精确求解器都使用单线程、随机种子 42 和 30 秒上限。

libs/dispatch.py 保留模型给出的设备顺序，在前置任务真实完工后尽早开工。额外等待按游戏 tick 记入。实际电力和流体状态由游戏处理，调度模型未逐 tick 建模。最优性证明只适用于给定批次、设备分组和工期估计。两种精确排程的模型值均为 184692 tick，实测为 184694 tick。两个铁板批次的等待时间向上取整各增加了 1 tick。

|方法|备料游戏秒|总游戏秒|正式窗口入箱|10 次离线求解中位数|
|---|---:|---:|---|---:|
|Greedy|3189.90|3429.90|27 / 18 / 18|0.153 ms|
|MILP|2838.23|3078.23|27 / 18 / 18|85.83 ms|
|CP-SAT|2838.23|3078.23|27 / 18 / 18|554.72 ms|

每种方法实机运行一次，另外 10 次仅重复建模和求解，均复现了对应排程。此前 `result/campaign/staged-yellow.json` 的串行基线总用时 5828.08 游戏秒。与串行基线比较包含了并行执行和拆批带来的收益，三种方法之间的比较则固定上述条件。

可单独运行 `python3 -m scripts.yellow_certificate` 查看不依赖 OR-Tools 或游戏的[最优性证书](modeling.md#采矿顺序为何影响最优值无需求解器的证书)。甘特图仅在三份报告的批次模型和验收时长与当前模型一致时附加“模型解释”，与实际时间轴分开显示。

## 单地图 Factory Replay

直接用浏览器打开 `result/replay/milp.html`。选择检查点后点播放，返回键回到所选起点。滚轮缩放、拖动地图或时间轴，悬停查看设备与配方。地图渲染来自本项目下的 Huzoc Factory Timelapse viewer。HTML 已内嵌数据，离线打开即可。

从项目根目录运行以下命令可重新录制一个已有的排程。milp 可换为 greedy 或 cp_sat。录制需要本地 Factorio 与基准存档，打包步骤需要 factorio/timelapse-viewer/viewer.js。

```bash
uv run --no-sync python scripts/record_replay.py milp
uv run --no-sync python replay/build.py milp
```

检查点是实测时间点，不是可继续操作的游戏存档。JSON 保存开局资源位置和水域、动态设备位置与状态、中转仓、容器和黄瓶数量。备料最长间隔 600 tick，最后四分钟间隔 60 tick。显示最近一次实测状态，不对采样间隔内的运动做推断。导出前核对原报告的批次起止时间与各窗口的产量、入箱数。

## Factory Replay 后台服务

浏览器打开 [本机回放库](http://127.0.0.1:8090/)。选录制，再选检查点，点播放。拖到任意位置后点“保存检查点”，可在当前浏览器保留该位置，也可以收藏更新后的网址。URL 的 tick 是绝对游戏 tick，例如 [MILP 黄瓶预热](http://127.0.0.1:8090/?run=milp&tick=172376)。画面显示该时刻最近一帧。新录制 JSON 写入 `result/replay/` 后点“刷新”即可使用，无需 build.py。只有 ZIP 的成品快照不含历史帧。

服务只读、仅监听本机，使用当前用户的临时 systemd 单元。在项目目录启动新会话的服务：

```bash
systemd-run --user --unit=factorio-replay --collect --property=Restart=on-failure --working-directory="$PWD" /usr/bin/python3 "$PWD/replay/serve.py" --port 8090
systemctl --user status factorio-replay
systemctl --user stop factorio-replay
```

也可前台运行 `python3 replay/serve.py --port 8090`。录制新数据使用 `uv run --no-sync python scripts/record_replay.py cp_sat` 等命令，播放已有录制不依赖运行中的游戏服务器。

### npm 开发入口

在项目根目录运行 `npm run dev`，打开 http://127.0.0.1:8091/ 。只需 npm 和 Python 3，无需 npm install。脚本在前台启动同一个 Python 回放服务，Ctrl+C 停止。可用 `npm run dev -- --port 8100` 指定其他端口。开发端口与 8090 后台服务共享录制目录，浏览器的自定义检查点按端口分别保存。

前端使用 HTML、CSS、原生 JavaScript 和 Canvas 2D。修改前端后刷新页面，修改 Python 服务代码后重启开发进程。
