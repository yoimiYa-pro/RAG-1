# IM20 · 最简鉴权与速率限制



> 所属域：D7 安全与健壮性 · 优先级：P1 · 类型：安全 · 批次：3

> 关联：`doc/improvement-detailed-design.md` §IM20；`doc/high-level-improvement.md` D7

> 默认开关：`auth_enabled=False`、`rate_limit_per_minute=0`（默认全放行，不改本地体验）



## 模块目标

可选 token 鉴权 + 基础限流，避免暴露公网时裸奔。



## 前置依赖

- 共享变更：错误码 `unauthorized`(401)/`rate_limited`(429)（§1.2）



## 子任务

- [x] `exceptions.py` 新增 `UnauthorizedError`(401)、`RateLimitedError`(429)

- [x] `config.py` 增 `auth_enabled`/`auth_token`/`rate_limit_per_minute`

- [x] 新增 `app/api/security.py`：`require_auth` 依赖（关闭时放行，否则校验 Bearer）

- [x] `api_router` 挂载鉴权依赖；`/health` 豁免

- [x] 进程内滑动窗口/令牌桶限流中间件（0=关）

- [x] README 增“勿暴露公网 / 如何开启鉴权”说明



## 独立测试

- [x] `httpx`：关闭→放行；开启无 token→401；正确 token→200；超阈→429

- [x] 离线



## 完成标准 (DoD)

- [x] 开/关两态测试通过；默认关闭回归不变

