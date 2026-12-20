# v2.1.0 TLS/SSL 장애 수정 및 기존 실습 복구

## 1. 현장 로그의 확인된 사실과 구현 변경

2026-12-20 사용자 실습 로그에서 Control Node의 Python 3.12/Core 2.21, Vault, SSH, RHEL 9.9, SELinux, firewalld 사전 검증이 성공했다. 초기 DB 서비스 실패 후, TLS 저장 위치를 표준 PKI 경로로 수정하고 다시 실행한 사용자 로그에서 MariaDB 서비스 시작, sungjuk DB/score 테이블, 가명 데이터 5건, SELECT 계정, 원격 root 거부 및 TLS 검증이 모두 성공했다. Apache 패키지/앱 배포와 PHP 구문 검사까지 통과했으나, stock ssl.conf가 없는 localhost.crt를 참조하여 httpd -t에서 실패했다.

아래 수정본은 현장 장애 원인과 후속 수정 사항을 통합한 신규 패키지다. 사용자 로그는 DB 수정의 현장 성공 증거이며, 새 ZIP의 전체 배포 성공을 의미하지 않는다. Apache 수정은 제작 환경의 실제 RHEL httpd 실행으로 검증되지 않았으므로 현장에서 다시 확인한다.

| 오류 | 수정 |
|---|---|
| 초기 MariaDB 데이터 디렉터리에 TLS 디렉터리 생성 | 인증서와 키를 /etc/pki/tls 아래에 배치, DB 데이터 디렉터리와 분리 |
| restorecon 경로와 복사 경로 불일치 | db role defaults에서 하나의 경로 정의, copy/stat/restorecon/template에서 공통 사용 |
| 기본 ssl.conf의 localhost.crt 미존재 | stock ssl.conf를 백업하고 실습 IP HTTPS 리스너 설정으로 교체 |
| Apache 설정 검사 전 파일 누락 | 웹 인증서/개인키의 regular file 및 non-empty 조건 확인 후 httpd -t |
| 기존 미초기화 DB에 legacy TLS 잔재 | 자동 삭제/이동 없이 안전 중단, 아래 관리자 조건부 복구 절차 사용 |

## 2. 표준 MariaDB TLS 배치

| 파일 | 경로 | 소유권 및 모드 |
|---|---|---|
| CA 공개 인증서 | /etc/pki/tls/certs/sungjuk-db-ca.crt | root:root 0644 |
| DB 서버 인증서 | /etc/pki/tls/certs/sungjuk-db.crt | root:root 0644 |
| DB 서버 개인키 | /etc/pki/tls/private/sungjuk-db.key | root:mysql 0640 |
| 원본 CA 및 서버 키 | /root/sungjuk-pki/ | root 전용 0700 디렉터리 |
| DB 데이터 | /var/lib/mysql/ | MariaDB 패키지/서비스 관리 |

roles/db/defaults/main.yml에 세 경로를 지정하여 copy, stat, restorecon, OpenSSL verify, 99-sungjuk.cnf에서 동일하게 사용한다. 실제 TLS 키는 공개하지 않는다. CA 개인키는 DB 서버 외부로 배포하지 않는다.

최종 DB 설정 예상(192.168.201.20):

```ini
[mariadb]
bind-address=192.168.201.20
port=3306
local-infile=0
ssl-ca=/etc/pki/tls/certs/sungjuk-db-ca.crt
ssl-cert=/etc/pki/tls/certs/sungjuk-db.crt
ssl-key=/etc/pki/tls/private/sungjuk-db.key
require-secure-transport=ON
tls-version=TLSv1.2,TLSv1.3
```

## 3. 이미 MariaDB가 성공한 실습 환경: 안전하게 재배포

현재 사용자처럼 db01 서비스 및 score 데이터가 정상 생성되었다면, 데이터 디렉터리 이동/초기화/삭제를 수행하지 않는다. 기존 VM 스냅샷 및 DB 백업을 확보하고, 새 v2.1 ZIP을 기존 소스에 덮어쓰지 말고 별도 디렉터리에서 시작한다. 기존 암호화 Vault를 복사하여 동일 DB 계정 암호를 사용한다. 기존 서버의 /root/sungjuk-pki 및 /root/sungjuk-web-pki는 그대로 두어 CA와 서버 키를 재사용한다.

Control Node에서 2~4절(README)의 bootstrap, Vault 복사, preflight, site 명령을 진행한다. site.yml은 score 샘플 학번이 존재하면 삽입을 건너뛰고 테이블과 서비스를 유지하며, 설정 변경 시에만 해당 핸들러를 호출한다. 이 방식은 수렴을 의도하지만 실제 전체 멱등성은 재실행으로 검증해야 한다.

DB 콘솔에서 현재 상태와 백업 필요 여부를 확인:

```bash
sudo systemctl status mariadb --no-pager
sudo mariadb --protocol=socket -e "SELECT COUNT(*) AS records FROM sungjuk.score;"
sudo mariadb --protocol=socket -e "SHOW VARIABLES WHERE Variable_name IN ('ssl_ca','ssl_cert','ssl_key','have_ssl','require_secure_transport');"
```

기존 초기 데이터의 예상 행 수는 5. 이미 정상 학사 데이터를 추가한 경우 추가 데이터는 삭제하지 않는다.

## 4. 아직 MariaDB가 초기화되지 않은 실패 환경만: legacy TLS 복구

먼저 DB VM 콘솔에서 확인한다.

```bash
sudo systemctl status mariadb --no-pager -l
sudo journalctl -u mariadb -n 80 --no-pager
sudo ls -laZ /var/lib/mysql
sudo find /var/lib/mysql -mindepth 1 -maxdepth 1 -printf '%f\n'
```

MariaDB 서비스가 시작되지 않았고 journal에서 데이터 디렉터리가 비어 있지 않아 초기화가 중단되었음을 확인했으며, /var/lib/mysql에 시스템 테이블(mysql) 및 그 외 실제 데이터 없이 sungjuk-tls 디렉터리만 남아 있을 때만 다음을 사용한다. 명령은 조건이 하나라도 다르면 중단한다. 폴더의 원본을 /root/sungjuk-pki의 안전한 별도 백업 디렉터리로 이동하며 DB 데이터나 인증서를 삭제하지 않는다.

```bash
sudo bash -eu <<'SH'
if systemctl is-active --quiet mariadb; then
  echo "MariaDB is running; ABORT." >&2
  exit 1
fi
test ! -e /var/lib/mysql/mysql
test ! -L /var/lib/mysql/mysql
test -d /var/lib/mysql/sungjuk-tls
test ! -L /var/lib/mysql/sungjuk-tls
test "$(find /var/lib/mysql -mindepth 1 -maxdepth 1 -printf '%f\n')" = "sungjuk-tls"
test -d /root/sungjuk-pki
backup="$(mktemp -d /root/sungjuk-pki/legacy-tls.XXXXXXXX)"
chmod 0700 "$backup"
mv -- /var/lib/mysql/sungjuk-tls "$backup/"
echo "Legacy TLS backup: $backup"
SH
```

조건을 충족하지 않으면 수동 이동/삭제로 우회하지 말고 DB 관리자에게 확인한다. 초기화된 서버에 이전 TLS 디렉터리가 남아 있어도 v2.1은 삭제하지 않고 표준 경로를 사용한다. 재배포 이후 실제 연결 및 DB 데이터 유지 상태를 확인한 뒤 관리자 보존 정책에 따라 잔재를 처리한다.

## 5. Apache SSL 기본 설정 충돌 제거

RHEL mod_ssl 패키지의 stock /etc/httpd/conf.d/ssl.conf에는 localhost.crt를 사용하는 기본 SSL VirtualHost가 존재할 수 있다. 신규 서버에서 해당 파일이 생성되지 않았다면 httpd -t가 다른 vhost까지 검사하면서 실패한다.

전용 실습 서버인 이 프로젝트는 기존 ssl.conf를 template backup=true로 보존하며, 새 ssl.conf는 HTTPS Listener와 Session Cache만 담당한다. 실제 SSL VirtualHost와 프로젝트 인증서는 00-sungjuk.conf가 관리한다. 이 설계는 다른 웹사이트도 서비스하는 Apache 서버를 대상으로 하지 않는다.

```apache
# /etc/httpd/conf.d/ssl.conf (v2.1 생성 예시)
Listen 192.168.201.10:443 https
SSLSessionCache shmcb:/run/httpd/sslcache(512000)
SSLSessionCacheTimeout 300
```

```apache
# /etc/httpd/conf.d/00-sungjuk.conf (핵심 발췌)
<VirtualHost 192.168.201.10:443>
    ServerName www.idm.koreai.edu
    SSLEngine on
    SSLProtocol -all +TLSv1.2 +TLSv1.3
    SSLCertificateFile /etc/pki/tls/certs/sungjuk-web.crt
    SSLCertificateKeyFile /etc/pki/tls/private/sungjuk-web.key
</VirtualHost>
```

실행 순서: 인증서 생성 → 배포 → SSL VirtualHost → 전용 SSL listener → 인증서 존재 검사 → httpd -t → firewalld → 서비스 시작. Listen 443을 별도로 중복 등록하지 않는다. 가상 호스트는 실제 IP 전용이며, 기본 ssl.conf를 삭제하는 대신 필요한 공통 Listen을 관리한다.

WEB VM에서 점검:

```bash
sudo httpd -t
sudo httpd -S
sudo cat /etc/httpd/conf.d/ssl.conf
sudo grep -nE 'SSLCertificateFile|SSLCertificateKeyFile' /etc/httpd/conf.d/00-sungjuk.conf
sudo systemctl status httpd php-fpm --no-pager
sudo ss -lntp | grep -E ':80 |:443 '
sudo journalctl -u httpd -u php-fpm -n 80 --no-pager
```

기대 상태: Syntax OK, 192.168.201.10:443 리스너, httpd/php-fpm active. 오류 발생 시 추가 개별 .conf 또는 443 중복, SELinux AVC, 인증서 경로, 기존 포트 충돌을 확인한다. SSL 검증 우회나 SELinux 비활성화는 정상 해결 방법이 아니다.

## 6. 최종 검증 및 판정

Control Node:

```bash
source activate-env.sh
ansible-playbook playbooks/verify.yml --ask-vault-pass
curl --cacert output/web-ca.crt https://192.168.201.10/health.php
cat output/environment-report.json
cat output/deployment-report.json
```

예상 상태: HTTPS 200, db_tls=true, records>=5, 직접 Control→DB 3306 차단, 민감 설정 URL 403/404. deployment-report.json은 검증 성공 시에만 passed이며 project_version=2.1.0으로 기록된다. 이전 배포 보고서나 제작 시점의 docs/validation-report.json과 혼동하지 않는다.

## 7. 경고와 실습 평가

DSA CryptographyDeprecationWarning 및 community.mysql 내부 to_native DeprecationWarning은 현재 핵심 배포 장애와 별개이며 숨기지 않는다. v2.1은 mysql_user의 column_case_sensitive를 명시하여 향후 기본값 변경 경고를 예방한다. 다른 부작용을 피하기 위해 Core 및 Collection 버전은 기존 2.21.x, 2.2.2, 3.16.1을 유지했다.

학생 제출 증거: 수정 전후 TLS 경로, MariaDB TLS/score 확인, httpd -t 및 httpd -S, verify 보고서, 최소 한 번의 재실행 결과, 비밀 없는 장애 및 복구 기록.
