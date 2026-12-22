# FLE × OR-Tools 问题推荐

> 本文保留项目初期的选题与备选方法。已实现内容见[项目首页](../README.md)和[建模说明](modeling.md)。

> 目标：在 `factorio_sim/` 中构建可离线求解、并可接入 Factorio Learning Environment (FLE) 的 OR-Tools 求解器/仿真模块。
>
> 调研依据：本地 FLE `0.4.3` 源码与任务定义，以及 FLE 论文、Factorio-SAT、Factorio 线性规划等公开资料。

---

## 1. FLE 现状与可用数据

当前环境中安装的 `factorio-learning-environment==0.4.3` 提供：

- **lab-play 吞吐任务（24 个）**：通常要求在 60 游戏秒内自动生产 16 个物品（流体类为 250）：
  - 材料/部件：`iron_ore_throughput`、`iron_plate_throughput`、`steel_plate_throughput`、`iron_gear_wheel_throughput`、`electronic_circuit_throughput`、`advanced_circuit_throughput`、`processing_unit_throughput`、`engine_unit_throughput`、`battery_throughput`、`plastic_bar_throughput`、`low_density_structure_throughput`、`inserter_throughput`、`piercing_round_throughput`、`stone_wall_throughput`
  - 科技包：`automation/logistics/chemical/military/production/utility_science_pack_throughput`
  - 流体/化工：`crude_oil_throughput`、`petroleum_gas_throughput`、`sulfur_throughput`、`sufuric_acid_throughput`
- **unbounded / open-play 任务**：`iron_gear_wheel_throughput_unbounded...`、`open_play`、`open_play_production`
- **多智能体任务**：`iron_plate_throughput_multiagent_free`、`iron_plate_throughput_multiagent_impostor`、`iron_plate_throughput_multiagent_distrust`
- **FLE 工具**：`place_entity`、`place_entity_next_to`、`connect_entities`、`set_entity_recipe`、`get_prototype_recipe`、`get_entities`、`get_entity`、`nearest`、`nearest_buildable`、`get_resource_patch`、`rotate_entity`、`craft_item`、`insert_item`、`extract_item`、`harvest_resource`、`move_to`、`sleep` 等。
- **观测数据**：实体及其位置/状态、库存、生产 `flows`、价格表 `price_list`、`research`、`score`/`automated_score`、`map_image` 等。
- **任务判定**：`ThroughputTask.verify()` 通过 `sleep(60)` 后统计目标实体的动态吞吐，取多次中的最大值与 quota 比较。

> 注意：运行真实 FLE 任务需要 Factorio 服务器（通常通过 Docker 集群）。`factorio_sim/` 可以先做离线建模与仿真，再接入 FLE 执行层。

---

## 2. 推荐问题（按优先级排序）

### 优先 1：生产配方配比与产能规划（LP / MIP / CP-SAT）

**适合任务**：所有 throughput 任务，尤其 `automation_science_pack_throughput`、`electronic_circuit_throughput`、`advanced_circuit_throughput`、`processing_unit_throughput`、`plastic_bar_throughput`、`petroleum_gas_throughput`。

**问题定义**：在满足目标产物吞吐要求的前提下，确定每种配方/每类机器的运行速率和数量，优化机器数量、原料消耗、电力或占地。

**OR-Tools 建模**：

- 连续版本（`pywraplp` + GLOP/SCIP）：
  - 变量 `x_r >= 0`：配方 `r` 的每秒执行次数（或每秒产物数量）
  - 物料平衡约束：每个中间物品的总产出 >= 总消耗 + 目标产出
  - 机器容量约束：每种机器上的配方速率之和 <= 机器数量 × 单机速率
  - 原料约束：铁矿石、铜矿石、煤、原油、水等不超过矿点/泵的供应上限
- 整数版本（CP-SAT 或 SCIP）：
  - `n_m ∈ Z+`：机器数量
  - `y_r ∈ {0,1}`：是否选择某个替代配方（如基础/高级石油处理、重油/轻油裂化、固体燃料路线）
  - 机器数量与配方速率通过大 M 或 `OnlyEnforceIf` 关联
- 目标函数示例：
  - 最小化机器总数
  - 最小化总电力/燃料消耗
  - 最小化原料消耗或总成本
  - 多目标可加权或分阶段求解

**特别适合 LP 的例子**：石油化工任务存在多输入/多输出/副产品（重油、轻油、石油气、润滑油），不同配方互相耦合，正是线性规划/混合整数规划的典型场景。

**数据来源**：FLE 的 `get_prototype_recipe()` 返回配方的 ingredients、products、crafting time、category；可在离线阶段缓存为 JSON。

**建议输出**：

```json
{
  "recipes": {
    "iron-plate": {"machines": 4, "rate_per_min": 16},
    "iron-gear-wheel": {"machines": 6, "rate_per_min": 16}
  },
  "raw_inputs_per_min": {"iron-ore": 16, "coal": 2},
  "machines_total": 10
}
```

**接入 FLE**：根据输出生成代码，调用 `place_entity` / `set_entity_recipe` / `connect_entities` 搭建产线，再用 `sleep(60)` 检查吞吐。

---

### 优先 2：局部产线布局与实体放置（CP-SAT）

**适合任务**：所有需要自动搭建产线的任务，尤其是 `automation_science_pack_throughput`、`electronic_circuit_throughput`、`iron_plate_throughput`。

**问题定义**：在给定可建造区域内，为机器、机械臂、箱子、传送带/管道、电线杆选择位置与方向，使布局满足连接和工艺要求，并优化占地、成本或路径长度。

**CP-SAT 建模**：

- 决策变量：
  - 每个实体的 `x, y ∈ Z`（网格坐标）
  - 方向 `d ∈ {0,1,2,3}`
  - 可选布尔变量表示是否放置某类实体
- 约束：
  - **不重叠**：考虑建筑碰撞箱（assembling machine 3×3、chemical plant 3×3、oil refinery 5×5、furnace 2×2 等），用 `AddNoOverlap2D` 或位置域 + 两两析取
  - **工艺连接**：机械臂必须同时邻接其取货源和放货目标；管道/传送带连接端点必须匹配
  - **配方机器邻接**：输入/输出箱、机械臂、组装机之间的相对位置
  - **电力覆盖**：使用 set-cover/覆盖约束保证每个用电设备位于至少一个电线杆覆盖范围内，并保证电线杆之间连通
  - **区域限制**：从 FLE `get_entities` / `can_place_entity` / 地图图像分析获得可放置区域，避开矿点、水体、已有实体
  - **流平衡**（可选）：若同时优化传送带，可对格子物流网络建流量守恒约束
- 目标：最小化 bounding box 面积、机器间总距离、传送带/机械臂数量、电线杆数量，或满足吞吐前提下的最小成本

**推荐切入方式**：先做局部可平铺单元，而不是整张地图：

1. 熔炉阵列单元（熔炉 + 机械臂 + 传送带 + 电线杆）
2. 单条自动科技包生产单元
3. 给定机器列表，优化其紧凑布局与机械臂/箱子连接
4. 规模变大后，按“生产单元”分解为多个小 CP-SAT，再用全局图连接

**与 FLE 接口**：求解器输出 `(prototype, x, y, direction)` 列表；使用 `place_entity` 放置机器和机械臂，`connect_entities` 自动铺设传送带/管道/电线。

---

### 优先 3：传送带 / 分流器 / 机械臂物流容量优化（CP-SAT / min-cost flow）

**适合任务**：`iron_plate_throughput`、`iron_gear_wheel_throughput`、`electronic_circuit_throughput`、`automation_science_pack_throughput`。

**问题定义**：

- 判断/构造满足目标吞吐的传送带网络
- 合成或优化 balancer（多输入多输出均衡分流）
- 决定机械臂类型/数量与传送带等级是否满足节拍

**OR-Tools 建模**：

- **流量层**（`ortools.graph` 最大流/最小费用流 或 CP-SAT）：
  - 格子/端口有向图中，每条边流量为每秒物品数
  - 节点流量守恒
  - 边容量 = 传送带速度（随传送带等级变化）
  - splitter 满足输入总量 = 输出总量，且可按规则分流
  - 源（矿机/熔炉/组装机输出）与汇（组装机输入）的吞吐约束
- **放置/选择层**（CP-SAT）：
  - 选择哪些格子放 belt / underground-belt / splitter
  - 方向变量与相邻格连接
  - 机械臂位置、方向和类型选择（普通/快速/长臂/集装）
  - 抓取/放置频率约束

**参考先例**：社区已有用 SAT/MIP 自动合成 Factorio balancer 的项目（Factorio-SAT），以及把传送带平衡形式化为流优化的工作。

**factorio_sim 可实现目标**：

1. 先建立传送带/机械臂吞吐与容量的离散事件仿真器
2. 用 CP-SAT 校验给定拓扑能否达到目标速率
3. 小规模离线合成 2×2 / 4×4 / 4×4→2×4 等 balancer 布局
4. 在 FLE 中验证实际 60 秒产量与瓶颈

---

### 优先 4：电力杆放置与发电容量规划（CP-SAT / MIP）

**适合任务**：所有需要供电的 throughput 任务，以及 open-play 扩张阶段。

**问题定义**：

- 给定用电设备位置，选择最少电线杆位置并保证所有设备被覆盖且电网连通
- 给定负载，决定锅炉 : 蒸汽机 : 离岸泵比例（或太阳能板 : 蓄电池比例），保证持续供电

**建模方式**：

- 电线杆覆盖是一个带连通约束的集合覆盖问题：
  - 候选位置为可建造网格点
  - 覆盖约束：每个用电设备至少被一个选中电线杆覆盖
  - 连通性约束：选中的电线杆形成连通网络（可用流/父节点变量或逐步割平面）
  - 目标：最少电线杆或最短连线长度
- 发电配比：
  - 用 LP/MIP 建模锅炉耗煤、蒸汽机发电、泵供水，以及峰值/平均功率约束
  - 可加入燃料库存和输送能力约束
- 工具：CP-SAT 处理放置与连通，MIP/LP 处理发电与燃料比例

**FLE 数据**：起始库存包含 `medium-electric-pole`、`boiler`、`offshore-pump`、`steam-engine`；实体状态和 observation 可用于验证是否缺电。

---

### 优先 5：资源点选择与连接网络（Steiner 树 / MIP / min-cost flow）

**适合任务**：`iron_ore_throughput`、`crude_oil_throughput`、`open_play`。

**问题定义**：在多个矿点/油田/水源中决定开采哪些点，以及如何连接到工厂中心，最小化总距离/建设成本，同时满足目标产能。

**建模方式**：

- 从 FLE `get_resource_patch()`、`nearest_buildable()` 以及地图数据提取候选资源点、储量和到中心的距离
- 决策变量 `y_p ∈ {0,1}` 是否连接资源点 `p`，`f_p` 开采量
- 产能约束：Σ `f_p` >= 需求，且 `f_p <= capacity_p * y_p`
- 连接成本：树上选边，或使用 Steiner 树/MST/prize-collecting Steiner tree；小规模可直接 CP-SAT 建模为单商品流 + 选边
- 目标：最小化连接距离/传送带/管道成本，或最大化净收益

**输出**：矿点选择、每点矿机/泵数量、连接路径及所需传送带/管道/电线。

---

### 可选：Open-play 生产组合与扩张排序（MILP / CP-SAT）

**对应任务**：`open_play`、`open_play_production`。

**问题定义**：在有限起始库存、资源点、空间和时间内，选择生产哪些物品、建设哪些产线、何时扩张，以最大化累计生产价值（FLE observation 提供 `price_list` 和 `flows`）。

**建模方式**：

- 配方/产品选择用 MILP/CP-SAT，目标为生产价值或最终 score 的线性近似
- 建设阶段排序使用 CP-SAT 调度：前置依赖（采矿 → 冶炼 → 组装 → 科技包）、机器/原料库存约束、时间窗
- 可加预算/库存上限、电力上限、空间上限
- 适合做“分阶段规划器”：每个阶段解一次静态 LP/MIP，得到下一步应建的设备与配方

---

### 可选：多智能体任务分配与调度（CP-SAT）

**对应任务**：`iron_plate_throughput_multiagent_free`（合作型）。

**问题定义**：将子任务（供电、采矿、冶炼、运输、扩展）分配给两个 agent，满足任务依赖关系并最小化完成时间。

**建模方式**：

- 任务 DAG：如 采矿 → 熔炼 → 运输 → 供电
- 决策变量：任务到 agent 的分配、任务开工/完成时间
- 约束：资源/机器库存、区域冲突（避免两个 agent 在同一区域拆除/建造冲突）
- 目标：最小化 makespan 或最大化 60 秒吞吐
- 工具：CP-SAT；若任务涉及空间移动可结合路径规划/路由算法

> `impostor` / `distrust` 涉及对抗与信息不对称，不适合作为 OR-Tools 优化的首选问题。

---

## 3. 对比与落地建议

| 优先级 | 问题 | 对应 FLE 任务示例 | OR-Tools 工具 | 难度 | 主要输出 |
|---|---|---|---|---|---|
| 1 | 配方配比与产能规划 | `automation_science_pack_throughput`、`petroleum_gas_throughput` | `pywraplp` LP/MIP、CP-SAT | 低-中 | 机器数量、配方速率、原料需求 |
| 2 | 局部产线布局 | 任意自动化任务 | CP-SAT | 中 | 实体坐标/方向/类型 |
| 3 | 传送带/分流器/机械臂容量 | `iron_plate_throughput`、`electronic_circuit_throughput` | CP-SAT、min-cost flow | 中-高 | 传送带/分流器/机械臂配置 |
| 4 | 电力杆放置与发电比例 | 所有用电任务 | CP-SAT、MIP | 中 | 电线杆位置、发电设备配比 |
| 5 | 资源点选择与连接 | `iron_ore_throughput`、`crude_oil_throughput` | Steiner tree、MIP、网络流 | 中-高 | 资源点选择与连接方案 |
| 6 | Open-play 产品组合/扩张排序 | `open_play_production` | MILP、CP-SAT | 高 | 阶段建设计划 |
| 7 | 多智能体任务分配 | `iron_plate_throughput_multiagent_free` | CP-SAT | 中-高 | 任务分配与调度表 |

---

## 4. 建议的 `factorio_sim` 实施路线

### Phase 1：离线建模与数据层

- 建立配方数据库模块：缓存 FLE `get_prototype_recipe` 返回的配方/原料/产物/时间
- 建立基础常量：机器速度、传送带速度、机械臂吞吐、电线杆覆盖范围、建筑尺寸
- 建立 60 秒吞吐计算器/离散事件仿真器，用于离线验证求解器结果

### Phase 2：先做静态 LP/MIP 生产规划器

- 输入：目标物品、目标速率、可用机器类型、原料上限
- 求解：`pywraplp` 或 CP-SAT
- 输出：每种机器数量、每种配方配置、中间物流量
- 用 FLE 真实配方校验结果

### Phase 3：加入空间 CP-SAT 布局器

- 先对小型固定拓扑单元建模：熔炉阵列、组装机单元、供电单元
- 约束精确对接 FLE 建筑尺寸与机械臂交互规则
- 输出可直接转成 FLE `place_entity` / `set_entity_recipe` / `connect_entities` 脚本

### Phase 4：接入 FLE 执行与闭环反馈

- 用 Gym/API 或 `FactorioInstance` 创建任务环境
- 执行生成代码，读取 `flows` / `task_verification` / `entities`
- 若吞吐不足或实体状态异常，回传瓶颈约束并重新求解（如增加机器、调整传送带、补电线杆）

### 推荐首个可落地项目

**`automation_science_pack_throughput` 的“LP 配比 + CP-SAT 局部布局”求解器**：

1. LP 求出满足 16/min 的铁矿、熔炉、组装机、机械臂需求
2. CP-SAT 生成紧凑的熔炉/组装机单元布局
3. 生成 FLE Python 建造代码
4. 在 FLE 中执行并检查 60 秒吞吐是否达到 quota

这个项目覆盖了 FLE 的核心能力维度（长期规划、程序合成、空间推理），同时难度可控，适合作为 `factorio_sim/` 的第一个端到端原型。

---

## 5. 参考来源

- [Factorio Learning Environment 论文 (arXiv:2503.09617)](https://arxiv.org/html/2503.09617v1)
- [Factorio Learning Environment 项目主页](https://jackhopkins.github.io/factorio-learning-environment/)
- [FLE GitHub 仓库](https://github.com/JackHopkins/factorio-learning-environment)
- [Learning Solver Design: Automating Factorio Balancers](https://gianlucaventurini.com/posts/2024/factorio-sat)
- [Factorio-SAT: SAT solver for Factorio balancers](https://github.com/R-O-C-K-E-T/Factorio-SAT)
- [The Factory Must Grow: Automation in Factorio](https://arxiv.org/html/2102.04871v1)
- [Alt-F4 #47: Optimizing the Solution（Factorio 石油加工线性规划）](https://alt-f4.blog/nl/ALTF4-47/)
- [Calculating Factorio: recipe ratio mathematics](https://kirkmcdonald.github.io/posts/calculation.html)