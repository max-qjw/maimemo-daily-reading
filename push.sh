#!/usr/bin/env bash
# 把当日文章与词表推送到 GitHub 仓库。
# Token 从 /root/.gh_token_classic 读取（权限 600），不会写进仓库。
set -euo pipefail

REPO_DIR="/workspace/maimemo-daily-reading"
TOKEN_FILE="/root/.gh_token_classic"

if [ ! -f "$TOKEN_FILE" ]; then
  echo "错误: 找不到 Token 文件 $TOKEN_FILE" >&2
  exit 1
fi
source "$TOKEN_FILE"
if [ -z "${GH_TOKEN_CLASSIC:-}" ]; then
  echo "错误: GH_TOKEN_CLASSIC 为空" >&2
  exit 1
fi

cd "$REPO_DIR"

# 若尚未初始化 git，则克隆仓库内容覆盖本地（保留文章）
if [ ! -d .git ]; then
  git init -q
  git config user.name "max-qjw"
  git config user.email "max-qjw@users.noreply.github.com"
  git remote add origin "https://oauth2:${GH_TOKEN_CLASSIC}@github.com/max-qjw/maimemo-daily-reading.git"
fi

git add -A
if git diff --cached --quiet; then
  echo "没有变更需要提交"
  exit 0
fi

MSG="${1:-Daily reading $(date +%F)}"
git commit -q -m "$MSG"
git push -q origin HEAD:main
echo "推送成功: $MSG"
