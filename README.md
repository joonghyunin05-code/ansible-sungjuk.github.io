[README.md](https://github.com/user-attachments/files/36612132/README.md)
# Sungjuk E2E Infrastructure Automation v2.1.0 — RHEL 9.9 / Ansible Core 2.21

전용 VMware Host-Only 실습 VM 3대에서 Ansible로 Apache + PHP-FPM + MariaDB 기반 성적 조회 서비스를 자동 배포한다. **실제 개인정보를 사용하지 않는다.** Apache/MariaDB를 선택했으며 Nginx/MySQL 동시 설치는 하지 않는다. v2.1에서는 MariaDB TLS 경로 및 Apache 기본 SSL 충돌을 수정했고, Control Node Python 3.12 가상환경과 Core 2.21, 프로젝트 전용 Collection 경로를 사용한다. 기존 시스템 Ansible 2.14.18은 유지한다.

## 1. 토폴로지

| 역할 | 호스트명 | IP | 기능 |
|---|---|---|---|
| Control | ansible.idm.koreai.edu | 192.168.201.50 | SSH, Ansible, 검증 보고서 |
| Web | www.idm.koreai.edu | 192.168.201.10 | Apache HTTPS, PHP-FPM, 성적 조회 |
| DB | db.idm.koreai.edu | 192.168.201.20 | MariaDB TLS, sungjuk.score |

- Control → Web/DB TCP 22, Control/실습망 → Web TCP 80(리다이렉트)/443
- Web → DB TCP 3306만 허용, Control → DB 3306은 차단
- 실제 인터넷 공개 금지. 기본 CIDR 192.168.201.0/24.
- 설치 전 **웹/DB VM의 일관된 스냅샷** 생성. RHEL 9.9의 BaseOS/AppStream 설치 소스, SSH 및 sudo가 준비된 전용 신규 VM을 권장한다. 기존 서비스가 있는 장비에 바로 실행하지 않는다.
- SELinux Enforcing과 firewalld 활성 상태를 유지. 대상 IP 인터페이스가 명시적으로 지정된 zone(기본 public)에 속하고 그 zone에 ssh 서비스가 영구/런타임 허용되어야 한다.
- 다른 zone의 source binding, direct/policy/rich rule, 포워딩, 경쟁 서비스(Nginx/MySQL 등)를 별도로 점검. 실습 노드는 단일 전용 관리망을 권장한다. 본 프로젝트는 기존의 모든 방화벽 규칙을 초기화하지 않는다.

## 2. 사전 준비 및 기존 프로젝트의 안전한 전환

### 버전·경로 구성

| 구분 | 버전 / 경로 |
|---|---|
| 기존 시스템 Ansible | 2.14.18 / /usr/bin/ansible (변경하지 않음) |
| Control Node | Python 3.12 / .venv, ansible-core 2.21.x |
| Managed Nodes | RHEL 9 시스템 Python /usr/bin/python3 (3.9 이상) |
| 프로젝트 전용 Collections | ./collections/ansible_collections |
| ansible.posix | 2.2.2 (requires_ansible >=2.16.0) |
| community.mysql | 3.16.1 (requires_ansible >=2.9.10) |
| Inventory | web:www, db:db01 (그룹-호스트 중복 제거) |

제작 환경에서 Core 2.21.7과 위 Collection의 설치 및 구문 검사를 수행했다. Core 2.21의 Python 지원 범위에서 Control은 3.12~3.14, Managed는 3.9~3.14이다. RHEL system Python과 Python 모듈(SELinux, firewalld, PyMySQL)은 원격에서 그대로 사용한다. community.mysql은 현재 ansible.mysql로 이름이 변경되는 과정에 있으나 기존 역할을 보존하기 위해 3.16.1을 명시적으로 선택했다.

### 기존 프로젝트 사용자 전환 방법

기존 프로젝트(/home/nova/work/sungjuk-core221/sungjuk-ansible 또는 이전 v1 경로)를 직접 덮어쓰지 않는다. 새 디렉터리에 압축 해제하고 기존 Vault가 암호화되어 있는지 확인한 후 필요한 경우 복사한다. 이전 .venv, collections, output은 복사하지 않는다. 기존 host_vars/db.yml을 사용했다면 새 버전의 inventory/host_vars/db01.yml에 필요한 변수만 옮긴다. 실제 서버 hostname은 그대로 db.idm.koreai.edu이다.

```bash
cd ~/work
mkdir -p sungjuk-core221-v21
unzip ~/Downloads/Sungjuk_Ansible_Core221_v2_1.zip -d sungjuk-core221-v21
cd ~/work/sungjuk-core221-v21/sungjuk-ansible
```
ZIP 경로는 실제 내려받은 위치에 맞게 수정한다. 신규 프로젝트의 암호화된 Vault가 아직 없고 기존 배포와 동일 DB 암호를 유지하려는 경우만 아래 명령을 실행한다.

```bash
# 암호화 파일의 헤더만 확인
grep -q '^\$ANSIBLE_VAULT;' ~/work/sungjuk-core221/sungjuk-ansible/inventory/group_vars/all/vault.yml && \
  test ! -e inventory/group_vars/all/vault.yml && \
  install -m 0600 ~/work/sungjuk-core221/sungjuk-ansible/inventory/group_vars/all/vault.yml \
    inventory/group_vars/all/vault.yml
```
기존 Vault가 없으면 3절의 신규 생성 절차를 사용한다. 기존 DB가 정상 구축되어 있다면 동일 암호를 유지하고 DB/PKI 파일을 삭제하지 않는다. 실제 기존 경로가 v1과 다르면 복사 원본 경로를 조정한다. 기존 데이터는 스냅샷과 DB 백업을 먼저 준비한다. TLS/SSL 복구 지침은 docs/TLS_SSL_RECOVERY.md에 있다.


제어 노드:
```bash
hostnamectl
ip -br -4 addr
getenforce
sudo dnf repolist
sudo dnf install -y python3.12 python3.12-pip openssl curl unzip
/usr/bin/ansible --version  # 기존 RPM 설치 확인(있는 경우)
python3.12 --version
```

Web/DB VM 콘솔에서 각각:
```bash
hostnamectl
ip -br -4 addr
getenforce
sudo systemctl is-active sshd firewalld
sudo firewall-cmd --get-active-zones
sudo firewall-cmd --list-all-zones
sudo firewall-cmd --permanent --list-all-zones
sudo firewall-cmd --direct --get-all-rules
sudo firewall-cmd --get-policies
sudo ss -lntp
sudo dnf repolist
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```
FIPS 환경이면 사용 가능한 RSA 호스트 키 지문을 확인한다. SSH/방화벽이 비활성인 경우 VM 콘솔에서 관리자가 안전하게 준비한다. 예를 들어 실제 인터페이스가 ens160이고 public zone 사용이 적합한 경우 NetworkManager 연결 이름을 확인하여 해당 연결의 zone을 설정한다. 기존 SSH 연결을 끊지 말고 콘솔에서 새 연결 검증 후 진행한다. 기존 방화벽을 무조건 초기화하지 않는다.

제어 노드의 nova 계정에 키가 없다면:
```bash
ssh-keygen -t ed25519
ssh-copy-id nova@192.168.201.10
ssh-copy-id nova@192.168.201.20
ssh nova@192.168.201.10
ssh nova@192.168.201.20
```
첫 연결 시 콘솔에서 확인한 서버 지문과 비교하고 맞을 때만 신뢰한다. FIPS에서는 RSA 3072 이상 사용. 두 호스트 sudo 비밀번호가 같으면 -K 한 번 입력할 수 있다. 서로 다르면 안전한 별도 Vault 변수/호스트별 인증 구성이 필요하다. SSH 호스트 검증 비활성화 금지.

## 3. 프로젝트 준비 — 가상환경·Collection·Vault

### 방법 A: 부트스트랩 스크립트 (권장)

2절에서 새 디렉터리에 압축 해제 후 nova 계정으로 실행한다. PyPI 및 Galaxy 접근 또는 사전 준비된 사내 패키지 저장소가 필요하다. 스크립트는 시스템 Python, 시스템 Ansible, ~/.ansible/collections를 변경하지 않는다.

```bash
bash scripts/bootstrap.sh
source activate-env.sh
```
bootstrap은 .venv 생성, requirements-core.txt 설치, 프로젝트 전용 Collection 설치 및 환경 검사, 실제 설치 버전 output/requirements-lock.txt 기록을 수행한다. 중간에 설치 실패 시 오류를 보고하므로 비정상 상태에서 원격 배포하지 않는다. sudo로 실행하지 않는다.

### 방법 B: 수동 설치 (A 대신 선택)

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt
source activate-env.sh
ansible-galaxy collection install -r requirements.yml -p ./collections
python scripts/check_env.py
python -m pip freeze > output/requirements-lock.txt
```

requirements-core.txt는 보안 패치 업데이트를 받을 수 있도록 2.21.x 범위를 지정한다. 정확히 검증한 환경의 패키지 목록은 docs/requirements-tested.txt에서 참고할 수 있다. 설치 후 실제 버전을 output/requirements-lock.txt에 기록한다.

```text
ansible-core>=2.21,<2.22
PyYAML>=6.0,<7.0
```

requirements.yml:

```yaml
---
collections:
  - name: ansible.posix
    version: "2.2.2"
  - name: community.mysql
    version: "3.16.1"
```

ansible.cfg 핵심:

```ini
[defaults]
inventory = ./inventory/hosts.yml
roles_path = ./roles
collections_path = ./collections
collections_scan_sys_path = False
host_key_checking = True
retry_files_enabled = False
interpreter_python = auto_silent
inject_facts_as_vars = False
```

activate-env.sh는 현재 셸에 ANSIBLE_CONFIG를 프로젝트 경로로 지정하고 Collection 관련 환경변수의 재정의를 제거한다. inject_facts_as_vars=False로 설정하고 preflight 역할에서는 ansible_facts['distribution'], ansible_facts['selinux'] 등 명시적 fact를 사용하여 최신 Core의 fact 주입 변경에 대응했다. 다른 프로젝트로 전환할 때는 deactivate; unset ANSIBLE_CONFIG를 실행한다.

### 격리 및 모듈 검사

```bash
command -v ansible
ansible --version
ansible-config dump --only-changed
ansible-galaxy collection list
python scripts/check_env.py
```

기대 결과: .venv/bin/ansible, Core 2.21.x, Python 3.12, Collection 검색 경로는 프로젝트 collections 하나뿐이다. output/environment-report.json의 status가 passed여야 한다. 이 검사는 실제 Core 설정, Collection MANIFEST 버전, requires_ansible, SSH host key 검증 여부를 검사한다. 요구사항 불충족 시 배포 전 controller.yml이 중단한다.

### Vault 준비

이미 검증된 암호화 Vault를 복사했다면 신규 생성하지 않는다. 없으면 랜덤 비밀번호를 생성하고 등록한다.

```bash
openssl rand -hex 24
ansible-vault create inventory/group_vars/all/vault.yml
chmod 0600 inventory/group_vars/all/vault.yml
```
Vault 편집기에 생성한 영숫자 32~64자의 랜덤 비밀번호를 아래 변수에 등록한다. 이 문자열을 그대로 사용하지 않는다.

```yaml
vault_db_password: "여기에_생성한_48자리_hex_문자열"
```
Vault 암호는 별도 안전한 위치에 보관. 비밀번호를 명령행 -e, Git, 화면 캡처 또는 일반 로그에 남기지 않는다. 비밀 설정의 변경 diff는 금지한다.

기본 zone 설정이 실제와 다르면 inventory/host_vars/www.yml, inventory/host_vars/db01.yml에 해당 호스트의 firewall_zone을 지정한다. 프로젝트의 IP, 문서 루트, DB 계정은 기본 구성으로 검증하도록 설계했다. IP나 경로 변경 시 PHP 절대 경로, 인증서 SAN, 방화벽과 보고서 테스트를 모두 검토한다.

## 4. 사전 점검 및 한 번에 배포

v2.1은 DB TLS 파일을 /etc/pki/tls/certs 및 /etc/pki/tls/private에 배치하며, DB 초기화 디렉터리에 파일을 생성하지 않는다. 기존 mysql 시스템 테이블이 없고 v2.0의 sungjuk-tls 잔재가 있으면 안전 중단하며 자동으로 삭제하지 않는다. MariaDB가 이미 성공한 서버에서는 기존 DB를 재사용한다.

Apache Web Role은 전용 실습 VM의 stock ssl.conf를 백업하고 HTTPS IP Listener + Session Cache 전용 설정으로 교체한다. 성적 관리 VirtualHost는 00-sungjuk.conf에 유지한다. 인증서 파일이 존재하는지 검증 후 httpd -t를 실행한다. 다른 사이트가 운영 중인 호스트에는 적용하지 않는다.


아래 명령은 프로젝트 .venv를 활성화한 상태에서 실행한다. tests/test_project.py는 설치된 Collection이나 암호화 Vault를 검사 대상에 포함하지 않으며 실제 원격 실행을 대체하지 않는다.

```bash
source activate-env.sh
python scripts/check_env.py
ansible-inventory --graph --ask-vault-pass
ansible all -m ping --ask-vault-pass
bash scripts/validate.sh
ansible-playbook playbooks/controller.yml --ask-vault-pass
```

controller.yml의 로컬 검증을 통과한 후 실행한다. 초기 설치에서는 --limit 또는 --start-at-task로 단계를 건너뛰지 않는다.

```bash
ansible-playbook playbooks/site.yml --syntax-check --ask-vault-pass
ansible-playbook playbooks/preflight.yml -K --ask-vault-pass -e lab_confirm=true
ansible-playbook playbooks/site.yml -K --ask-vault-pass -e lab_confirm=true
```
전용 VM에서 실행 의도를 확인한 뒤에만 lab_confirm=true 사용. site/preflight/verify는 각각 controller.yml을 가져와 로컬 환경을 우선 검사하며 output/environment-report.json을 생성한다. 원격 작업은 환경 검사 통과 후에 진행된다. 사전 점검은 환경/권한/zone을 실패 시 중단한다. site.yml은 변경이 발생하는 실제 배포이며, 최초 미설치 호스트에 대한 --check는 지원하지 않는다. DB 장애 시 웹 배포가 중단된다. 중간 단계 중단 시 이미 적용된 변경은 자동 복구되지 않는다.

## 5. 서비스 접속 및 확인

```bash
curl --cacert output/web-ca.crt https://192.168.201.10/health.php
curl --cacert output/web-ca.crt https://192.168.201.10/
curl -I --max-time 10 http://192.168.201.10/
cat output/deployment-report.json
ansible-playbook playbooks/verify.yml --ask-vault-pass
```
예상 건강 응답(설계 예시; 실행 결과 아님):
```json
{"status":"ok","database":"ok","db_tls":true,"records":5}
```
Windows 11 브라우저: https://192.168.201.10/ 또는 DNS/hosts가 올바르면 https://www.idm.koreai.edu/. 신뢰된 공개 CA가 아니라 실습 전용 CA이므로, 별도로 안전하게 전달받은 output/web-ca.crt의 SHA-256 지문을 확인 후 Windows의 현재 사용자 신뢰 루트 인증기관에 등록(관리 정책에 따름). 개인키는 절대 전달하지 않는다. 실습 종료 후 신뢰 등록 제거. 인증서 검증 생략(-k, validate_certs=false)을 정상 운영 방법으로 사용하지 않는다.

## 6. DB 확인 (DB VM 콘솔)

```bash
sudo mariadb --protocol=socket
```
```sql
SHOW DATABASES;
USE sungjuk;
SHOW CREATE TABLE score;
SELECT student_no,name,korean,english,math,
       ROUND((korean+english+math)/3.0,2) AS average
FROM score ORDER BY student_no;
SELECT ROUND(AVG((korean+english+math)/3.0),2) AS class_average FROM score;
SHOW GRANTS FOR 'sungjuk_reader'@'192.168.201.10';
SHOW VARIABLES LIKE 'require_secure_transport';
SHOW VARIABLES LIKE 'have_ssl';
SELECT User,Host FROM mysql.user ORDER BY User,Host;
```
예상 5명, 평균 88.93점. SELECT 전용 계정이므로 앱은 조회만 지원한다. 관리자용 INSERT/UPDATE는 DB VM에서 별도 승인 후 수행하며 샘플 데이터의 학번은 재실행해도 덮어쓰지 않는다.

## 7. Hardening

- SELinux Enforcing 유지 및 httpd_can_network_connect_db 활성화. restorecon으로 표준 레이블 적용.
- MariaDB 특정 IPv4 바인딩, 3306 일반 포트/서비스 허용 제거 후 Web IP 허용과 그 외 IPv4 거부 우선순위 적용.
- Apache HTTP → HTTPS, 실습망 IP 제한 및 HTTP 보안 헤더, 디렉터리 인덱스/TRACE 비활성화.
- Web/DB 각각 독립 실습 CA와 RSA 3072 인증서(SAN IP/DNS), TLS 1.2/1.3. DB require-secure-transport=ON, PHP PDO CA/서버 신원 검증.
- Vault + no_log, 웹 문서 루트 외부 비밀 파일 root:apache 0640. DB 익명 사용자 제거, 원격 root가 있으면 실패 및 관리자 점검.
- score 최소 권한 SELECT, SQL 준비문(PREPARE), 출력 escape, 오류 상세정보 비공개, auditd 활성.
- 별도 SSH 키 인증 강제/루트 SSH 제한/OS 패치/CIS 전체 준수/실제 사용자 인증·RBAC/백업 운영/CA 교체 정책은 운영 확대 과제. 이 실습은 CIS 인증이나 완전한 프로덕션 보안을 보장하지 않는다.

## 8. 멱등성, 로그 및 장애 대응

### 신규 환경 문제 해결

| 증상 | 해결 기준 |
|---|---|
| ansible --version이 2.14.18 | source activate-env.sh 후 command -v ansible 확인 |
| Collection 검색 경로가 ~/.ansible/collections 포함 | activate-env.sh 재적용, ansible.cfg 및 ANSIBLE_COLLECTIONS_PATH 환경변수 검증 |
| Collection 모듈을 찾지 못함 | 가상환경에서 ansible-galaxy collection install -r requirements.yml -p ./collections 실행 |
| host/group 이름 중복 | db 그룹은 유지하고 inventory 호스트 별칭을 db01로 변경 |
| Python 3.9 Control Node 경고 | Python 3.12로 .venv 생성, /usr/bin/python3는 변경 금지 |
| Templating/conditional 오류 | ansible_facts 명시 참조, assert/when이 bool인지 확인 |
| Vault 오류 | 올바른 Vault 암호 입력 및 vault_db_password 이름 확인(비밀번호를 로그로 출력하지 않음) |
| Local RPC server did not start | 실행 환경에서 로컬 Unix 소켓 생성이 허용되는지 확인; 정상 RHEL 호스트에서 다시 실행 |
| CryptographyDeprecationWarning: DSA | 시험 환경에서 Core 2.21.7/cryptography 51.0.1 로딩 중 발생한 경고로 구문 검사와는 별개. Ed25519/RSA 사용, 경고 숨기기보다 지원 패치 확인 |

### 기존 시스템 Ansible로 복귀

```bash
deactivate
unset ANSIBLE_CONFIG
cd ~/work
/usr/bin/ansible --version
```
프로젝트 전용 Collection은 다른 프로젝트에서 자동으로 사용되지 않으며, 삭제할 필요가 없다. 다른 프로젝트 설정 및 환경변수는 해당 프로젝트의 활성화 절차로 다시 적용한다.

### 재실행과 서비스 진단

```bash
ansible-playbook playbooks/site.yml -K --ask-vault-pass -e lab_confirm=true
ansible-playbook playbooks/verify.yml --ask-vault-pass
python3 tests/test_project.py
```
기대: DB 5명 유지, 인증서 및 스키마 재생성 없음, 변경된 서비스만 핸들러 적용. 보고서는 갱신되며 시작 상태 기록 때문에 전체 changed=0은 목표가 아니다. 신규 인증서 파일 생성 도중 실패했거나 인증서가 만료되면 PKI 일관성을 재검토 후 스냅샷 복원 또는 관리자가 계획된 갱신을 수행한다. 자동 인증서 갱신은 미제공.

Web 로그:
```bash
sudo apachectl -t
sudo httpd -S
sudo systemctl status httpd php-fpm
sudo journalctl -u httpd -u php-fpm -n 80 --no-pager
sudo tail -50 /var/log/httpd/sungjuk_error.log
sudo getsebool httpd_can_network_connect_db
sudo ausearch -m AVC -ts recent
sudo ls -lZ /var/www/sungjuk-private
```
DB 로그:
```bash
sudo systemctl status mariadb
sudo journalctl -u mariadb -n 80 --no-pager
sudo ss -lntp
sudo firewall-cmd --zone=public --list-all
sudo mariadb -e "SHOW VARIABLES LIKE 'have_ssl';"
```
방화벽 오류 시 실제 인터페이스 zone, 소스 기반 zone, direct/policy 및 우선순위가 더 높은 기존 rich rule 확인. SELinux AVC를 해결할 때 무조건 permissive로 전환 금지.

## 9. 롤백

이 프로젝트는 전용 VM에서 설정 파일을 신규 작성하고, firewalld 기존 일반 http/https/mysql 허용을 제거하며, DB 전송 정책을 변경하고 익명 계정을 삭제한다. 기존 DB의 업무 중단 및 SSH 설정 변경 최소화를 위해 SSH 정책은 자동 수정하지 않는다. 가장 안전한 실습 초기화는 **Control/Web/DB의 사전 백업 및 VMware 스냅샷을 확인하고 일관된 시점의 Web/DB 스냅샷으로 복원**하는 것이다. DB 변경 데이터가 있다면 먼저 관리자 백업.
자동 DROP DATABASE, rm -rf, 방화벽 전역 reset, CA 키 자동 삭제를 제공하지 않는다. 구성 파일 template의 backup=true는 이미 있던 대상 파일 갱신 시 이전 버전을 남기지만 신규 파일/DB/firewalld 모두를 되돌리지는 않는다.

## 10. 산출물

- requirements-core.txt, requirements.yml, ansible.cfg: Core/Collection 격리
- activate-env.sh, scripts/bootstrap.sh, scripts/check_env.py, scripts/validate.sh: 자동 설치 및 검증
- playbooks/controller.yml: Control Node 환경 검사
- playbooks/site.yml: 1회 실행 배포
- roles/: preflight, common, db, web, verify
- inventory/: 실습 IP/변수 및 Vault 예시
- output/: 실행 후 environment-report.json, requirements-lock.txt, 공개 CA 및 deployment-report.json (실제 환경 검사와 실행 결과)
- tests/test_project.py: 오프라인 YAML, 정책, 인벤토리, OpenSSL 검증
- docs/: 상세 교육 안내/평가 자료

v2.1 제작 환경에 Python 3.12.16 및 Ansible Core 2.21.7을 실제 설치하고 기존과 동일한 Collection 2종을 프로젝트 디렉터리에 배치했다. 실제 Core/Collection 검색 경로와 manifest 버전 검증, 잘못된 경로 거부, Inventory, 테스트용 Vault, Playbook 4종 구문 검사, 모듈 5종 해석, 오프라인 테스트 8개를 통과했다. 신규 DB 경로 일치 및 Apache SSL 리스너/VirtualHost 회귀 테스트는 Jinja2 템플릿 렌더링을 포함한다.

사용자 현장 로그에서는 먼저 수정된 MariaDB TLS 구성으로 DB 생성·TLS 보안 검증·5건 초기 데이터·PHP 구문 검사가 성공했으며, Apache stock ssl.conf에서만 오류가 남았다. 이 로그는 새 ZIP 전체의 현장 성공을 증명하지 않는다. 제작 환경은 Unix 도메인 소켓 bind를 제한하고 RHEL httpd/mariadbd/PHP 바이너리도 없어 실제 배포를 실행하지 못했다. Apache httpd -t와 실제 E2E 결과는 사용자 실습망에서 확인해야 한다.

### v2.1 제작 환경 검증 요약

| 검증 항목 | 결과 |
|---|---|
| Python 3.12.16 / ansible-core 2.21.7 실설치 | 통과 |
| Collection 경로 격리 및 오염 경로 거부 | 통과 |
| 암호화 테스트 Vault / Inventory | 통과 |
| site/preflight/verify/controller 구문 검사 | 통과 |
| DB TLS 경로·권한·순서·템플릿 회귀 검사 | 통과 |
| Apache SSL 리스너·default vhost·설정 순서 회귀 검사 | 통과 |
| 오프라인 테스트 8개 및 OpenSSL CA/SAN 검증 | 통과 |
| 실제 사용자 로그: MariaDB TLS 수정 이후 DB 생성 및 보안 | 성공 관측 (이전 수동 수정본) |
| 실제 v2.1 원격 배포 · Apache · PHP/MariaDB E2E | 현장 검증 필요 |

docs/validation-report.json에는 위 결과와 제한을 구분하여 기록했다. 실제 실습 결과는 output/environment-report.json, output/deployment-report.json에서 확인한다.
