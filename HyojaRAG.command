#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:$PATH"
if ! bash run.sh --gui; then
    echo "시작 실패. Python 3.12와 Git 설치 및 위 오류를 확인하세요."
    read -r -p "Enter를 누르면 종료합니다."
    exit 1
fi
