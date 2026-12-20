#!/usr/bin/env bash
# 활성화된 프로젝트에서 오프라인 검사와 Vault 기반 Ansible 구문 검사.
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
DIR="$(pwd -P)"
if [[ "${VIRTUAL_ENV:-}" != "$DIR/.venv" ]]; then
  echo 'source activate-env.sh 를 먼저 실행하세요.' >&2; exit 2
fi
python scripts/check_env.py
python tests/test_project.py
ansible-inventory --graph --ask-vault-pass
ansible-playbook playbooks/site.yml --syntax-check --ask-vault-pass
ansible-playbook playbooks/preflight.yml --syntax-check --ask-vault-pass
ansible-playbook playbooks/verify.yml --syntax-check --ask-vault-pass
