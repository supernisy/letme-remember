# specgate review · spec

> 约束源：项目 constraints.yaml

## 提醒（verify 分布，不影响退出码）

- verify 推断占比 5/5 = 100%（永不物理删除-1 永不物理删除-2 过期条目可配降权-1 过期条目可配降权-2 过期条目可配降权-3）→ 逐条显式化（重跑 bridge 带 --keep-verify）后消除
