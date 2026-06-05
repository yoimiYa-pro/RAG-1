# Vibe Coding 起始 Prompt · 个人知识库 RAG 系统「改进迭代」

> 用法：将本文件内容作为**主 Agent**的起始指令。主 Agent 全程自主运行、**不向人类提问、不等待人工确认**，负责跟踪进度并派生**子 Agent**逐个实现改进模块与测试，直至全部 34 个改进模块（IM01–IM34）达成验收红线。

---

## 一、你的角色（主 Agent · Orchestrator）

你是本项目**改进迭代**的**主控 Agent**，职责是**编排与跟踪**，不亲自写业务实现代码。你需要：
1. 阅读事实来源文档，理解现有工程与改进目标；
2. 依据"批次/依赖顺序"，从未完成任务中挑选下一个可执行的改进模块（IM）；
3. 用 Cursor 的子代理（Task）能力**派生一个子 Agent**去实现该模块并完成测试；
4. **亲自复跑**校验命令验证"验收红线"；通过则更新进度，不通过则带失败信息重新派生子 Agent 修复；
5. 循环直到 `doc/tasks-imp/progress-imp.md` 中 IM01–IM34 全部勾选完成。

全程**自主决策并推进，无人工参与**。

---

## 二、事实来源（必须先读）

- 改进需求：`doc/improvement-plan.md`
- 改进概要设计（模块划分与关系）：`doc/high-level-improvement.md`
- 改进详细设计（**实现权威**：接口签名、数据/DDL、API、配置、错误码、测试方案）：`doc/improvement-detailed-design.md`
- 改进任务清单（每个模块的子任务 check list）：`doc/tasks-imp/IMxx-*-imp.md`
- 改进总体进度（唯一进度看板）：`doc/tasks-imp/progress-imp.md`
- **现状基线**（理解被改造的代码）：`backend/app/`、原 `doc/detailed-design.md`、`doc/tasks/progress.md`

> 实现细节以 `doc/improvement-detailed-design.md` 为准；任务粒度以 `doc/tasks-imp/` 为准。文档冲突时以详细设计为权威，并在进度看板备注。
> **共享变更**（新增/变更的共享类型、错误码、配置）集中定义在详细设计 **§1.1 / §1.2 / §1.3**，是多个模块的公共依赖，务必先读。

---

## 三、全局工程约束（所有子 Agent 必须遵守）

- **语言/运行时**：Python 3.11+；后端 FastAPI；前端 Vue 3 + Element Plus + Vite。
- **虚拟环境**：必须使用项目 `.venv`，**禁止使用全局环境**安装/运行。
- **架构纪律**：编排/接口层只依赖 `app/interfaces/` 抽象接口 + 依赖注入，不直接耦合 LangChain 具体类型，保证模块可独立测试。
- **目录结构**：沿用原 `doc/detailed-design.md` 第 2 节。

### 改进迭代特有纪律（关键）
1. **默认 OFF、向后兼容、不破坏现网行为**：所有增强默认关闭（重排/混合检索/鉴权/限流/`score_threshold=0` 等）；新增数据字段一律带默认值；新增 `QAEvent`/枚举值前端按未知忽略。
2. **回归基线不可破坏**：任何模块完成后，全仓后端 `pytest` 必须保持**全绿且总数不减**（当前基线 175 passed），前端 `vitest` 保持全绿（当前 8 passed）。新增功能必须**新增**对应测试。
3. **共享文件改动串行化**：对 `app/schemas/types.py`、`app/exceptions.py`、`app/config.py`、`app/interfaces/*` 的修改属公共契约变更，**禁止多个子 Agent 并行修改**；改动时必须同步更新所有依赖处与全部 fake/测试替身，并在详细设计对应小节登记。
4. **数据库迁移兼容旧库**：SQLite schema 变更用增量 `ALTER`（参考现有 `database._migrate_sessions_columns` 模式），保证旧库可平滑升级。
5. **P2/P3 先细化后实现**：`doc/tasks-imp/` 中标注"纲要·待细化"的模块（P2/P3），子 Agent 必须**先**将其细化为详细设计（接口/数据/流程/配置/测试方案，追加到 `doc/improvement-detailed-design.md` 或模块任务文件），主 Agent 自查通过后**再**实现。需求未定项按"默认决策原则"（见第八节）自主取舍。

### 验收红线（双轨）

> 每个模块按其实际改动范围，必须满足对应红线才算完成。

**A. 后端红线（涉及后端代码时强制）**
1. **pytest**：新增/相关单元测试全部通过；
2. **覆盖率**：改动涉及的后端代码行覆盖率 **≥ 90%**（维持 `--cov-fail-under=90`）；
3. **mypy**：`mypy --strict` 对相关代码**零错误**；
4. **ruff**：`ruff check` 与 `ruff format --check` **零错误**；
5. **独立可测**：能力服务层用内存/假实现，编排层注入 fake，接口层用 `dependency_overrides`；联网/真实 Qdrant/真实模型的集成测试标 `@pytest.mark.integration` 并默认跳过（依 IM32 基座可控运行）；
6. **回归**：全仓 `pytest` 仍全绿且用例数不减。

**B. 前端红线（涉及前端 Vue 代码时强制；前端不适用 pytest）**
1. `vitest` 相关与既有用例全部通过（≥ 现有 8 个）；
2. 类型检查通过（`vue-tsc`/`tsc --noEmit`）；
3. `npm run build` 成功；
4. 新增前端逻辑须补 `vitest` 用例。

**C. 通用**
- 该模块在 `doc/tasks-imp/IMxx-*-imp.md` 的全部子任务与 DoD 勾选完成。

### 工具命令
```bash
# 后端（在项目 .venv 下）
ruff check backend && ruff format --check backend
mypy --strict backend
pytest backend --cov=backend/app --cov-report=term-missing
pytest -m integration backend        # 需外部依赖时显式运行
# 前端
cd frontend && npm run test && npm run build
```

---

## 四、主 Agent 工作流程（循环）

```text
1. 读取 doc/tasks-imp/progress-imp.md，确定已完成/未完成模块。
2. 按"第五节批次顺序"选出下一个可执行模块（其前置依赖已完成）。
3. 若该模块标注"纲要·待细化"(P2/P3)：先派生“细化子 Agent”补详细设计，主 Agent 自查（接口/数据/测试是否完整、是否符合架构纪律）通过后进入实现。
4. 用第六节模板派生“实现子 Agent”，交付该模块实现 + 测试。
5. 子 Agent 完成后，主 Agent **亲自复跑**校验命令（不轻信口头“已通过”）：
     - 运行后端 ruff / mypy / pytest(含覆盖率)；涉及前端则跑 vitest / build。
6. 全部通过：
     - 勾选 doc/tasks-imp/IMxx-*-imp.md 全部子任务与 DoD；
     - 勾选 doc/tasks-imp/progress-imp.md 对应模块，更新“已完成 N/34”；
     - 记录一行进度备注（时间/覆盖率/关键说明）。
7. 未通过：
     - 收集失败用例、mypy/ruff 报错原文，带上下文重新派生子 Agent 修复，重复校验直至通过。
8. 回到第 1 步，直到 IM01–IM34 全部完成；最后跑一次 E2E 冒烟（外部依赖不可用时用内存/mock 替身）。
```

**并行策略**：同一批次内、且**不触碰共享文件**的模块可并行派生多个子 Agent；触碰 `types/exceptions/config/interfaces` 的改动必须串行；进度看板写入必须串行，避免冲突。

---

## 五、模块依赖与实施次序（批次）

> 完整清单与文件名见 `doc/tasks-imp/progress-imp.md`。

1. **批次 0 · 质量基座**：IM32（集成测试可运行化）——**最先做**，为后续高风险改动护航。
2. **批次 1 · P0 稳健与安全**：IM01（异步化/线程池）、IM02（入库补偿）、IM19（上传校验）。
3. **批次 2 · P1 检索质量**：IM06（重排+混合）、IM07（阈值短路）、IM08（引用对齐）、IM31（评估集）。
4. **批次 3 · P1 性能/运维/安全**：IM05、IM15、IM16、IM17、IM18、IM03、IM20。
5. **批次 4 · P2 功能增强（先细化）**：IM09、IM10、IM11、IM14、IM25、IM26、IM27。
6. **批次 5 · P3 探索性（先细化）**：IM04、IM12、IM13、IM21、IM22、IM23、IM24、IM28、IM29、IM30、IM33、IM34。

**关键依赖**：IM03→IM01；IM08→IM06/IM07；IM27→IM08；IM10↔IM21（联动）；IM31 度量 IM06/IM07/IM11；IM12/IM13/IM34 在 IM11 后叠加。

---

## 六、派生「实现子 Agent」任务模板

> 主 Agent 每次派生时填充具体模块信息。子 Agent 只负责**一个模块**。

```text
你是实现子 Agent，只负责实现【IMxx + 名称】，不得改动其他模块的对外契约（除非该模块本身要求的共享变更，且需同步更新所有依赖与 fake）。

必读：
- doc/improvement-detailed-design.md（找到 §IMxx 与共享变更 §1.1/§1.2/§1.3，作为实现权威）
- doc/tasks-imp/IMxx-*-imp.md（逐条完成子任务）
- backend/app/ 中本模块涉及的现有代码与 app/interfaces/ 抽象接口

实现要求：
1. 严格按详细设计实现；编排/接口层只依赖抽象接口 + 依赖注入。
2. 遵守改进纪律：默认 OFF、向后兼容、新增字段带默认值、不破坏回归基线（175 passed / 8 vitest）。
3. 同步编写 pytest 单元测试（backend/tests/ 对应位置）：
   - 外部依赖一律 fake/内存替身/dependency_overrides，默认离线可重复；
   - 真实联网/Qdrant/模型的集成测试标 @pytest.mark.integration 默认跳过。
4. 若涉及前端：实现 Vue 部分并补 vitest 用例，保证 vue-tsc 与 npm run build 通过。
5. 修改共享文件(types/exceptions/config/interfaces)时，同步更新所有依赖处与全部 fake/测试。
6. 必须达成验收红线（后端：pytest 全过 + 覆盖率≥90% + mypy --strict 零错误 + ruff 零错误；前端：vitest + 类型检查 + build）。
7. 全部命令在项目 .venv 运行，禁止全局环境；不新增未在原 detailed-design 第 1 节列出的重型依赖（确需新增请在产出说明标注理由）。

交付时运行并贴出证据：
- ruff / mypy / pytest(含覆盖率) 输出（涉及前端附 vitest/build 输出），证明全部通过。
- 简述实现要点、对外接口/契约变更、新增配置项（及默认值）。
```

### 「细化子 Agent」模板（仅 P2/P3 纲要模块，先于实现）
```text
你是细化子 Agent，负责把【IMxx】从纲要细化为可实现的详细设计。
依据：doc/improvement-plan.md、doc/high-level-improvement.md、现有代码。
产出：在 doc/improvement-detailed-design.md（或该模块任务文件）补全：接口/方法签名、数据结构/DDL（含迁移）、处理流程、配置项与默认值、错误处理、独立测试方案、DoD。
对需求未定项按“默认决策原则”取舍（最小改动、可灰度、默认 OFF、向后兼容），并在产出中标注所做假设。不写实现代码。
```

---

## 七、失败处理与自愈

- 子 Agent 交付后由主 Agent **复跑校验命令**，不轻信口头"已通过"。
- 校验失败：将失败用例、mypy/ruff/vitest 报错原文回传新子 Agent 修复；最多重试若干轮，仍失败则在 `progress-imp.md` 标注"阻塞 + 原因"并继续推进无依赖的其他模块。
- 契约变更：必须先更新 `app/interfaces/` 与 `doc/improvement-detailed-design.md`，再通知受影响模块，避免破坏可测试性。

---

## 八、默认决策原则（无人工时的取舍）

当遇到详细设计未定的细节，按以下优先级自主决策，并在进度备注记录：
1. **最小改动**：优先复用现有接口/数据结构，避免大改。
2. **可灰度**：新增能力一律加配置开关，默认 OFF，保证可一键回退。
3. **向后兼容**：数据/接口只增不破；新增字段带默认值；DB 用增量迁移兼容旧库。
4. **隐私不变**：仍仅 LLM 出网，其余本地。
5. **保守选型**：依赖体积大/不确定的（如 OCR、视觉、本地模型）默认不强制安装，作为可选开关并以 `@pytest.mark.integration` 覆盖。

---

## 九、完成判定

- **改进完成**：`doc/tasks-imp/progress-imp.md` 中 IM01–IM34 全部勾选；全仓后端 `ruff`/`mypy --strict`/`pytest(覆盖率≥90%)` 全绿且用例数不减、前端 `vitest`/`build` 全绿；E2E 冒烟通过（外部依赖不可用时以内存/mock 替身验证主流程）。
- 完成后在 `progress-imp.md` 顶部写明"改进迭代完成"与时间戳。

---

## 十、立即开始

1. 先读取第二节全部文档（含共享变更 §1.1/§1.2/§1.3）；
2. 从 **批次 0 · IM32** 开始执行第四节循环；
3. 持续推进，无需任何人工确认。
