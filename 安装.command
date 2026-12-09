#!/bin/bash
# 喜结连李 · 安装脚本
#
# 只需要跑一次。跑完之后双击「启动.command」就能用。
# 用法：在终端里执行  bash 安装.command

set -u

cd "$(dirname "$0")" || exit 1
DIR="$(pwd)"

MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple"

echo "=========================================="
echo "            喜结连李 · 安装"
echo "=========================================="
echo

# ------------------------------------------------------------
# 1. 清掉隔离标记，补上执行权限
# ------------------------------------------------------------
# 从网上传过来的文件会被 macOS 打上「隔离」标记，
# 双击 .command 会提示「无法打开」。这里一次性清掉。

xattr -dr com.apple.quarantine "$DIR" 2>/dev/null
chmod +x "$DIR/启动.command" 2>/dev/null

echo "[1/4] 已清理系统拦截标记"
echo

# ------------------------------------------------------------
# 2. 找一个够新的 Python
# ------------------------------------------------------------

check_python() {
    # 能跑起来、并且版本 >= 3.10 才算数
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
        >/dev/null 2>&1
}

PY=""

for candidate in \
    /opt/homebrew/bin/python3.13 \
    /opt/homebrew/bin/python3.12 \
    /opt/homebrew/bin/python3.11 \
    /opt/homebrew/bin/python3.10 \
    /usr/local/bin/python3.13 \
    /usr/local/bin/python3.12 \
    /usr/local/bin/python3.11 \
    /usr/local/bin/python3.10 \
    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3
do
    if [ -x "$candidate" ] && check_python "$candidate"; then
        PY="$candidate"
        break
    fi
done

# 上面都没找到，再试 PATH 里的 python3
if [ -z "$PY" ]; then
    for name in python3.13 python3.12 python3.11 python3.10 python3; do
        if command -v "$name" >/dev/null 2>&1 && check_python "$name"; then
            PY="$(command -v "$name")"
            break
        fi
    done
fi

if [ -z "$PY" ]; then
    echo "[2/4] 没有找到可用的 Python（需要 3.10 或更新）"
    echo
    echo "macOS 自带的 python3 版本太老，或者根本没装。"
    echo "请先装一个："
    echo
    echo "  1. 浏览器会打开 python.org 的下载页"
    echo "  2. 点黄色的「Download Python 3.x.x」按钮"
    echo "  3. 下载完双击 .pkg，一路点「继续」装完"
    echo "  4. 装完回来重新运行本脚本"
    echo
    open "https://www.python.org/downloads/macos/" 2>/dev/null
    echo
    read -n 1 -s -r -p "按任意键关闭这个窗口"
    exit 1
fi

echo "[2/4] 使用 Python：$PY"
"$PY" -c 'import sys; print("      版本：" + sys.version.split()[0])'
echo

# ------------------------------------------------------------
# 3. 建虚拟环境
# ------------------------------------------------------------

if [ -d ".venv" ]; then
    echo "[3/4] 已经有运行环境，跳过创建"
else
    echo "[3/4] 正在创建运行环境……"
    if ! "$PY" -m venv .venv; then
        echo
        echo "创建失败。可能是磁盘空间不够，或者没有写入权限。"
        read -n 1 -s -r -p "按任意键关闭这个窗口"
        exit 1
    fi
fi
echo

# ------------------------------------------------------------
# 4. 装依赖
# ------------------------------------------------------------

echo "[4/4] 正在下载依赖，大约 200MB，第一次会比较慢……"
echo

".venv/bin/python" -m pip install --upgrade pip --quiet \
    -i "$MIRROR" 2>/dev/null

if ! ".venv/bin/python" -m pip install -i "$MIRROR" \
        "PySide6>=6.7.0" "openai>=1.50.0" "python-dotenv>=1.0.0" "PyYAML>=6.0.0"
then
    echo
    echo "清华镜像装不上，换官方源再试一次……"
    if ! ".venv/bin/python" -m pip install \
            "PySide6>=6.7.0" "openai>=1.50.0" "python-dotenv>=1.0.0" "PyYAML>=6.0.0"
    then
        echo
        echo "依赖安装失败。请把上面的报错截图发给打包的人。"
        read -n 1 -s -r -p "按任意键关闭这个窗口"
        exit 1
    fi
fi

echo
echo "正在检查……"

if ! ".venv/bin/python" -c "import PySide6, openai, yaml, dotenv" 2>/dev/null; then
    echo "检查没通过，依赖可能没装全。"
    read -n 1 -s -r -p "按任意键关闭这个窗口"
    exit 1
fi

# 再补一次权限，防止中途被改
chmod +x "$DIR/启动.command" 2>/dev/null

echo
echo "=========================================="
echo "            安装完成"
echo "=========================================="
echo
echo "以后双击「启动.command」就能打开桌宠。"
echo "第一次打开会让你填 DeepSeek 的密钥，"
echo "怎么拿密钥见「使用说明（Mac）.md」。"
echo
read -n 1 -s -r -p "按任意键关闭这个窗口"
