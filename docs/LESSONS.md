# 8차시 실습 운영안 — v2.1 TLS/SSL 복구 포함 (50분 × 8 = 400분)

실습 목표: Python 3.12 가상환경과 Ansible Core 2.21 환경을 격리하고 단일 Ansible 실행으로 2-Tier 애플리케이션을 안전하게 구성하고 생성된 검증 증거로 결과를 설명한다.

| 차시 | 주제 | 이론 15분 | 실습 35분 | 제출 증거 |
|---|---|---|---|---|
| 1 | 인프라 설계·스냅샷 | Control/Managed node, SSH, 포트 흐름 | IP·SELinux·firewalld·repo 확인, 지문 비교, VM 스냅샷 | IP 표·getenforce 및 zone 출력 |
| 2 | Core 2.21 환경 격리 | Python 3.12, venv, Collection, Vault | bootstrap, activate-env, requirements, config, db01 별칭, Vault 및 ping | environment-report.json, graph/ping, syntax check |
| 3 | MariaDB 자동화 | 데이터 계층·DDL·최소 권한 | TLS 경로/권한·초기화 잔재 보호, SQL과 조건부 seed 이해, site.yml 실행 | SHOW CREATE TABLE·GRANTS |
| 4 | Apache·PHP 앱 | PHP-FPM, PDO, 템플릿·handler | stock ssl.conf와 전용 Listener 구분, httpd -t, PHP/홈페이지 검증 | 웹 스크린샷·서비스 상태 |
| 5 | 네트워크 Hardening | 기본 거부·zone·rich rule | Web/DB 방화벽 정책과 부정 접속 검증 | zone 규칙·직접 DB 차단 증거 |
| 6 | TLS·SELinux·비밀 | CA/SAN·TLS, MAC, 최소 권한 | openssl verify·curl --cacert, restorecon, getsebool, 권한 확인 | CA 지문, TLS 및 SELinux 결과 |
| 7 | 종단 간 검증 | 정상/부정 테스트, 재실행·멱등성 | validate.sh, 독립 verify.yml, 재실행, 샘플 행 유지, 보고서 비교 | environment-report.json·deployment-report.json·recap |
| 8 | 장애 대응·평가 | 서비스 로그·변경관리·복구 | 승인 하에 PHP-FPM 일시 중지 후 /health.php 실패, 서비스 재시작 후 검증, 결과 발표 | 장애 원인/복구 로그·최종 보고서 |

## 학생 실습 과제

1. /usr/bin/ansible과 .venv/bin/ansible의 버전, Python 경로, Collection 검색 경로 차이를 비교한다. 그룹 db, 호스트 별칭 db01의 차이 및 task/handler 실행 순서를 설명한다.
2. score 데이터 5명의 평균을 확인한다. S001을 검색하면 S002가 출력되지 않는지 검사한다.
3. DB 호스트의 SHOW GRANTS로 앱 계정이 score 테이블 SELECT만 보유하는지 확인한다.
4. Control Node에서 3306 접속이 안 되는 이유와 Web→DB가 통과하는 이유를 설명한다.
5. 웹 CA의 파일 지문을 확인하고 인증서 검증을 생략하지 않고 접근한다.
6. php-fpm 장애 복구 실습은 반드시 전용 VM에서 교수자 승인 후 시행한다. sudo systemctl stop php-fpm → curl --cacert output/web-ca.crt https://192.168.201.10/health.php → sudo systemctl start php-fpm → verify.yml 순서. Apache가 503/502 중 어떤 오류를 반환하는지 관찰한다. 실습 후 정상 상태를 확인한다.
7. 재배포 후 score 샘플이 중복되거나 변경되었는지 확인한다. 테스트 결과와 주의사항을 보고한다.

## v2.1 추가 실습

- 3차시: TLS 파일 복사 경로와 restorecon, MariaDB 설정 템플릿의 경로가 일치하는지 확인. 전용 VM의 이전 실패 사례에 대해 복구 가이드의 조건을 검토한다. 실제 운영 데이터의 삭제나 재초기화는 금지한다.
- 4차시: stock ssl.conf의 localhost.crt 참조 원인, 전용 Listen과 VirtualHost의 역할을 설명한다. httpd -t와 httpd -S로 검증한다.
- 7차시: 오프라인 회귀 테스트 8개, verify.yml 성공 여부, 재실행 후 score 데이터 무결성을 제출한다.

## 교수자 평가 (100점)

- 환경, 접근 및 사전 점검 15점: VM IP/SSH/SELinux/zone 검증 및 fingerprint 확인
- Ansible 설계 및 비밀 관리 15점: venv/Collection 격리, 인벤토리/role/handler/Vault 적용
- DB 20점: sungjuk.score 생성·점수 범위·샘플 5건·SELECT 계정
- Web 15점: PHP-FPM, HTTPS, 홈페이지/검색 및 health 상태
- Hardening 20점: 특정 DB bind/IP 차단, TLS 검증, SELinux 유지, 비밀 권한
- E2E/재실행/복구 15점: 보고서, 중복 방지, 장애 및 복구 증거

### 정답과 예상 결과 (실제 실행 결과 아님)

- 실행 순서: controller → preflight → common → db → web → verify.
- 환경 검증: Python 3.12, Core 2.21.x, ansible.posix 2.2.2, community.mysql 3.16.1, project collections 한 경로, scan_sys_path=false, inject_facts_as_vars=false.
- score 5건, 학생별 평균 약 S001 91.67, S002 86.67, S003 82.33, S004 96.33, S005 87.67; 전체 평균 88.93.
- DB TLS 활성: have_ssl=YES, require_secure_transport=ON. Control의 3306 연결 실패, web에서 health.php 성공.
- Ansible Vault 암호값/DB 비밀번호는 제출물에 포함하지 않는다.
- 검증 보고서 status: passed, db_tls: true, record_count ≥ 5, direct_db_from_control: blocked.
- 재실행은 보고서 상태 갱신으로 changed가 존재할 수 있으며, 변경이 없을 경우 패키지/서비스 설정과 DB 샘플 행은 수렴해야 한다.
