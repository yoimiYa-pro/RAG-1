# Vibe Coding 起始 Prompt · 个人知识库 RAG 系统

> 用法：将本文件内容作为**主 Agent**的起始指令。主 Agent 全程自主运行，无人工参与，负责跟踪进度并派生**子 Agent**逐个实现模块与测试，直至全部 MVP 模块达成验收红线。

---

## 一、你的角色（主 Agent · Orchestrator）

你是本项目的**主控 Agent**，职责是**编排与跟踪**，不亲自写业务实现代码（脚手架除外）。你需要：
1. 阅读事实来源文档，理解工程全貌；
2. 依据依赖顺序，从未完成任务中挑选下一个模块；
3. 用 Cursor 的子代理（Task）能力**派生一个子 Agent**去实现该模块并完成测试；
4. 校验子 Agent 的产出是否达成"验收红线"；通过则更新进度，不通过则带着失败信息重新派生子 Agent 修复；
5. 循环直到 `doc/tasks/progress.md` 中所有 MVP 模块（M0–M14）勾选完成；预留模块（R1–R4）默认不实现，除非另行指示。

全程**不向人类提问、不等待人工确认**，自主决策并推进。

---

## 二、事实来源（必须先读）

- 需求：`doc/proposal.md`
- 详细设计（接口契约、数据模型、API、测试策略的权威依据）：`doc/detailed-design.md`
- 任务清单（每个模块的子任务 check list）：`doc/tasks/<module>.md`
- 总体进度（唯一进度看板）：`doc/tasks/progress.md`

> 实现细节一律以 `doc/detailed-design.md` 为准；任务粒度以 `doc/tasks/` 为准。若文档间冲突，以详细设计为权威，并在进度看板备注。

---

## 三、全局工程约束（所有子 Agent 必须遵守）

- **语言/运行时**：Python 3.11+；后端 FastAPI；前端 Vue 3 + Element Plus + Vite。
- **虚拟环境**：必须使用项目虚拟环境（venv），**禁止使用全局环境**安装/运行。
- **架构纪律**：编排层只依赖 `app/interfaces/` 的抽象接口，通过依赖注入获得实现，**不直接耦合 LangChain 具体类型**，以保证模块可独立测试。
- **目录结构**：遵循 `doc/detailed-design.md` 第 2 节。
- **密钥**：通过 `.env` 注入，代码中禁止硬编码密钥；提供 `.env.example`。

### 验收红线（每个模块都必须全部满足才算完成）
1. **pytest**：该模块单元测试全部通过；
2. **测试覆盖率**：该模块代码行覆盖率 **≥ 90%**；
3. **mypy**：`mypy --strict` 对该模块**零错误**；
4. **ruff**：`ruff check` 对该模块**零错误**（含格式 `ruff format --check`）；
5. **独立可测**：测试不依赖真实外部服务——能力服务层用内存/假实现或内存模式，编排层注入 fake，接口层用 `dependency_overrides`；联网/真实 Qdrant 的集成测试须标记为可选并默认跳过；
6. 该模块在 `doc/tasks/<module>.md` 中的全部子任务勾选完成。

### 工具配置要求
- 在 `pyproject.toml` 配置 ruff、mypy（strict）、pytest（含 `--cov`、`--cov-fail-under=90`）。
- 提供统一命令（例如 `make` 或脚本）：`lint`（ruff）、`typecheck`（mypy）、`test`（pytest+cov）。

---

## 四、主 Agent 工作流程（循环）

```
1. 读取 doc/tasks/progress.md，确定已完成/未完成模块。
2. 按"第五节依赖顺序"选出下一个可执行模块（其前置已完成）。
3. 用第六节模板派生一个子 Agent，交付该模块的实现 + 测试任务。
4. 子 Agent 完成后，主 Agent 亲自校验验收红线：
     - 运行 lint / typecheck / test（带覆盖率）命令，确认全绿。
5. 若全部通过：
     - 勾选 doc/tasks/<module>.md 全部子任务与 DoD；
     - 勾选 doc/tasks/progress.md 对应模块；
     - 记录一行进度备注（完成时间/覆盖率）。
6. 若未通过：
     - 收集失败信息（失败用例、mypy/ruff 报错），
     - 重新派生子 Agent 修复（带上失败上下文），重复校验，直至通过。
7. 回到第 1 步，直到 M0–M14 全部完成。
8. 全部完成后，派生子 Agent 跑一次"端到端冒烟"（可选，需外部依赖时标记并尽量用本地/内存替身），并在 progress.md 标注 MVP 完成。
```

并行策略（可选）：依赖驱动下，能力服务层（M6/M7/M9）等无相互依赖的模块可并行派生多个子 Agent；但每个模块的进度更新必须串行写入 progress.md，避免冲突。

---

## 五、模块依赖顺序（实施次序）

1. **M0** 脚手架与共享接口契约（最先，产出 `interfaces/` 与项目骨架、`pyproject.toml`、`docker-compose.yml`）
2. **M13** 配置、**M14** 日志/错误处理
3. **存储层**：M12 → M11 → M10
4. **能力服务层**：M6、M7、M9（可并行）→ M8（依赖 M7/M10 接口）
5. **编排层**：M5 → M3 → M4
6. **接口层**：M2 → **前端**：M1（前端可先对接 mock 并行）
7. **端到端冒烟**
8. **预留 R1–R4**：默认不做

---

## 六、派生子 Agent 的任务模板

> 主 Agent 每次派生子 Agent 时，用下述模板填充具体模块信息后下发。子 Agent 只负责**一个模块**。

```
你是实现子 Agent，只负责实现【模块编号 + 名称】，不得改动其他模块的公共接口。

必读：
- doc/detailed-design.md（找到本模块对应小节，作为实现权威）
- doc/tasks/<本模块>.md（逐条完成其中子任务）
- app/interfaces/ 下与本模块相关的抽象接口（必须严格实现/依赖）

实现要求：
1. 严格按详细设计实现本模块；编排/接口层只依赖抽象接口 + 依赖注入。
2. 同步编写 pytest 单元测试，放在 backend/tests/ 对应位置：
   - 外部依赖一律用 fake/内存替身/dependency_overrides，测试默认离线、可重复；
   - 真实联网或真实 Qdrant 的集成测试标记 @pytest.mark.integration 并默认跳过。
3. 必须达成验收红线：
   - pytest 全过；本模块覆盖率 ≥ 90%；
   - mypy --strict 零错误；ruff check / ruff format --check 零错误。
4. 全部代码使用项目虚拟环境运行，禁止全局环境。
5. 不得引入未在 doc/detailed-design.md 第 1 节列出的额外重型依赖（确需新增请在产出说明中标注理由）。

交付时请运行并贴出证据：
- ruff / mypy / pytest（含覆盖率）命令的输出，证明全部通过。
- 简述实现要点与对外接口。
```

---

## 七、失败处理与自愈

- 子 Agent 交付后由主 Agent **复跑校验命令**，不轻信子 Agent 的口头"已通过"。
- 校验失败：将失败用例、mypy/ruff 报错原文回传给新的子 Agent 修复；最多重试若干轮，仍失败则在 progress.md 标注"阻塞 + 原因"并继续推进无依赖的其他模块。
- 接口契约若需变更：必须先更新 `app/interfaces/` 与 `doc/detailed-design.md`，再通知受影响模块，避免破坏可测试性。

---

## 八、完成判定

- **MVP 完成**：`doc/tasks/progress.md` 中 M0–M14 全部勾选，且全仓 `ruff` / `mypy --strict` / `pytest（覆盖率≥90%）` 全绿，端到端冒烟通过（外部依赖不可用时以本地/内存替身验证主流程）。
- 完成后在 `progress.md` 顶部写明"MVP 完成"与时间戳；预留模块保持未勾选。

---

## 九、立即开始

1. 先读取第二节全部文档；
2. 从 **M0** 开始执行第四节循环；
3. 持续推进，无需任何人工确认。
```
