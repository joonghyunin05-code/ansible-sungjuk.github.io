#!/usr/bin/env python3
"""오프라인 구조/정책 테스트. 실제 Ansible 원격 실행을 대신하지 않는다."""
from pathlib import Path
import configparser
import json
import re
import subprocess
import tempfile
import unittest
import yaml
from jinja2 import Environment, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]

class ProjectTests(unittest.TestCase):
    def test_yaml(self):
        paths = [ROOT / "requirements.yml"]
        for directory in ("inventory", "playbooks", "roles"):
            paths.extend((ROOT / directory).rglob("*.yml"))
        for p in paths:
            # 실제 Vault는 암호화된 텍스트이며 읽지 않는다.
            if p.name == "vault.yml" or p.read_bytes().startswith(b"$ANSIBLE_VAULT;"):
                continue
            with self.subTest(p=p):
                yaml.safe_load(p.read_text())

    def test_inventory_and_roles(self):
        inv = yaml.safe_load((ROOT/"inventory/hosts.yml").read_text())
        self.assertEqual(inv["all"]["children"]["web"]["hosts"]["www"]["ansible_host"], "192.168.201.10")
        self.assertEqual(inv["all"]["children"]["db"]["hosts"]["db01"]["ansible_host"], "192.168.201.20")
        plays = yaml.safe_load((ROOT/"playbooks/site.yml").read_text())
        roles = [role for play in plays for role in play.get("roles", [])]
        self.assertEqual(roles, ["preflight", "common", "db", "web", "verify"])
        for role in roles:
            self.assertTrue((ROOT/"roles"/role/"tasks/main.yml").is_file())

    def test_security_contracts(self):
        db = (ROOT/"roles/db/tasks/main.yml").read_text()
        cnf = (ROOT/"roles/db/templates/sungjuk.cnf.j2").read_text()
        php = (ROOT/"roles/web/files/db.php").read_text()
        web = (ROOT/"roles/web/tasks/main.yml").read_text()
        index = (ROOT/"roles/web/files/index.php").read_text()
        self.assertIn("sungjuk.score:SELECT", db)
        self.assertIn("CHECK(korean BETWEEN 0 AND 100)", db)
        self.assertIn('source address="{{ web_ip }}/32"', db)
        self.assertIn('priority="-100" port port="3306"', db)
        self.assertIn("require-secure-transport=ON", cnf)
        self.assertIn("PDO::MYSQL_ATTR_SSL_VERIFY_SERVER_CERT => true", php)
        self.assertIn("SHOW SESSION STATUS LIKE 'Ssl_cipher'", php)
        self.assertIn("httpd_can_network_connect_db", web)
        self.assertIn("no_log: true", web)
        self.assertIn("htmlspecialchars", index)
        self.assertIn("$db->prepare", index)
        self.assertIn("inventory/group_vars/all/vault.yml", (ROOT/".gitignore").read_text())
        self.assertIn("vault_db_password", (ROOT/"inventory/group_vars/all/vault.example.yml").read_text())

    def test_core_and_isolation(self):
        cfg = configparser.ConfigParser()
        cfg.read(ROOT / "ansible.cfg")
        d = cfg["defaults"]
        self.assertEqual(d["collections_path"], "./collections")
        self.assertFalse(d.getboolean("collections_scan_sys_path"))
        self.assertFalse(d.getboolean("inject_facts_as_vars"))
        self.assertTrue(d.getboolean("host_key_checking"))
        self.assertEqual(yaml.safe_load((ROOT / "requirements.yml").read_text())["collections"],
                         [{"name": "ansible.posix", "version": "2.2.2"},
                          {"name": "community.mysql", "version": "3.16.1"}])
        self.assertIn("ansible-core>=2.21,<2.22", (ROOT/"requirements-core.txt").read_text())
        preflight = (ROOT/"roles/preflight/tasks/main.yml").read_text()
        self.assertIn("ansible_facts['distribution']", preflight)
        self.assertIn("ansible_facts['selinux']", preflight)
        self.assertNotIn("ansible_distribution", preflight)

    def test_controller_guard(self):
        for name in ("site", "preflight", "verify"):
            doc = yaml.safe_load((ROOT/"playbooks"/f"{name}.yml").read_text())
            self.assertTrue(any(p.get("ansible.builtin.import_playbook") == "controller.yml" for p in doc))
        self.assertTrue((ROOT/"scripts/check_env.py").is_file())
        for filename in ["activate-env.sh", "scripts/bootstrap.sh", "scripts/validate.sh"]:
            with self.subTest(filename=filename):
                subprocess.run(["bash", "-n", str(ROOT/filename)], check=True)

    def test_db_tls_paths_regression(self):
        defaults = yaml.safe_load((ROOT/"roles/db/defaults/main.yml").read_text())
        self.assertEqual(defaults, {
            "db_tls_ca_file": "/etc/pki/tls/certs/sungjuk-db-ca.crt",
            "db_tls_cert_file": "/etc/pki/tls/certs/sungjuk-db.crt",
            "db_tls_key_file": "/etc/pki/tls/private/sungjuk-db.key",
        })
        env = Environment(undefined=StrictUndefined)
        db_tasks = yaml.safe_load((ROOT/"roles/db/tasks/main.yml").read_text())
        files = next(t for t in db_tasks if t["name"].startswith("MariaDB TLS 인증서 설치"))
        self.assertEqual([env.from_string(item["dest"]).render(**defaults) for item in files["loop"]],
                         list(defaults.values()))
        self.assertEqual([(item["group"],item["mode"]) for item in files["loop"]],
                         [("root","0644"),("root","0644"),("mysql","0640")])
        restore = next(t for t in db_tasks if t["name"] == "MariaDB TLS 파일 SELinux 레이블 복구")
        argv = restore["ansible.builtin.command"]["argv"]
        self.assertEqual([env.from_string(v).render(**defaults) for v in argv[2:]], list(defaults.values()))
        stat = next(t for t in db_tasks if t["name"].startswith("배포된 DB TLS 파일"))
        self.assertEqual([env.from_string(v).render(**defaults) for v in stat["loop"]], list(defaults.values()))
        config = env.from_string((ROOT/"roles/db/templates/sungjuk.cnf.j2").read_text()).render(db_ip="192.168.201.20", **defaults)
        for key, var in [("ssl-ca", "db_tls_ca_file"),("ssl-cert","db_tls_cert_file"),("ssl-key","db_tls_key_file")]:
            self.assertIn(f"{key}={defaults[var]}", config)
        self.assertNotIn("/var/lib/mysql/", config)
        self.assertIn("require-secure-transport=ON", config)
        names = [t["name"] for t in db_tasks]
        self.assertLess(names.index("미초기화 DB에 남은 TLS 디렉터리 보호 (자동 삭제하지 않음)"), names.index(files["name"]))
        self.assertLess(names.index("TLS 파일 누락 또는 경로 불일치 사전 차단"), names.index(restore["name"]))
        self.assertLess(names.index(restore["name"]), names.index("MariaDB 서비스 시작"))
        # Legacy directory is inspected only, never written, moved, or removed by the role.
        legacy = [t for t in db_tasks if "/var/lib/mysql/sungjuk-tls" in str(t)]
        self.assertEqual(len(legacy), 2)
        self.assertIn("ansible.builtin.stat", legacy[0])
        self.assertIn("ansible.builtin.assert", legacy[1])

    def test_apache_stock_ssl_regression(self):
        env = Environment(undefined=StrictUndefined)
        listener = env.from_string((ROOT/"roles/web/templates/ssl-listener.conf.j2").read_text()).render(web_ip="192.168.201.10")
        vhost = env.from_string((ROOT/"roles/web/templates/apache.conf.j2").read_text()).render(
            web_ip="192.168.201.10", web_name="www.idm.koreai.edu",
            public_dir="/var/www/sungjuk/public", private_dir="/var/www/sungjuk-private",
            lab_cidr="192.168.201.0/24")
        self.assertEqual([line for line in listener.splitlines() if line.startswith("Listen ")],
                         ["Listen 192.168.201.10:443 https"])
        self.assertNotIn("<VirtualHost", listener)
        self.assertNotIn("localhost.crt", listener + vhost)
        self.assertIn("<VirtualHost 192.168.201.10:443>", vhost)
        self.assertIn("SSLCertificateFile /etc/pki/tls/certs/sungjuk-web.crt", vhost)
        self.assertIn("SSLCertificateKeyFile /etc/pki/tls/private/sungjuk-web.key", vhost)
        self.assertIn("SSLProtocol -all +TLSv1.2 +TLSv1.3", vhost)
        tasks = yaml.safe_load((ROOT/"roles/web/tasks/main.yml").read_text())
        names = [t["name"] for t in tasks]
        stock = next(t for t in tasks if t["name"].startswith("기본 SSL 설정을"))
        self.assertEqual(stock["ansible.builtin.template"]["src"], "ssl-listener.conf.j2")
        self.assertEqual(stock["ansible.builtin.template"]["dest"], "/etc/httpd/conf.d/ssl.conf")
        self.assertTrue(stock["ansible.builtin.template"]["backup"])
        self.assertLess(names.index(stock["name"]), names.index("Apache 설정 검사"))
        self.assertLess(names.index("Apache 설정 검사 전 인증서 파일 누락 방지"), names.index("Apache 설정 검사"))
        self.assertLess(names.index("Apache 설정 검사"), names.index("PHP-FPM 및 Apache 시작"))

    def test_certificates(self):
        # 실제 OpenSSL 명령으로 동일한 CA/서버 인증서 확장 검증.
        for role, ip, dns, template in [
            ("db", "192.168.201.20", "db.idm.koreai.edu", "server.ext.j2"),
            ("web", "192.168.201.10", "www.idm.koreai.edu", "web.ext.j2")
        ]:
            with self.subTest(role=role), tempfile.TemporaryDirectory() as directory:
                d = Path(directory)
                ext = (ROOT/"roles"/role/"templates"/template).read_text()
                ext = re.sub(r"\{\{\s*(db|web)_ip\s*\}\}", ip, ext)
                ext = re.sub(r"\{\{\s*(db|web)_name\s*\}\}", dns, ext)
                (d/"server.ext").write_text(ext)
                def run(*args, expected=0):
                    p = subprocess.run(["openssl", *args], cwd=d, capture_output=True, text=True)
                    self.assertEqual(p.returncode, expected, p.stderr)
                run("req","-x509","-newkey","rsa:3072","-nodes","-sha256","-days","365","-subj","/CN=Lab Test CA","-addext","basicConstraints=critical,CA:TRUE","-addext","keyUsage=critical,keyCertSign,cRLSign","-keyout","ca.key","-out","ca.crt")
                run("req","-new","-newkey","rsa:3072","-nodes","-subj","/CN="+dns,"-keyout","server.key","-out","server.csr")
                run("x509","-req","-in","server.csr","-CA","ca.crt","-CAkey","ca.key","-CAcreateserial","-days","365","-sha256","-extfile","server.ext","-out","server.crt")
                run("verify","-CAfile","ca.crt","-verify_ip",ip,"server.crt")
                run("verify","-CAfile","ca.crt","-verify_hostname",dns,"server.crt")
                rejected = subprocess.run(["openssl","verify","-CAfile","ca.crt","-verify_ip","192.168.201.99","server.crt"], cwd=d, capture_output=True)
                self.assertNotEqual(rejected.returncode,0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
