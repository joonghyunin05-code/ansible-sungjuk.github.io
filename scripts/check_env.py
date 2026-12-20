#!/usr/bin/env python3
"""로컬 실행 환경·Collection 버전·격리 상태를 확인하고 비밀 없는 JSON 보고서를 기록."""
import importlib.metadata
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "output" / "environment-report.json"
errors = []
report = {
    "schema_version": 1,
    "project_version": (ROOT / "VERSION").read_text().strip(),
    "checked_at": datetime.now(timezone.utc).isoformat(),
    "python": sys.version.split()[0],
    "python_executable": sys.executable,
    "venv": str(Path(sys.prefix).resolve()),
    "expected_core": "2.21.x",
    "collections": {},
}

def require(ok, message):
    if not ok:
        errors.append(message)

require(sys.version_info[:2] == (3, 12), "Python 3.12 필요")
require(Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(), "프로젝트 .venv 활성화 필요")
try:
    from ansible import constants as C
    from packaging.version import Version
    from packaging.specifiers import SpecifierSet
    import yaml
    version = importlib.metadata.version("ansible-core")
    report["ansible_core"] = version
    require(Version(version).release[:2] == (2, 21), "Ansible Core 2.21.x 필요")
    cfg = Path(C.CONFIG_FILE).resolve() if C.CONFIG_FILE else None
    paths = [str(Path(p).resolve()) for p in C.COLLECTIONS_PATHS]
    report.update(config_file=str(cfg), collection_paths=paths,
                  scan_sys_path=C.COLLECTIONS_SCAN_SYS_PATH,
                  inject_facts_as_vars=C.INJECT_FACTS_AS_VARS,
                  host_key_checking=C.HOST_KEY_CHECKING)
    require(cfg == ROOT / "ansible.cfg", "프로젝트 ansible.cfg를 사용해야 합니다.")
    require(paths == [str((ROOT / "collections").resolve())], "Collection 검색 경로가 격리되지 않았습니다.")
    require(C.COLLECTIONS_SCAN_SYS_PATH is False, "collections_scan_sys_path=False 필요")
    require(C.INJECT_FACTS_AS_VARS is False, "inject_facts_as_vars=False 필요")
    require(C.HOST_KEY_CHECKING is True, "host_key_checking=True 필요")
    for item in yaml.safe_load((ROOT / "requirements.yml").read_text())["collections"]:
        name, expected = item["name"], item["version"]
        p = ROOT / "collections" / "ansible_collections" / Path(*name.split("."))
        try:
            data = json.loads((p / "MANIFEST.json").read_text())
            installed = data["collection_info"]["version"]
            runtime = yaml.safe_load((p / "meta/runtime.yml").read_text()) or {}
            requirement = runtime.get("requires_ansible")
            report["collections"][name] = {"expected": expected, "installed": installed,
                                             "requires_ansible": requirement, "path": str(p)}
            require(installed == expected, f"{name} 버전이 {expected}와 다름")
            if requirement:
                require(Version(version) in SpecifierSet(requirement),
                        f"{name} requires_ansible={requirement} 불충족")
        except (OSError, ValueError, KeyError, TypeError) as e:
            errors.append(f"{name} 로컬 Collection 확인 실패: {type(e).__name__}")
except (ImportError, OSError, ValueError, AttributeError, KeyError) as e:
    errors.append(f"Core 또는 설정 확인 실패: {type(e).__name__}: {e}")

report["status"] = "failed" if errors else "passed"
report["errors"] = errors
REPORT.parent.mkdir(parents=True, exist_ok=True)
tmp = REPORT.with_suffix(".tmp")
tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
tmp.chmod(0o600)
tmp.replace(REPORT)
print(json.dumps(report, ensure_ascii=False, indent=2))
raise SystemExit(1 if errors else 0)
