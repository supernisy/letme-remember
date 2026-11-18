# specgate review · spec

> 约束源：项目 constraints.yaml

## 提醒（verify 分布，不影响退出码）

- verify 推断占比 14/14 = 100%（userpromptsubmit-输出-json-契约-1 userpromptsubmit-输出-json-契约-2 userpromptsubmit-输出-json-契约-3 注入预算硬约束-1 注入预算硬约束-2 宿主会话边界触发-1 宿主会话边界触发-2 宿主会话边界触发-3 后台异步执行-1 后台异步执行-2 后台异步执行-3 后台异步执行-4 llm-异常信息可诊断化-1 llm-异常信息可诊断化-2）→ 逐条显式化（重跑 bridge 带 --keep-verify）后消除
