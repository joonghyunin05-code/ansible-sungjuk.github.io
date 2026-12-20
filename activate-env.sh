#!/usr/bin/env bash
# 반드시 source activate-env.sh로 현재 Bash 셸에 적용한다.
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo 'Usage: source activate-env.sh' >&2
  exit 2
fi
_sungjuk_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || return 1
if [[ ! -r "$_sungjuk_root/.venv/bin/activate" || ! -x "$_sungjuk_root/.venv/bin/ansible" ]]; then
  echo '먼저 bash scripts/bootstrap.sh 를 실행하세요.' >&2
  unset _sungjuk_root
  return 1
fi
cd "$_sungjuk_root" || return 1
source "$_sungjuk_root/.venv/bin/activate" || return 1
unset ANSIBLE_COLLECTIONS_PATH ANSIBLE_COLLECTIONS_PATHS ANSIBLE_COLLECTIONS_SCAN_SYS_PATH
export ANSIBLE_CONFIG="$_sungjuk_root/ansible.cfg"
unset _sungjuk_root
python --version
ansible --version
