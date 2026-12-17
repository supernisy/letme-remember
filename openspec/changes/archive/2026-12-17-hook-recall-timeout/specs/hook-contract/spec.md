# hook-contract Specification Delta

## ADDED Requirements

### Requirement: 同步钩子超时预算（总预算 + 硬截止）

位于用户输入路径上的同步阻塞型钩子（如 UserPromptSubmit）SHALL 以「总预算 + 硬 deadline」约束自身耗时，MUST NOT 以单次 I/O 或单次子进程超时替代总预算；最坏路径耗时 SHALL 小于宿主为该钩子配置的 timeout，并预留解释器启动与宿主机抖动开销。

#### Scenario: 下游半死时单次超时不得累加

- **WHEN** 钩子连接的下游服务已接受连接但迟迟不返回完整响应
- **THEN** 该阶段 SHALL 受一个按单调时钟计算的硬 deadline 约束，到期立即放弃并转入降级路径
- **AND** 单次 socket/子进程操作超时 SHALL 从属于该硬 deadline，循环内多次等待的累计耗时 MUST NOT 突破总预算

#### Scenario: 最坏路径低于宿主硬限

- **WHEN** 常驻服务无响应且本地兜底也慢
- **THEN** 钩子最坏耗时 SHALL 由「服务阶段硬 deadline + 兜底超时 + 进程开销」构成，且 < 宿主 `hooks.*.timeout`
- **AND** 宿主配置的 UserPromptSubmit timeout SHALL 不超过 5s，作为钩子自身卡死时的第二道上界

#### Scenario: 预算收紧不改变输出契约

- **WHEN** 超时预算收紧后正常召回
- **THEN** stdout SHALL 仍为合法 JSON 契约，注入预算与内容截断行为不变
- **AND** 超时放弃时 SHALL 静默放行（exit 0、不输出非契约内容），且常驻服务就绪时召回在秒级内完成
