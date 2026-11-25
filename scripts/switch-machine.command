#!/usr/bin/env bash
# 记忆换机 · 一键导入（macOS / Linux）
# 用法：双击本文件。若系统提示没有执行权限，在终端里执行：
#   chmod +x switch-machine.command

set -u

SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$SELF_DIR/.." && pwd)"

say() { printf '%s\n' "$*"; }
ok() { printf '\033[32m%s\033[0m\n' "$*"; }
caution() { printf '\033[33m%s\033[0m\n' "$*"; }
bad() { printf '\033[31m%s\033[0m\n' "$*"; }

stop() {
    echo
    bad "  [x] $*"
    echo
    say "  已中止，记忆数据没有被修改。修好上面的问题后，再双击一次即可。"
    echo
    read -r -p "按回车关闭窗口" _
    exit 1
}

echo "============================================"
echo "   记忆换机 · 一键导入"
echo "============================================"
echo

# ---------- 1 找 Python ----------
PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
        if "$cand" -c 'import sys; assert sys.version_info >= (3, 11)' >/dev/null 2>&1; then
            PY="$cand"
            break
        fi
    fi
done
[ -n "$PY" ] || stop "没找到 Python 3.11 以上。到 python.org 装一个，或先执行 xcode-select --install。"
echo "[1/6] $("$PY" -V 2>&1)   OK"

# ---------- 2 找程序 ----------
if [ ! -f "$REPO/mem.py" ]; then
    REPO="$HOME/letme-remember"
    if [ -f "$REPO/mem.py" ]; then
        echo "[2/6] 程序已存在   $REPO"
    else
        [ -e "$REPO" ] && stop "目录 $REPO 已存在但不完整。把它删掉，再双击一次。"
        echo "[2/6] 第一次使用，正在下载程序（约 5 MB）..."
        git clone https://ghfast.top/https://github.com/supernisy/letme-remember.git "$REPO" >/dev/null 2>&1 \
            || git clone https://github.com/supernisy/letme-remember.git "$REPO" >/dev/null 2>&1
        [ -f "$REPO/mem.py" ] || stop "程序下载失败。检查网络后重试；或到 GitHub 点 Code - Download ZIP，解压后直接双击里面的脚本。"
        ok "      程序已下载   $REPO"
    fi
else
    echo "[2/6] 程序已就位   $REPO"
fi
cd "$REPO" || stop "无法进入 $REPO"

# ---------- 3 依赖 ----------
if "$PY" -m pip install -r requirements.txt --quiet --disable-pip-version-check >/dev/null 2>&1; then
    ok "[3/6] 依赖 OK"
else
    caution "[3/6] 依赖未装成功   检索会自动降级，不影响导入"
fi

# ---------- 4 找包 ----------
find_pkg() {
    for dir in "$SELF_DIR" "$HOME/Downloads" "$REPO"; do
        [ -d "$dir" ] || continue
        found="$(ls -t "$dir"/*.lmrpkg 2>/dev/null | head -1)"
        if [ -n "$found" ]; then
            printf '%s' "$found"
            return 0
        fi
    done
    return 1
}

PKG="$(find_pkg)" || stop "没找到迁移包（.lmrpkg）。把它放到脚本同一个文件夹里，再双击一次。"
echo "[4/6] 迁移包   $PKG"

"$PY" mem.py import --from "$PKG" --inspect || stop "包体检没通过（原因见上）。可能是传输损坏，回旧机重新导出一次。"
ok "          包体完好（未动数据）"

# ---------- 5 钥匙 ----------
echo
echo "[5/6] 输入钥匙"
echo "      短码 12 位、72 小时有效、只能用一次；根密钥 44 字符、长期可用。"
read -r -p "      12 位短码（直接回车则改用根密钥）: " GRANT
GRANT="$(printf '%s' "$GRANT" | tr -d '[:space:]')"
if [ -n "$GRANT" ]; then
    KEYARGS=(--grant "$GRANT")
else
    read -r -p "      根密钥（44 字符）: " ROOTKEY
    ROOTKEY="$(printf '%s' "$ROOTKEY" | tr -d '[:space:]')"
    [ -n "$ROOTKEY" ] || stop "没有输入钥匙。"
    KEYARGS=(--key "$ROOTKEY")
fi

echo
echo "       试运行（全流程走一遍，不落盘）..."
"$PY" mem.py import --from "$PKG" "${KEYARGS[@]}" --dry-run \
    || stop "试运行失败。5 = 钥匙不对或过期；6 = 包损坏；7 = 被安全策略阻断。"

echo
echo "       正式导入..."
"$PY" mem.py import --from "$PKG" "${KEYARGS[@]}" \
    || stop "导入失败。数据未被修改，可以换根密钥重试。"

# ---------- 6 自检 ----------
echo
echo "[6/6] 自检"
"$PY" mem.py doctor
DOC=$?

echo
if [ "$DOC" -eq 0 ]; then
    ok "============================================"
    ok "   完成，记忆已经可以用了。"
    ok "   随便搜一条试试：python mem.py recall 关键词"
    ok "============================================"
else
    caution "   自检有未通过项（退出码 $DOC）。"
    caution "   看上面 [FAIL] 那行末尾的建议，处理完再运行一次 doctor。"
fi
echo
echo "   包文件现在可以删了；旧机器在确认无误前先别清空。"
echo
read -r -p "按回车关闭窗口" _
