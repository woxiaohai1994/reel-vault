#!/bin/sh
cd "$(dirname "$0")" || exit 1
for p in python3.12 python3.13 python3 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 /usr/local/bin/python3.12 /usr/local/bin/python3.13 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(sys.version_info[:2] not in ((3,12),(3,13)))' >/dev/null 2>&1; then
    "$p" launch.py "$@"
    code=$?
    if [ "$code" -ne 0 ] && [ -t 0 ]; then
      printf '\n按回车关闭窗口。'
      read -r ignored
    fi
    exit "$code"
  fi
done
printf '%s\n' '没有找到 Python 3.12 或 3.13。请先从 python.org 安装，再双击这个文件。' 'https://www.python.org/downloads/macos/'
if [ -t 0 ]; then
  printf '按回车关闭窗口。'
  read -r ignored
fi
exit 1
