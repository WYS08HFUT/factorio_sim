# Factorio 工厂建模与生产调度

中文 · [English](README.en.md)

在同一张地图、同一批设备和相同初始库存下，怎样更早交付一批科技包？本项目把问题拆成**产能规划、二维布局、生产调度**三步，用 OR-Tools 求解，再由 Factorio 实际运行生产线，检查每分钟的产量和入箱量。

[建模与求解](docs/modeling.md) · [实验复现与回放](docs/experiments.md) · [早期选题调研](docs/RECOMMENDATIONS.md) · [引用与致谢](#引用与致谢)

## 黄瓶实验结果

三种算法都从 `default_lab_scenario` 的同一份基准存档启动，地表种子为 `44340`。目标是最小化从开局到最后一个验收窗口结束的游戏时间（makespan）。**备料、60 秒预热和三个 60 秒验收窗口全部计时**。每个正式窗口都要新生产并入箱至少 16 个黄瓶。

| 排程方法 | 备料时间 | 总游戏时间 | 三个窗口入箱数 | 离线建模与求解中位数 |
|---|---:|---:|---|---:|
| Greedy | 53:09.90 | 57:09.90 | 27 / 18 / 18 | 0.153 ms |
| MILP（SCIP） | 47:18.23 | 51:18.23 | 27 / 18 / 18 | 85.83 ms |
| CP-SAT | 47:18.23 | 51:18.23 | 27 / 18 / 18 | 554.72 ms |

两种精确算法都比贪心方案节省 **351.67 游戏秒（10.25%）**。三个方案的末端设备和产量一致，差别出在上游备料顺序。精确排程让电动机和处理器更早开工，缩短了最后一批原料的等待时间。

**模型解释：** 先采铁能让共享熔炉更早开工。在相同固定批次模型中，先铜后铁的任意排程至少比最优值慢 88 游戏秒。可用 `python3 -m scripts.yellow_certificate`（仅需 Python 标准库）复算 184,692 tick 的最优值及铜优先下界；[推导与验证](docs/modeling.md#采矿顺序为何影响最优值无需求解器的证书)。这不是新增的游戏实测。

游戏时间来自每种方法一次完整实测，求解耗时来自额外 10 次离线运行。备料时使用脚本即时搬运和无容量上限的中转仓，最终四分钟由游戏设备自动生产。结论适用于当前批量、设备分组与搬运假设，不能推断长期稳态产量或整张地图的全局最优值。

## 快速开始

在本目录执行。上层 uv 项目已声明 Python 3.14、FLE 和 OR-Tools 依赖。首次配置环境时先在 uv 项目根目录运行 `uv sync`。已有环境可直接运行以下离线实验。

```bash
uv run --no-sync python scripts/benchmark.py       # 铁板产能规划
uv run --no-sync python scripts/yellow_schedule.py # 黄瓶三种排程，无需启动游戏
uv run --no-sync python -m unittest -v
```

实机复现需要 Factorio 2.0.73 Headless 和与 `instance.json` 匹配的 `.lab/baseline.zip`。新环境按[实验指南](docs/experiments.md)准备基准。新建基准会更新输入，跨算法比较必须共用同一份存档。

```bash
uv run --no-sync python scripts/yellow_run.py          # 依次实测三种方法
uv run --no-sync python scripts/yellow_report.py       # 生成 result/yellow/timeline.html
uv run --no-sync python scripts/record_replay.py milp  # 录制已实测的 MILP 排程
npm run dev                                   # 回放服务，端口 8091
```

回放需要本地 Factory Timelapse 源码。若 `factorio/` 尚不存在，可在本目录执行以下命令获取实验使用的版本。

```bash
git clone https://github.com/huzoc/factorio.git factorio
git -C factorio checkout 80d8d4385ca68e29b29d87d1509ca7c2246bc9f8
```

打开[开发服务](http://127.0.0.1:8091/)或已启动的[后台服务](http://127.0.0.1:8090/)，选择录制、检查点，再点击播放。已有录制无需启动游戏。

## 代码与数据

- [libs/](libs/) 存放可复用的模型与游戏接口。铁板求解见 [capacity.py](libs/capacity.py)。黄瓶由 [yellow_schedule.py](libs/yellow_schedule.py) 排程，再由 [dispatch.py](libs/dispatch.py) 按实际游戏进度执行。
- [scripts/](scripts/) 存放实验入口。支持直接运行脚本，也支持模块方式，例如 `uv run --no-sync python -m scripts.yellow_schedule`。
- [test/](test/) 存放单元测试和实测报告回归测试。运行 `uv run --no-sync python -m unittest discover -s test -v`。缺少本地实验数据时，依赖这些数据的检查会跳过。
- [replay/](replay/) 独立维护回放服务、离线打包工具和前端资源。保留 `replay/serve.py` 供 systemd 和 npm 启动。

| 入口 | 用途 |
|---|---|
| [capture.py](scripts/capture.py)、[lab.py](scripts/lab.py)、[instance.json](instance.json) | 初始化环境、提取固定输入、验证存档 |
| [benchmark.py](scripts/benchmark.py)、[layout.py](libs/layout.py)、[play.py](scripts/play.py) | 铁板产能、布局、实机验收 |
| [science.py](scripts/science.py)、[green.py](scripts/green.py)、[blue.py](scripts/blue.py)、[blue_bound.py](scripts/blue_bound.py) | 红绿蓝瓶固定生产线与蓝瓶产能上界 |
| [campaign.py](scripts/campaign.py)、[verify_campaign.py](scripts/verify_campaign.py) | 分阶段备料、原生生产统计核验 |
| [yellow_schedule.py](scripts/yellow_schedule.py)、[yellow_run.py](scripts/yellow_run.py)、[yellow_report.py](scripts/yellow_report.py) | 黄瓶排程、事件驱动执行、实测甘特图 |
| [record_replay.py](scripts/record_replay.py)、[replay/](replay/) | 实际状态采样、只读回放服务与 Canvas 地图 |
| [experiment_paths.py](libs/experiment_paths.py)、[test/](test/) | 结果路径和回归测试 |

以下目录由 Git 忽略。保留在本地的 `instance.json` 是离线输入，随源码管理。

| 路径 | 内容 |
|---|---|
| `result/` | 铁板基准、单线报告；`campaign/` 分阶段报告；`yellow/` 调度与甘特图；`replay/` 帧数据和可选离线页；`archive/` 历史试跑 |
| `logs/` | 实验日志和最近一次 headless 运行的 `factorio.log` |
| `.lab/` | 游戏安装、配置、基准存档、运行副本和临时文件 |
| `factorio/` | 独立的 Huzoc 上游 Git 检出，仅回放需要 |

未生成报告时，测试会跳过依赖该报告的核验，离线模型测试仍可运行。发布实验时请单独保存对应的存档哈希、报告和版本信息。

## 引用与致谢

- 感谢 **Wube Software** 开发 [Factorio](https://factorio.com/)。本项目使用其 2.0.73 无界面服务器、原版配方、Lua 接口和生产统计。采矿、冶炼、耗电、化工和最终组装由游戏执行。游戏程序与素材不随本项目提交。
- 感谢 **Jack Hopkins 等作者和 Factorio Learning Environment 贡献者**。本项目使用 [FLE](https://github.com/JackHopkins/factorio-learning-environment) 0.4.3 的实验场景、起始库存、科技初始化、任务定义及配额，并通过 `FactorioInstance` 建立基准。研究背景见 [Factorio Learning Environment 论文](https://arxiv.org/abs/2503.09617)。本项目自行实现了连续三窗口验收，结果不等同于 FLE 官方榜单成绩。
- 感谢 **Huzoc** 的 [Factory Timelapse](https://github.com/huzoc/factorio/tree/80d8d4385ca68e29b29d87d1509ca7c2246bc9f8)。[renderer.py](replay/renderer.py) 从本地上游 `viewer.js` 复用地图绘制和坐标转换代码。回放采样、切换录制和检查点管理由本项目实现。
- 感谢 [Google OR-Tools](https://github.com/google/or-tools) 和 [SCIP](https://www.scipopt.org/) 开发团队提供 GLOP、SCIP 和 CP-SAT 等求解工具。实验环境使用 OR-Tools 9.15.6755。
