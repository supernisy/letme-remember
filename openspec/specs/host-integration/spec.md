# host-integration Specification

## Purpose
定义宿主无感集成层的外部契约：记忆如何被宿主（WorkBuddy、DSH 等）在会话边界自动触发读写，而不需要用户主动维护。核心是把「会话开始注入、会话结束自动蒸馏」这两个动作，从「手动敲命令」变成「宿主事件自动触发」。

## Requirements

### Requirement: 宿主会话边界触发

宿主 SHALL 在会话开始与会话结束两个边界点，通过标准接口自动触发记忆的读取与写入，用户无需手动执行任何命令。**修改**：蒸馏候选 SHALL 被持久化至暂存区供后续审批，不得丢弃。

#### Scenario: 会话开始自动注入

- **WHEN** 宿主的会话开始事件（如 SessionStart）触发
- **THEN** 宿主适配器 SHALL 自动调用注入接口，把相关记忆索引塞入上下文，无需用户操作

#### Scenario: 会话结束自动蒸馏

- **WHEN** 宿主的会话结束事件（如 SessionEnd/Stop）触发
- **THEN** 宿主适配器 SHALL 自动把本次会话内容交给蒸馏流程，在后台异步提炼候选记忆，不阻塞用户下一轮输入
- **AND** 蒸馏候选 SHALL 写入私有数据目录下的暂存文件（如 `staging/` 带时间戳），不得将 stdout 导向 DEVNULL

#### Scenario: 异常写 stderr 日志且脱敏

- **WHEN** Stop 钩子蒸馏过程发生异常
- **THEN** 异常信息 SHALL 写入 stderr 日志，不得打印 API key 与完整 transcript 正文

### Requirement: 多宿主薄适配

系统 SHALL 用一套核心引擎服务多个宿主，每个宿主只通过一个薄适配器接入，适配器负责宿主事件与标准接口之间的转换。

#### Scenario: 新增宿主接入

- **WHEN** 需要接入一个新的宿主
- **THEN** 只需新增一个薄适配器并执行安装命令，核心引擎 SHALL NOT 因宿主变化而改动

#### Scenario: 宿主事件差异隔离

- **WHEN** 不同宿主的会话事件命名与载荷格式不同
- **THEN** 适配器 SHALL 把各自的事件转换成统一的标准接口调用，核心引擎看到的是同一套接口

### Requirement: 宿主安装命令

系统 SHALL 提供安装命令，把适配器注册到宿主的 hook/事件配置中，使记忆能力自动生效。

#### Scenario: 一键安装到宿主

- **WHEN** 执行 `setup --host <name>` 安装命令
- **THEN** 系统 SHALL 生成该宿主的适配器并写入宿主的事件配置，使会话边界自动触发读写

#### Scenario: 安装幂等与可卸载

- **WHEN** 对同一宿主重复安装或执行卸载
- **THEN** 系统 SHALL 幂等处理，不产生重复 hook，且卸载后宿主不再触发记忆读写

### Requirement: 后台异步执行

会话结束触发的蒸馏 SHALL 在后台异步执行，独立于主对话上下文，SHALL NOT 阻塞用户、SHALL NOT 占用主对话的 token 预算。**修改**：常驻召回服务的启动 SHALL 具备端口探测避免重复拉起，且日志 SHALL 以 UTF-8 编码写入。

#### Scenario: 蒸馏不阻塞对话

- **WHEN** 会话结束时触发后台蒸馏
- **THEN** 蒸馏在独立上下文执行，用户可立即开始下一轮对话，不等待蒸馏完成

#### Scenario: 蒸馏失败不影响主流程

- **WHEN** 后台蒸馏因故失败
- **THEN** Stop 钩子 exit 0，宿主对话不受阻断
- **AND** 蒸馏失败的错误信息写入 stderr 日志（不印 API key 与 transcript），供后续排查

#### Scenario: 端口探测避免重复启动

- **WHEN** SessionStart 钩子尝试启动常驻召回服务
- **THEN** SHALL 先探测端口 7867 是否已有服务在监听；如已有服务则静默跳过；如无服务则启动

#### Scenario: 日志 UTF-8 编码

- **WHEN** 常驻召回服务输出日志
- **THEN** 日志文件 SHALL 以 UTF-8 编码写入，中文内容不出现乱码
