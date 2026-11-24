# Edit Mode spec — 第 2 轮修复

## MODIFIED Requirements

### Requirement: 编辑保存不再崩溃
编辑模式的保存/回退/软删除写入操作 SHALL 正常完成，不抛异常。

### Requirement: 归档后索引排除
归档操作 SHALL 更新记忆的归档标记，且索引在归档后正确排除该条目。

### Requirement: 编辑预览分值分解
编辑预览 SHALL 显示分值分解（匹配度、排序乘数、新鲜度、惩罚因子）。

### Requirement: 软删除前备份
软删除操作 SHALL 在操作前自动备份，操作写入审计记录。

### Requirement: 结论和理由修改
编辑模式下修改结论和理由 SHALL 正确反映在记忆正文中。

### Requirement: 备份文件名毫秒精度
编辑备份文件名 SHALL 包含毫秒精度，同一秒内多次存档不互相覆盖。

### Requirement: boost 范围钳制
编辑模式中 boost 值 SHALL 被限制在 [0, 10] 范围内。

### Requirement: 无效记忆降权可见
带 invalid_at 的记忆 SHALL 以降权形式进入检索结果而非硬排除。