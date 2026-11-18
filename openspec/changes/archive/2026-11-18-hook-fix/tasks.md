# Tasks: 钩子链路修复

## 前置
- [x] OpenSpec change 已创建
- [x] spec delta 已写（hook-contract / host-integration / injection）
- [x] openspec validate 通过
- [x] specgate bridge → lint → plan 产出两包

## 实现
- [x] P0-1：`lmr_recall.py` 改为输出 JSON 合约格式（含截断预算）
- [x] P0-1：`lmr/host/workbuddy.py` 模板同步更新
- [x] P0-2：`lmr/cli.py` 新增 `batch-distill --json-output` 参数
- [x] P0-2：`lmr_stop.py` 改用 `--json-output` 写入 staging
- [x] P1-3：`lmr/llm.py` 异常信息带上 HTTP 状态码 + 响应体摘要
- [x] P2-4：`lmr_serve_start.py` 加端口探测（socket connect 7867）
- [x] P2-4：`lmr_serve_start.py` 注入 `PYTHONIOENCODING=utf-8`

## 测试
- [x] hook 输出格式合规测试
- [x] LLM 异常信息含状态码测试
- [x] 端口探测逻辑测试
- [x] 全量回归（pytest + gate）

## 收尾
- [x] openspec archive
- [x] 手动验证：WorkBuddy 中发消息检查注入不再是 None