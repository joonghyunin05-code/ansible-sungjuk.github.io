#!/usr/bin/env bash
# Control node에서 nova 계정으로 실행. 시스템 Python/Ansible 수정 금지.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
if [[ "$EUID" -eq 0 ]]; then
  echo 'root가 아닌 일반 실습 계정으로 실행하세요.' >&2
  exit 2
fi
command -v python3.12 >/dev/null || { echo 'sudo dnf install -y python3.12 python3.12-pip' >&2; exit 1; }
if [[ ! -e .venv ]]; then
  python3.12 -m venv .venv
elif [[ ! -x .venv/bin/python ]]; then
  echo '.venv 상태가 올바르지 않습니다. 기존 디렉터리 백업 후 재생성하세요.' >&2
  exit 1
fi
.venv/bin/python -c 'import sys; assert sys.version_info[:2] == (3,12), "Python 3.12 required"'
# bootstrap은 별도 프로세스: 호출한 셸의 환경을 변경하지 않는다.
source .venv/bin/activate
unset ANSIBLE_COLLECTIONS_PATH ANSIBLE_COLLECTIONS_PATHS ANSIBLE_COLLECTIONS_SCAN_SYS_PATH
export ANSIBLE_CONFIG="$ROOT/ansible.cfg"
python -m pip install -r requirements-core.txt
mkdir -p collections output
# 명시적으로 지정한 프로젝트 디렉터리에만 설치/갱신한다.
ansible-galaxy collection install -r requirements.yml -p "$ROOT/collections" --force
python -m pip freeze > output/requirements-lock.txt
python scripts/check_env.py
printf '\n환경 활성화: source activate-env.sh\n'
