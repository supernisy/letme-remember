"""WorkBuddy 宿主适配器。

把 WorkBuddy 的会话边界事件映射到 lmr 引擎的统一接口。hook 脚本是薄壳：
只负责把事件转换成对 mem.py 的调用，记忆逻辑全在引擎里。

真实 hook 规范（WorkBuddy / CodeBuddy Code 同源）：
- 事件：SessionStart / SessionEnd / Stop / UserPromptSubmit / PreToolUse ...
- hook 脚本从 stdin 读取 JSON，含 transcript_path / session_id 等字段；
- 配置在 ~/.workbuddy/settings.json 的 hooks 键，命令为
  <workbuddy-python> <脚本路径>，type=command。

本适配器的动作映射：
- on_recall（读/注入）→ UserPromptSubmit（用户每次提问时召回相关记忆）；
- on_capture（写/蒸馏）→ Stop（会话结束，从 transcript_path 蒸馏）。
"""

from __future__ import annotations

import json
from pathlib import Path

from .base import HostAdapter

# 代码仓库根：本文件位于 <repo>/lmr/host/，上溯两级即仓库根（mem.py 所在）。
REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# WorkBuddy 的用户级配置与 hook 目录。
WB_DIR = Path.home() / ".workbuddy"
WB_SETTINGS = WB_DIR / "settings.json"
WB_HOOKS_DIR = WB_DIR / "hooks"
# 解释器路径：用正斜杠（Windows 下反斜杠写进 JSON 会被当转义序列，
# 曾导致「Userssuper.workuddy」残缺路径、所有会话报错的事故）。
WB_PYTHON = "C:/Users/super/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
# 安全包装器：保证「目标脚本找不到/崩溃 → exit 0 放行，仅透传 exit 2 拦截」。
# 所有 hook 的 command 都经它调用，绝不让主流程卡死。
WB_HOOK_RUNNER = "C:/Users/super/.workbuddy/hooks/hook_runner.py"


def _hook_script_path(name):
    return WB_HOOKS_DIR / ("lmr_%s.py" % name)


def _posix(p) -> str:
    """把路径转成正斜杠字符串，避免反斜杠写进 JSON 被转义吞掉。"""
    return Path(p).as_posix()


class WorkBuddyAdapter(HostAdapter):
    name = "workbuddy"

    def on_recall(self) -> str:
        """读路径：召回相关记忆注入宿主上下文（挂 UserPromptSubmit）。"""
        return "recall"

    def on_capture(self, transcript_path: str) -> str:
        """写路径：捕获会话记录后台异步蒸馏（挂 Stop）。"""
        return "capture %s" % transcript_path

    def install(self, paths) -> dict:
        """生成 hook 脚本并注册到 WorkBuddy settings.json，幂等。"""
        WB_HOOKS_DIR.mkdir(parents=True, exist_ok=True)
        installed = {}

        # 1. 生成 SessionStart hook 脚本（会话启动 → 拉起服务 + 注入索引）。
        serve_start_script = _hook_script_path("serve_start")
        serve_start_script.write_text(self._serve_start_script(paths), encoding="utf-8")
        installed["serve_start_script"] = str(serve_start_script)

        # 2. 生成 Stop hook 脚本（会话结束 → 后台蒸馏）。
        stop_script = _hook_script_path("stop")
        stop_script.write_text(self._stop_script(paths), encoding="utf-8")
        installed["stop_script"] = str(stop_script)

        # 3. 生成 UserPromptSubmit hook 脚本（提问 → 召回注入）。
        recall_script = _hook_script_path("recall")
        recall_script.write_text(self._recall_script(paths), encoding="utf-8")
        installed["recall_script"] = str(recall_script)

        # 3. 注册到 settings.json（幂等：已存在则跳过）。
        registered = self._register_hooks()
        installed.update(registered)
        return installed

    def _serve_start_script(self, paths) -> str:
        """SessionStart hook：拉起常驻召回服务 + 注入全量记忆索引。

        薄壳：先探测端口 7867，无服务则后台拉起；服务就绪后走本地关键词
        注入 Top-N 记忆索引到宿主上下文，格式与 UserPromptSubmit 相同的 JSON 合约。
        自保护：mem.py 找不到 / 端口探测失败 / 注入失败 → 静默放行（exit 0）。
        """
        mem_py = _posix(REPO_ROOT / "mem.py")
        data_dir = str(paths.root)
        return '''"""WorkBuddy SessionStart hook：拉起常驻召回服务 + 注入记忆索引。

薄壳：会话启动时，先探测端口 7867 是否已有服务在监听；
有则跳过，无则后台启动 mem.py serve（离线加载向量模型约 11 秒）。
服务就绪后（或已有服务），注入 Top-N 记忆索引到宿主上下文，
格式与 UserPromptSubmit 相同的 JSON 合约。
启动失败 / 注入失败绝不影响会话（exit 0）。
"""
import json
import os
import socket
import subprocess
import sys

MEM_PY = %r
DATA_DIR = %r
SERVE_PORT = 7867

if not os.path.isfile(MEM_PY):
    sys.exit(0)  # mem.py 不存在 → 放行

def _port_in_use(port, host='127.0.0.1', timeout=0.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        s.close()
        return True
    except (socket.error, OSError):
        return False

try:
    if not _port_in_use(SERVE_PORT):
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lmr_serve.log")
        cmd = [sys.executable, MEM_PY, "serve", "--data-dir", DATA_DIR]
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        with open(log_path, "a", encoding="utf-8") as logf:
            subprocess.Popen(cmd, stdout=logf, stderr=logf,
                             env=env,
                             close_fds=True,
                             creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))

    try:
        cmd = [sys.executable, MEM_PY, "inject", "--data-dir", DATA_DIR,
               "--query", " ", "--limit", "10"]
        env = dict(os.environ)
        env["LMR_DISABLE_EMBEDDING"] = "1"
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                env=env, timeout=10)
        raw = result.stdout.strip()
        if raw:
            output = {
                "continue": True,
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": raw,
                },
            }
            print(json.dumps(output, ensure_ascii=False))
    except Exception:
        pass
except Exception:
    pass
''' % (mem_py, data_dir)

    def _stop_script(self, paths) -> str:
        """Stop hook：从 stdin 读 transcript_path，后台异步蒸馏，不阻塞。

        候选写入 staging/ 暂存文件，不入库；后续由人审批。
        自保护：mem.py 找不到 / 读 stdin 失败 → 静默放行（exit 0）。
        """
        mem_py = _posix(REPO_ROOT / "mem.py")
        data_dir = str(paths.root)
        return '''"""WorkBuddy Stop hook：会话结束后台异步蒸馏，不阻塞对话。

薄壳：从 stdin 读 hook JSON 拿 transcript_path，转成对 mem.py
batch-distill --json-output 的调用，候选存入 staging/ 暂存区；
蒸馏逻辑在 lmr 引擎里。后台执行，快速返回。
自保护：mem.py 找不到 / 读 stdin 失败 → 静默放行（exit 0）。
"""
import json
import os
import subprocess
import sys
from datetime import datetime

MEM_PY = %r
DATA_DIR = %r

if not os.path.isfile(MEM_PY):
    sys.exit(0)  # mem.py 不存在 → 放行

try:
    payload = json.loads(sys.stdin.read())
    transcript = payload.get("transcript_path") or ""
except Exception:
    transcript = ""

if transcript and os.path.isfile(transcript):
    ts = datetime.now().isoformat().replace(":", "").split(".")[0]
    staging_dir = os.path.join(DATA_DIR, "staging")
    os.makedirs(staging_dir, exist_ok=True)
    out_file = os.path.join(staging_dir, "hook-candidates-" + ts + ".json")
    cmd = [sys.executable, MEM_PY, "batch-distill", "--data-dir", DATA_DIR,
           "--file", transcript, "--json-output", out_file]
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass  # 启动失败 → 静默放行
''' % (mem_py, data_dir)

    def _recall_script(self, paths) -> str:
        """UserPromptSubmit hook：召回相关记忆注入上下文（常驻服务客户端版）。

        薄壳：从 stdin 读 prompt，优先向常驻召回服务请求语义召回；
        服务不可用时降级为本地纯关键词召回。stdout 输出 WorkBuddy hook
        合约 JSON，含 hookSpecificOutput.additionalContext。
        自保护：mem.py 找不到 / 读 stdin 失败 / 调用异常 → 静默放行。
        """
        mem_py = _posix(REPO_ROOT / "mem.py")
        data_dir = str(paths.root)
        return '''"""WorkBuddy UserPromptSubmit hook：召回相关记忆注入上下文（常驻服务客户端版）。

薄壳：从 stdin 读 prompt，优先向常驻召回服务（mem.py serve）发请求拿
语义召回结果（毫秒级）；服务不可用 / 超时 / 异常时，降级为本地纯关键词
召回（mem.py inject --query，禁用 embedding），保证绝不让主流程卡死。

stdout 输出 JSON 合约格式，注入宿主本轮上下文。
自保护：mem.py 找不到 / 读 stdin 失败 / 调用异常 → 静默放行（exit 0）。
"""
import json
import os
import subprocess
import sys

MEM_PY = %r
DATA_DIR = %r

SERVE_HOST = '127.0.0.1'
SERVE_PORT = 7867
SERVE_TIMEOUT = 2.0
INJECTION_BUDGET_BYTES = 8192

if not os.path.isfile(MEM_PY):
    sys.exit(0)

query = ""
try:
    payload = json.loads(sys.stdin.read())
    query = payload.get("prompt") or ""
except Exception:
    query = ""

if not query:
    sys.exit(0)


def _recall_from_serve(query):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(SERVE_TIMEOUT)
    try:
        s.connect((SERVE_HOST, SERVE_PORT))
        s.sendall((json.dumps({"op": "recall", "query": query, "limit": 10})
                   + "\\n").encode("utf-8"))
        raw = b""
        while b"\\n" not in raw:
            chunk = s.recv(4096)
            if not chunk:
                break
            raw += chunk
        resp = json.loads(raw.decode("utf-8", "ignore"))
        if resp.get("ok"):
            return resp.get("results", [])
        return None
    except Exception:
        return None
    finally:
        s.close()


def _format_context_from_results(results, budget_bytes=INJECTION_BUDGET_BYTES):
    if not results:
        return ""
    sorted_results = sorted(
        results,
        key=lambda x: float(x.get("boost") or x.get("score") or 1.0),
        reverse=True,
    )
    lines = []
    total_bytes = 0
    kept = 0
    for it in sorted_results:
        abstract = (it.get("abstract") or "").strip()
        entry_id = it.get("id") or ""
        if not abstract:
            continue
        line = "- " + abstract + " [" + entry_id + "]\\n"
        if total_bytes + len(line.encode("utf-8")) > budget_bytes:
            break
        lines.append(line)
        total_bytes += len(line.encode("utf-8"))
        kept += 1
    result = "".join(lines)
    skipped = len(results) - kept
    if skipped > 0:
        result += "(已截断 " + str(skipped) + " 条，预算 " + str(budget_bytes) + " bytes)"
    return result


def _emit_json(additional_context):
    output = {
        "continue": True,
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": additional_context,
        },
    }
    print(json.dumps(output, ensure_ascii=False))


# 1) 优先走常驻服务（毫秒级、带语义向量）。
try:
    results = _recall_from_serve(query)
    if results:
        ctx = _format_context_from_results(results)
        if ctx.strip():
            _emit_json(ctx)
            sys.exit(0)
except Exception:
    pass

# 2) 兜底：本地纯关键词召回（禁用 embedding，零模型零网络，毫秒级）。
try:
    cmd = [sys.executable, MEM_PY, "inject", "--data-dir", DATA_DIR,
           "--query", query, "--limit", "10"]
    env = dict(os.environ)
    env["LMR_DISABLE_EMBEDDING"] = "1"
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                            env=env, timeout=10)
    raw = result.stdout.strip()
    if raw:
        _emit_json(raw)
    sys.exit(0)
except Exception:
    sys.exit(0)
''' % (mem_py, data_dir)

    def _register_hooks(self) -> dict:
        """把 hook 注册进 settings.json，幂等（已存在则跳过）。

        路径一律转正斜杠（as_posix），并经由 hook_runner 包装器调用，
        避免反斜杠被 JSON 转义吞掉、以及脚本异常导致主流程卡死。
        """
        if not WB_SETTINGS.is_file():
            settings = {}
        else:
            try:
                settings = json.loads(WB_SETTINGS.read_text(encoding="utf-8"))
            except ValueError:
                settings = {}
        hooks = settings.setdefault("hooks", {})
        serve_start_path = _posix(_hook_script_path("serve_start"))
        stop_path = _posix(_hook_script_path("stop"))
        recall_path = _posix(_hook_script_path("recall"))

        added = {"SessionStart": False, "Stop": False, "UserPromptSubmit": False}

        # SessionStart 事件：追加一个 hook（若未注册）。
        session_entries = hooks.setdefault("SessionStart", [])
        if not self._already_registered(session_entries, serve_start_path):
            session_entries.append({
                "matcher": "startup",
                "hooks": [{"type": "command",
                           "command": "%s %s %s" % (WB_PYTHON, WB_HOOK_RUNNER, serve_start_path),
                           "timeout": 5}],
            })
            added["SessionStart"] = True

        # Stop 事件：追加一个 hook（若未注册）。
        stop_entries = hooks.setdefault("Stop", [])
        if not self._already_registered(stop_entries, stop_path):
            stop_entries.append({
                "hooks": [{"type": "command",
                           "command": "%s %s %s" % (WB_PYTHON, WB_HOOK_RUNNER, stop_path),
                           "timeout": 5}],
            })
            added["Stop"] = True

        # UserPromptSubmit 事件：追加一个 hook（若未注册）。
        recall_entries = hooks.setdefault("UserPromptSubmit", [])
        if not self._already_registered(recall_entries, recall_path):
            recall_entries.append({
                "hooks": [{"type": "command",
                           "command": "%s %s %s" % (WB_PYTHON, WB_HOOK_RUNNER, recall_path),
                           "timeout": 15}],
            })
            added["UserPromptSubmit"] = True

        settings["hooks"] = hooks
        WB_SETTINGS.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"registered": added}

    @staticmethod
    def _already_registered(entries, script_path):
        for entry in entries:
            for hook in entry.get("hooks", []):
                if script_path in hook.get("command", ""):
                    return True
        return False
