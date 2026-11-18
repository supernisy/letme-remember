# Proposal: WorkBuddy 钩子链路四大缺陷修复

## Why

实测诊断确认：letme-remember 在 WorkBuddy 中的记忆注入和捕获**两条路径均已失效**，739 条记忆的召回引擎工作正常但从未真正注入上下文，蒸馏结果每轮被丢弃进黑洞，导致 `audit.log` 停在 2026-11-12。这是阻塞级 bug。

## What Changes

| # | 优先级 | 问题 | 根因 | 修复方向 |
|---|---|---|---|---|
| P0-1 | 阻塞 | 召回注入为 None | `lmr_recall.py` stdout 输出纯文本，WorkBuddy 合约要求 JSON `{"continue":true,"hookSpecificOutput":{"additionalContext":"..."}}` | 改 output format + 截断预算 |
| P0-2 | 阻塞 | 蒸馏候选全丢弃 | `lmr_stop.py` 对 `batch-distill --dry-run` 的 stdout 设 `DEVNULL`，候选丢黑洞 | 去掉 DEVNULL，写入 staging 文件；保留三审门禁 |
| P1-3 | 高 | LLM 异常不可诊断 | `LLMUnavailable` 吞掉 HTTP 状态码/响应体，统一报"LLM 调用失败" | 异常信息带上状态码与响应体前 200 字符 |
| P2-4 | 中 | 日志乱码 + 重复启动 | Popen 环境未设 UTF-8；启动前不检测端口 | 注入 `PYTHONIOENCODING=utf-8`；端口探测后再启动 |

## Capabilities

- **HookContract** (新增)：定义 hook 脚本与 WorkBuddy 宿主之间的精确合约边界（输出 JSON 格式、异常静默放行、超时/预算硬约束）
- **HostIntegration** (修改)：修复召回注入与蒸馏捕获的格式与数据流
- **Injection** (修改)：注入内容须遵守契约格式
- **LLM** (修改)：异常信息可诊断化

## Impact

- 修改文件：`~/.workbuddy/hooks/lmr_recall.py`、`lmr_stop.py`、`lmr_serve_start.py`（私有 hook）+ `lmr/host/workbuddy.py`（模板同步）+ `lmr/llm.py`（异常诊断）
- 破坏性变更：召回脚本 stdout 格式从纯文本变为 JSON——如有其他工具直接 pipe 它，需同步更新
- 新增测试：hook 输出格式合规测试、蒸馏 staging 写入测试、异常信息含状态码测试、端口探测逻辑测试