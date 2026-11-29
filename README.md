# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`，用于承载各模块业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 模型模拟 × 海流测量：选样面板与模拟输入单

模型模拟的输入不再是一段自由文字。操作员在「模型模拟」工作台下方的**海流选样面板**
里，用「海流测量」模块的已校验记录提交**海流模拟输入单**，再启动模拟。

业务规则：

- 流速与流向必须出自**同站同次同一条已校验测量**，不能拼接不同站点的两条记录；
  选样面板只列出「已校验」且流速、流向齐全的测量。
- 受理输入单时冻结当时的流速、流向与版本号；逆流方向按原记录文字保存，不做反向折算。
- 海流值班员提交迟到更正时，原读数整体归档为历史版本（`版本历史`），当前行升为
  候选新版本并回到「已测量」，重新校验后才能再次被选样。
- 同一轮模拟连续提交两次只生成一份输入单，第二次回显已受理输入版本；换读数必须
  显式「重新选样」（旧单归档），且模拟一旦启动输入即冻结，需换读数只能另开一轮。
- 启动模拟时给出明确裁决：有已受理输入单即可按冻结向量运行（迟到更正不影响本次），
  无受理单则拒绝启动并要求回到选样；可用输入单回执编号幂等重放。
- 验证入口复算始终读取输入单冻结的同一读数，后续测量更正不覆盖已验证的老结果；
  启动请求失败或响应中断后，重开模型详情仍能看到已采用的流速与流向。

专用接口（先于通用 `/api/{module}` 路由注册）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/simulation/candidates` | 选样面板：可选的已校验海流测量 |
| GET | `/api/simulation/{id}/input` | 输入单详情、历史单据与测量侧候选版本 |
| POST | `/api/simulation/{id}/input` | 提交输入单（同轮重复提交幂等） |
| PUT | `/api/simulation/{id}/input` | 显式重新选样（启动后冻结，拒绝重选） |
| POST | `/api/simulation/{id}/start` | 启动模拟并返回能否运行/是否须重选的裁决 |
| POST | `/api/simulation/{id}/recompute` | 按冻结读数复算 |
| GET | `/api/current-measure/{id}/versions` | 一条测量的全部版本快照 |
| POST | `/api/current-measure/{id}/corrections` | 迟到更正：归档旧版本、生成候选新版本 |

验收测试见 `backend/tests/test_simulation_input.py`，覆盖同站两次测量（东流 0.45 /
西流 0.30）登记、更正与启动交错、回执重放、更正前后复算一致性等完整场景。
