# 代码库上下文（给实现方）

## 影响范围

| 文件 | 类型 | 说明 |
|---|---|---|
| `C:/Users/super/.workbuddy/hooks/lmr_recall.py` | hook 脚本（私有） | UserPromptSubmit 召回注入 |
| `C:/Users/super/.workbuddy/hooks/lmr_stop.py` | hook 脚本（私有） | Stop 蒸馏捕获 |
| `C:/Users/super/.workbuddy/hooks/lmr_serve_start.py` | hook 脚本（私有） | SessionStart 服务拉起 |
| `C:/letme-remember/lmr/host/workbuddy.py` | 模板（代码仓） | 模板同步源，hook 脚本由它生成 |
| `C:/letme-remember/lmr/llm.py` | 引擎（代码仓） | LLM 客户端 `LLMClient.chat()` |
| `C:/letme-remember/lmr/cli.py` | 引擎（代码仓） | `batch-distill` 子命令 |

## 关键约束

- 数据目录 `~/.letme-remember/data/config.json` 含明文 API key，任何日志/错误输出/提交信息中禁止打印。
- hook 脚本薄壳原则：只转换事件 → mem.py 调用，逻辑全在引擎里。
- hook_runner.py 安全包装：exit 2 = 拦截，其余一律放行（exit 0）。
- settings.json 中 hook 命令路径不变，只改 hook 脚本内部。

## 已有模块速查

- `lmr/index.py`：recall() 含语义/关键词融合检索，access 表记录命中
- `lmr/incremental.py`：distill_chunked() 分块蒸馏，复用 chunk.py
- `lmr/chunk.py`：chunk_transcript() 确定性切分，DEFAULT_MAX_CHARS=6000
- `lmr/config.py`：DEFAULT_SETTINGS 含 injection_budget_bytes=8192
- `lmr/serve.py`：常驻召回服务，监听 127.0.0.1:7867

## 测试目录约定

- `tests/unit/`：纯逻辑 · `tests/integration/`：模块协作 · `tests/e2e/`：全流程
- 测试基类：`tests/base.py` 的 `MemTestCase`
- 准入门禁：`tools/gate.py`
