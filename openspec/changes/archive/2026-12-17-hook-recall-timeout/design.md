# Design: 记忆召回钩子超时预算

## 问题本质

宿主给 UserPromptSubmit 钩子的硬限是 15s；钩子内部的既有实现把超时拆成了**多个局部超时**，没有全局上界：

| 阶段 | 改前超时 | 单次/累计 | 最坏耗时 |
|---|---|---|---|
| 常驻服务 socket：`connect` / `sendall` / 每次 `recv` | `s.settimeout(2.0)` | 单次操作 | 无上界（`while b"\n" not in raw` 每次 recv 各 2s，服务半死时循环可多次） |
| 本地兜底 `subprocess.run`（`mem.py inject`） | `timeout=10` | 单次 | 10s |
| Python 解释器启动（外层 `hook_runner.py` + 内层进程） | — | 固定开销 | 约数百 ms × 2 |
| **合计** | | | **12~16s，贴着 15s** |

叠加触发条件是「常驻服务半死」：服务加载向量模型需 30~50s，端口已监听但不回完整行，此时连接成功、`recv` 卡满。

## 修复决策

### 1. 把「单次操作超时」换成「阶段硬 deadline」

`_recall_from_serve()` 进入时取 `deadline = time.monotonic() + 1.0`，循环内每次 `recv` 前检查 `time.monotonic() > deadline` 即 `return None`。
`s.settimeout(0.5)` 保留作为单次阻塞上界，但从属于 1s 的硬 deadline。

- 为什么选 1.0s：健康路径实测 350~390ms，服务就绪后 1.1~1.2s 一次召回整体完成；socket 阶段留 1s 足够覆盖正常回包，同时把半死场景的等待封顶。
- 为什么不能只靠 `settimeout`：`settimeout` 是每次系统调用计时，循环次数不受控，等价于没有预算。

### 2. 兜底超时收到 2.0s

`FALLBACK_TIMEOUT = 2.0`。本地 `mem.py inject` 是纯 Python 冷启动 + 检索，健康时在数百毫秒级；2s 足以完成，超时即放弃并静默放行（空 stdout → 宿主不拦）。

### 3. 宿主配置降为 5s 作为第二道上界

`hooks.UserPromptSubmit[0].hooks[0].timeout`: 15 → 5。即使未来钩子内出现新的阻塞点，宿主最多等 5s 即放行，不会出现「本轮对话被拦」。

### 4. 最坏路径核算

```
socket 阶段 1.0s（硬 deadline）
+ 兜底 2.0s（FALLBACK_TIMEOUT）
+ 两层解释器启动与宿主机抖动 ~0.5s
≈ 3.5s  <  宿主硬限 5s  <  原 15s 拦截线
```

## 规范落地（hook 开发红线）

同步阻塞型 hook（位于用户输入路径上的 UserPromptSubmit 等）必须按**总预算**设计：

1. 每个阶段要有按 `time.monotonic()` 计算的硬 deadline，禁止只设单次 I/O/子进程超时；
2. 所有阶段预算之和 + 进程启动开销 < 宿主配置的 timeout；
3. 宿主配置 timeout 本身也是钩子预算的一部分，需要配得比钩子最坏路径宽、比交互容忍度窄（本例 5s）；
4. 超时后的行为必须是「静默放行」（对 UserPromptSubmit 即空 stdout + exit 0），不得输出非契约内容。

以上已写成 `hook-contract` 规范中的「同步钩子超时预算（总预算 + 硬截止）」要求。

## 遗留权衡（未改代码）

- SessionStart 仍以 Popen 异步拉起常驻服务：换来会话启动不等待 30~50s 模型加载，代价是就绪前每轮召回走 2s 兜底（慢但不拦）。若未来向量服务改为懒加载或缓存模型，再评估是否同步等待。
