# finances —— hledger 快捷命令（跨平台 Windows / Linux）
# 输入 just help 或 just --list 查看所有命令及说明。常用：
#   just                        今日消费：原价/折扣/实付 + 消费种类
#   just budget                 本月预算执行
#   just app                    启动本地记账工作台（浏览器录入/预算/复盘）

set windows-shell := ["powershell", "-NoProfile", "-Command"]

# Python 探测：排除 WindowsApps 占位程序，兜底 WorkBuddy 自带 Python
pywin := "$pyexe = $null; foreach ($cand in @('python3','python')) { $found = Get-Command $cand -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' } | Select-Object -First 1; if ($found) { $pyexe = $found.Source; break } }; if (-not $pyexe) { $g = Get-ChildItem \"$env:USERPROFILE\\.workbuddy\\binaries\\python\\versions\\*\\python*.exe\" -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'python3*.exe' -or $_.Name -eq 'python.exe' } | Select-Object -First 1; if ($g) { $pyexe = $g.FullName } }; if (-not $pyexe) { Write-Output '未找到可用的 Python 3'; exit 1 }; & $pyexe"

# 敲 just 等价于 just today
alias default := today

# 本地记账工作台：录入 / 流水 / 预算 / 复盘 / 设置（默认端口 8765）
[windows]
app +args="":
    @cmd /c run.bat {{args}}

[unix]
app +args="":
    @sh run.sh {{args}}

# 今日消费：原价/折扣/实付 + 消费种类（可指定日期，如 just today 2026-12-02）
[windows]
today +args="":
    @{{pywin}} today.py {{args}}

[unix]
today +args="":
    @python3 today.py {{args}}

# 范围消费（默认本月；给定起止日期则含两端）
[windows]
range from="this month" to="" +args="":
    @$p = '{{from}}'; $extra = ''; if ($p.StartsWith('--')) { $extra = $p; $p = 'this month' }; if ('{{to}}' -ne '') { $p = $p + '..' + (Get-Date '{{to}}').AddDays(1).ToString('yyyy-MM-dd') }; {{pywin}} today.py $p $extra {{args}}

[unix]
range from="this month" to="" +args="":
    @p='{{from}}'; extra=''; case "$p" in --*) extra="$p"; p='this month';; esac; if [ -n '{{to}}' ]; then p="$p..$(date -d '{{to}} +1 day' +%Y-%m-%d 2>/dev/null || date -j -v+1d -f %Y-%m-%d '{{to}}' +%Y-%m-%d)"; fi; python3 today.py "$p" $extra {{args}}

# 月度预算执行（--all 含家庭支持；可指定月份如 just budget 2027-01）
[windows]
budget +args="":
    @{{pywin}} budget.py {{args}}

[unix]
budget +args="":
    @python3 budget.py {{args}}

# 待报销追踪：business 垫付中未打 :reimbursed: 的交易
[windows]
reimburse:
    @{{pywin}} stats.py reimburse

[unix]
reimburse:
    @python3 stats.py reimburse

# 搜索消费流水（最近30笔，--all 看全部），如 just find 奶茶 --all
[windows]
find +args="":
    @{{pywin}} stats.py find {{args}}

[unix]
find +args="":
    @python3 stats.py find {{args}}

# 年度预算复盘：超支类别盘点（可指定年份如 just review 2026）
[windows]
review +args="":
    @{{pywin}} stats.py review {{args}}

[unix]
review +args="":
    @python3 stats.py review {{args}}

# 帮助：列出所有可用命令（等价 just --list）
[windows]
help:
    @Write-Output '可用命令（完整说明见 just --list）：'; @('  just app        本地记账工作台（浏览器录入/预算/复盘）','  just            今日消费：原价/折扣/实付 + 消费种类','  just range      区间消费（默认本月，可带起止日期）','  just budget     本月预算执行','  just reimburse  待报销追踪','  just review     年度预算复盘','  just find 关键词  搜索流水','  just help       本帮助') | ForEach-Object { Write-Output $_ }

[unix]
help:
    @printf '%s\n' '可用命令（完整说明见 just --list）：' '  just app        本地记账工作台（浏览器录入/预算/复盘）' '  just            今日消费：原价/折扣/实付 + 消费种类' '  just range      区间消费（默认本月，可带起止日期）' '  just budget     本月预算执行' '  just reimburse  待报销追踪' '  just review     年度预算复盘' '  just find 关键词  搜索流水' '  just help       本帮助'
