# 记忆换机 · 一键导入（Windows）
# 用法：双击同目录的 switch-machine.cmd，不要直接右键运行本文件。

$ErrorActionPreference = 'Continue'
try { chcp 65001 | Out-Null } catch { }
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding } catch { }
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$SelfDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Repo = (Resolve-Path (Join-Path $SelfDir '..')).Path

function Write-Step([string]$Text) { Write-Host $Text -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host $Text -ForegroundColor Green }
function Write-Caution([string]$Text) { Write-Host $Text -ForegroundColor Yellow }

function Stop-Here([string]$Message) {
    Write-Host ''
    Write-Host "  [x] $Message" -ForegroundColor Red
    Write-Host ''
    Write-Host '  已中止，记忆数据没有被修改。修好上面的问题后，再双击一次即可。'
    Write-Host ''
    [void](Read-Host '按回车关闭窗口')
    exit 1
}

Write-Host '============================================'
Write-Host '   记忆换机 · 一键导入'
Write-Host '============================================'
Write-Host ''

# ---------- 1 找 Python ----------
$PyExe = $null
$PyArgs = @()
$PyVer = ''
foreach ($cand in @(@('py', @('-3')), @('python', @()))) {
    $exe = $cand[0]
    $extra = $cand[1]
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    $out = & $exe @extra -c "import sys;print(sys.version.split()[0])" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $PyExe = $exe
        $PyArgs = $extra
        $PyVer = (@($out) | Select-Object -First 1)
        break
    }
}
if (-not $PyExe) {
    Stop-Here '没找到 Python。去 python.org 装 3.11 以上，安装时勾选 "Add python.exe to PATH"。'
}
Write-Host ("[1/6] Python {0}   OK" -f $PyVer) -ForegroundColor Green

function Invoke-Mem {
    param([string[]]$MemArgs)
    & $PyExe @PyArgs mem.py @MemArgs | Out-Host
    return $LASTEXITCODE
}

# ---------- 2 找程序 ----------
if (-not (Test-Path (Join-Path $Repo 'mem.py'))) {
    $Repo = Join-Path $env:USERPROFILE 'letme-remember'
    if (Test-Path (Join-Path $Repo 'mem.py')) {
        Write-Host "[2/6] 程序已存在   $Repo"
    } else {
        if (Test-Path $Repo) {
            Stop-Here "目录 $Repo 已存在但不完整。把它整个删掉，再双击一次。"
        }
        Write-Step '[2/6] 第一次使用，正在下载程序（约 5 MB）...'
        git clone https://ghfast.top/https://github.com/supernisy/letme-remember.git $Repo 2>$null | Out-Null
        if (-not (Test-Path (Join-Path $Repo 'mem.py'))) {
            git clone https://github.com/supernisy/letme-remember.git $Repo | Out-Null
        }
        if (-not (Test-Path (Join-Path $Repo 'mem.py'))) {
            Stop-Here '程序下载失败。检查网络后重试；或到 GitHub 页面点 Code - Download ZIP 解压后直接双击里面的脚本。'
        }
        Write-Ok "      程序已下载   $Repo"
    }
} else {
    Write-Host "[2/6] 程序已就位   $Repo"
}

Set-Location $Repo

# ---------- 3 依赖 ----------
& $PyExe @PyArgs -m pip install -r requirements.txt --quiet --disable-pip-version-check 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $PyExe @PyArgs -m pip install -r requirements.txt --quiet --user --disable-pip-version-check 2>$null | Out-Null
}
if ($LASTEXITCODE -ne 0) {
    Write-Caution '[3/6] 依赖未装成功   检索会自动降级，不影响导入'
} else {
    Write-Ok '[3/6] 依赖 OK'
}

# ---------- 4 找包 ----------
function Find-Package {
    foreach ($dir in @($SelfDir, (Join-Path $env:USERPROFILE 'Downloads'), $Repo)) {
        if (-not (Test-Path $dir)) { continue }
        $found = Get-ChildItem -Path $dir -Filter '*.lmrpkg' -File -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    return $null
}

$Pkg = Find-Package
if (-not $Pkg) {
    Stop-Here '没找到迁移包（.lmrpkg）。把 lmrpkg-xxxx.lmrpkg 放到 switch-machine.cmd 同一个文件夹里，再双击一次。'
}
Write-Host "[4/6] 迁移包   $Pkg"

$rc = Invoke-Mem @('import', '--from', $Pkg, '--inspect')
if ($rc -ne 0) {
    Stop-Here '包体检没通过（原因见上）。可能是传输损坏，回旧机重新导出一次。'
}
Write-Ok '          包体完好（未动数据）'

# ---------- 5 钥匙 ----------
Write-Host ''
Write-Host '[5/6] 输入钥匙'
Write-Host '      短码 12 位、72 小时有效、只能用一次；根密钥 44 字符、长期可用。'
$grant = Read-Host '      12 位短码（直接回车则改用根密钥）'
$keyArgs = @()
if (-not [string]::IsNullOrWhiteSpace($grant)) {
    $keyArgs = @('--grant', $grant.Trim())
} else {
    $root = Read-Host '      根密钥（44 字符）'
    if ([string]::IsNullOrWhiteSpace($root)) {
        Stop-Here '没有输入钥匙。'
    }
    $keyArgs = @('--key', $root.Trim())
}

Write-Host ''
Write-Host '       试运行（全流程走一遍，不落盘）...'
$rc = Invoke-Mem (@('import', '--from', $Pkg) + $keyArgs + @('--dry-run'))
if ($rc -ne 0) {
    Stop-Here "试运行失败（退出码 $rc）。5 = 钥匙不对或过期；6 = 包损坏；7 = 被安全策略阻断。"
}

Write-Host ''
Write-Host '       正式导入...'
$rc = Invoke-Mem (@('import', '--from', $Pkg) + $keyArgs)
if ($rc -ne 0) {
    Stop-Here "导入失败（退出码 $rc）。数据未被修改，可以换根密钥重试。"
}

# ---------- 6 自检 ----------
Write-Host ''
Write-Host '[6/6] 自检'
$rc = Invoke-Mem @('doctor')

Write-Host ''
if ($rc -eq 0) {
    Write-Host '============================================' -ForegroundColor Green
    Write-Host '   完成，记忆已经可以用了。' -ForegroundColor Green
    Write-Host '   随便搜一条试试：' -ForegroundColor Green
    Write-Host '       python mem.py recall 关键词' -ForegroundColor Green
    Write-Host '============================================' -ForegroundColor Green
} else {
    Write-Caution "   自检有未通过项（退出码 $rc）。"
    Write-Caution '   看上面 [FAIL] 那行末尾的建议，处理完再运行一次 doctor。'
}
Write-Host ''
Write-Host '   包文件现在可以删了；旧机器在确认无误前先别清空。'
Write-Host ''
[void](Read-Host '按回车关闭窗口')
