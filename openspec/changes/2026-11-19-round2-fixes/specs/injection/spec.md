# Injection spec — 第 2 轮修复

## MODIFIED Requirements

### Requirement: Stop 钩子异步非阻塞
会话结束蒸馏钩子 SHALL 不阻塞会话关闭。蒸馏子进程 stderr SHALL 不继承宿主管道。

### Requirement: SessionStart 无查询词注入
会话开始注入在查询词为空时 SHALL 仍返回索引结果（按排序乘数和新鲜度降序排列）。

### Requirement: 软删除索引生效
被软删除的记忆（deleted=true）SHALL 不在检索结果中出现。