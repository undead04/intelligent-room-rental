"""Script tự động build & deploy Homigo (backend + ai-agent) lên Azure Container Apps.

Cách dùng:
    # 1. Kiểm tra bundle sạch (không cần đăng nhập Azure):
    python deploy/azure/deploy_aca.py --dry-run

    # 2. Đăng nhập Azure CLI và chạy deploy thật:
    az login
    $env:HOMIGO_DATABASE_URL = "postgresql+psycopg2://..."
    python deploy/azure/deploy_aca.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_DIR = Path(__file__).resolve().parent

DEFAULT_FRONTEND_ORIGINS = (
    "https://homigo-frontend-iota.vercel.app,"
    "https://homigo-frontend-tran-van-ans-projects.vercel.app"
)
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

EXCLUDED_DIRS = {
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "tests",
    "eval",
    "eval_results",
    "traces",
    ".git",
    "node_modules",
}
EXCLUDED_EXTS = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3"}
EXCLUDED_FILES = {".env", ".env.local", ".env.production", ".env.development"}
DEPLOY_FILES = ("Dockerfile", "nginx.conf", "start.sh", ".dockerignore")


def find_az_cli() -> str:
    """Tìm đường dẫn thực thi Azure CLI (ưu tiên PATH, fallback đường dẫn cài đặt Windows)."""
    found = shutil.which("az") or shutil.which("az.cmd")
    if found:
        return found
    candidates = [
        Path(r"C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"),
        Path(r"C:\Program Files (x86)\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"),
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    raise FileNotFoundError(
        "Không tìm thấy Azure CLI (`az`). Vui lòng cài đặt: winget install Microsoft.AzureCLI"
    )


def _ignore_factory(source_root: Path):
    def _ignore(dirpath: str, names: list[str]) -> set[str]:
        ignored: set[str] = set()
        current = Path(dirpath)
        for name in names:
            full = current / name
            if name in EXCLUDED_DIRS and full.is_dir():
                ignored.add(name)
                continue
            if name in EXCLUDED_FILES or (name.startswith(".env.") and name != ".env.example"):
                ignored.add(name)
                continue
            if full.is_file() and full.suffix.lower() in EXCLUDED_EXTS:
                ignored.add(name)
                continue
            rel = full.relative_to(source_root).as_posix()
            if rel in {"backend/data", "ai-agent/data"}:
                ignored.add(name)
        return ignored

    return _ignore


def build_staging_bundle(staging_dir: Path) -> list[str]:
    """Đóng gói bản sao sạch chỉ gồm deploy configs + backend + ai-agent (0 secret)."""
    for filename in DEPLOY_FILES:
        src = DEPLOY_DIR / filename
        dst = staging_dir / filename
        data = src.read_bytes()
        if filename == "start.sh":
            data = data.replace(b"\r\n", b"\n")
        dst.write_bytes(data)

    for service_dir in ("backend", "ai-agent"):
        src = REPO_ROOT / service_dir
        dst = staging_dir / service_dir
        shutil.copytree(src, dst, ignore=_ignore_factory(REPO_ROOT))

    return [p.relative_to(staging_dir).as_posix() for p in staging_dir.rglob("*") if p.is_file()]


def run_az(az: str, args: list[str], *, capture: bool = False, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Chạy Azure CLI với shell=False để bảo toàn nguyên vẹn dấu ngoặc kép JSON và mật khẩu."""
    cmd = [az, *args]
    res = subprocess.run(
        cmd,
        shell=False,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
        check=False,
    )
    if check and res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        raise RuntimeError(f"Lệnh az {' '.join(args[:4])} thất bại (code={res.returncode}): {err}")
    return res


def ensure_providers(az: str, providers: list[str]) -> None:
    """Đăng ký các Resource Provider cần thiết trên subscription nếu chưa Registered."""
    for provider in providers:
        res = run_az(az, ["provider", "show", "-n", provider, "--query", "registrationState", "-o", "tsv"], capture=True, check=False)
        state = (res.stdout or "").strip()
        if state != "Registered":
            print(f"[PROVIDER] Đang đăng ký {provider} (trạng thái hiện tại: {state or 'unknown'})...", flush=True)
            run_az(az, ["provider", "register", "--namespace", provider, "--wait"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy Homigo backend + ai-agent lên Azure Container Apps.")
    parser.add_argument("--resource-group", default="homigo-rg")
    # Không dùng eastasia (Hong Kong) vì Google Gemini API chặn geo-location gây lỗi 400 FAILED_PRECONDITION.
    parser.add_argument("--location", default="malaysiawest")
    parser.add_argument("--env-name", default="homigo-env")
    parser.add_argument("--app-name", default="homigo-api")
    parser.add_argument("--acr-name", default="", help="Tên ACR duy nhất toàn cầu (chữ thường, không gạch nối).")
    parser.add_argument("--cpu", default="2.0")
    parser.add_argument("--memory", default="4.0Gi")
    parser.add_argument("--min-replicas", type=int, default=0)
    parser.add_argument("--max-replicas", type=int, default=2)
    parser.add_argument("--frontend-origins", default=DEFAULT_FRONTEND_ORIGINS)
    parser.add_argument("--skip-build", action="store_true", help="Bỏ qua az acr build (dùng image đã push sẵn lên ACR).")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra staging bundle, không gọi Azure.")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="homigo-aca-stage-") as tmp:
        staging_dir = Path(tmp)
        staged_files = build_staging_bundle(staging_dir)
        forbidden = [
            f for f in staged_files
            if Path(f).name in EXCLUDED_FILES or Path(f).suffix.lower() in EXCLUDED_EXTS
        ]
        if forbidden:
            print(f"[ERROR] Phát hiện file nhạy cảm trong staging bundle: {forbidden}", file=sys.stderr)
            return 1
        print(f"[STAGE] Đã đóng gói sạch {len(staged_files)} file (0 secret, 0 local DB).", flush=True)
        if args.dry_run:
            return 0

        az = find_az_cli()
        acct_res = run_az(az, ["account", "show", "-o", "json"], capture=True, check=False)
        if acct_res.returncode != 0:
            print("[ERROR] Chưa đăng nhập Azure CLI. Hãy chạy: az login", file=sys.stderr)
            return 1
        account = json.loads(acct_res.stdout)
        sub_id = account["id"]
        print(f"[AZURE] Subscription: {account.get('name')} ({sub_id})", flush=True)

        db_url = os.environ.get("HOMIGO_DATABASE_URL", "").strip()
        if not db_url:
            print("[ERROR] Thiếu biến môi trường HOMIGO_DATABASE_URL để gắn vào Azure Secret.", file=sys.stderr)
            return 1
        geo_key = os.environ.get("HOMIGO_GEOAPIFY_API_KEY", "").strip()
        google_places_key = os.environ.get("HOMIGO_GOOGLE_PLACES_API_KEY", "").strip()
        default_api_key = os.environ.get("HOMIGO_OPENAI_API_KEY", "").strip()
        require_user_key = os.environ.get("HOMIGO_REQUIRE_USER_API_KEY", "false").strip().lower()
        if require_user_key not in {"true", "false"}:
            print("[ERROR] HOMIGO_REQUIRE_USER_API_KEY chỉ nhận 'true' hoặc 'false'.", file=sys.stderr)
            return 1

        acr_name = args.acr_name.strip().lower()
        if not acr_name:
            suffix = hashlib.sha256(sub_id.encode("utf-8")).hexdigest()[:8]
            acr_name = f"homigoacr{suffix}"
        image_ref = f"{acr_name}.azurecr.io/{args.app_name}:latest"

        print("[EXT] Đảm bảo extension containerapp đã cài...", flush=True)
        run_az(az, ["extension", "add", "--name", "containerapp", "--upgrade", "--only-show-errors"])

        ensure_providers(az, ["Microsoft.ContainerRegistry", "Microsoft.OperationalInsights", "Microsoft.App"])

        print(f"[RG] Tạo / kiểm tra Resource Group: {args.resource_group} ({args.location})", flush=True)
        run_az(az, ["group", "create", "--name", args.resource_group, "--location", args.location, "-o", "none"])

        print(f"[ACR] Tạo / kiểm tra Container Registry: {acr_name}", flush=True)
        acr_exists = run_az(az, ["acr", "show", "--name", acr_name, "--resource-group", args.resource_group], capture=True, check=False)
        if acr_exists.returncode != 0:
            run_az(
                az,
                [
                    "acr", "create",
                    "--resource-group", args.resource_group,
                    "--name", acr_name,
                    "--sku", "Basic",
                    "--admin-enabled", "true",
                    "--location", args.location,
                    "-o", "none",
                ],
            )

        if args.skip_build:
            print(f"[BUILD] Bỏ qua az acr build, dùng image có sẵn: {image_ref}", flush=True)
        else:
            print(f"[BUILD] Đang build Docker image trên Azure Cloud ({image_ref})...", flush=True)
            run_az(
                az,
                [
                    "acr", "build",
                    "--registry", acr_name,
                    "--image", f"{args.app_name}:latest",
                    str(staging_dir),
                ],
            )

        # Lấy thông tin đăng nhập ACR an toàn trong bộ nhớ (không in ra stdout)
        acr_pw_res = run_az(az, ["acr", "credential", "show", "--name", acr_name, "--query", "passwords[0].value", "-o", "tsv"], capture=True)
        acr_pw = acr_pw_res.stdout.strip()
        acr_user_res = run_az(az, ["acr", "credential", "show", "--name", acr_name, "--query", "username", "-o", "tsv"], capture=True)
        acr_user = acr_user_res.stdout.strip()

        print(f"[ENV] Tạo / kiểm tra Container Apps Environment: {args.env_name}", flush=True)
        env_exists = run_az(
            az,
            ["containerapp", "env", "show", "--name", args.env_name, "--resource-group", args.resource_group],
            capture=True,
            check=False,
        )
        if env_exists.returncode != 0:
            run_az(
                az,
                [
                    "containerapp", "env", "create",
                    "--name", args.env_name,
                    "--resource-group", args.resource_group,
                    "--location", args.location,
                    "-o", "none",
                ],
            )

        origins = [o.strip().rstrip("/") for o in args.frontend_origins.split(",") if o.strip()]
        cors_origins_json = json.dumps(origins)
        cors_allowed_csv = ",".join(origins)

        secrets = [f"database-url={db_url}"]
        env_vars = [
            "DATABASE_URL=secretref:database-url",
            "ENVIRONMENT=production",
            "ENV=production",
            f"REQUIRE_USER_API_KEY={require_user_key}",
            f"GEMINI_MODEL_NAME={DEFAULT_GEMINI_MODEL}",
            f"GEMINI_BASE_URL={DEFAULT_GEMINI_BASE_URL}",
            f"CORS_ORIGINS={cors_origins_json}",
            f"CORS_ALLOWED_ORIGINS={cors_allowed_csv}",
        ]
        if default_api_key:
            secrets.append(f"openai-api-key={default_api_key}")
            env_vars.extend([
                "OPENAI_API_KEY=secretref:openai-api-key",
                f"MODEL_NAME={DEFAULT_GEMINI_MODEL}",
                f"OPENAI_BASE_URL={DEFAULT_GEMINI_BASE_URL}",
            ])
        if geo_key:
            secrets.append(f"geoapify-api-key={geo_key}")
            env_vars.append("GEOAPIFY_API_KEY=secretref:geoapify-api-key")
        if google_places_key:
            secrets.append(f"google-places-api-key={google_places_key}")
            env_vars.append("GOOGLE_PLACES_API_KEY=secretref:google-places-api-key")

        app_exists = run_az(
            az,
            ["containerapp", "show", "--name", args.app_name, "--resource-group", args.resource_group],
            capture=True,
            check=False,
        )
        if app_exists.returncode != 0:
            print(f"[APP] Tạo Container App mới: {args.app_name} ({args.cpu} vCPU / {args.memory}, min={args.min_replicas})", flush=True)
            run_az(
                az,
                [
                    "containerapp", "create",
                    "--name", args.app_name,
                    "--resource-group", args.resource_group,
                    "--environment", args.env_name,
                    "--image", image_ref,
                    "--registry-server", f"{acr_name}.azurecr.io",
                    "--registry-username", acr_user,
                    "--registry-password", acr_pw,
                    "--ingress", "external",
                    "--target-port", "7860",
                    "--transport", "auto",
                    "--cpu", str(args.cpu),
                    "--memory", str(args.memory),
                    "--min-replicas", str(args.min_replicas),
                    "--max-replicas", str(args.max_replicas),
                    "--secrets", *secrets,
                    "--env-vars", *env_vars,
                    "-o", "none",
                ],
            )
        else:
            print(f"[APP] Cập nhật Container App: {args.app_name}", flush=True)
            run_az(
                az,
                [
                    "containerapp", "secret", "set",
                    "--name", args.app_name,
                    "--resource-group", args.resource_group,
                    "--secrets", *secrets,
                    "-o", "none",
                ],
            )
            run_az(
                az,
                [
                    "containerapp", "update",
                    "--name", args.app_name,
                    "--resource-group", args.resource_group,
                    "--image", image_ref,
                    "--cpu", str(args.cpu),
                    "--memory", str(args.memory),
                    "--min-replicas", str(args.min_replicas),
                    "--max-replicas", str(args.max_replicas),
                    "--set-env-vars", *env_vars,
                    "-o", "none",
                ],
            )

        fqdn_res = run_az(
            az,
            [
                "containerapp", "show",
                "--name", args.app_name,
                "--resource-group", args.resource_group,
                "--query", "properties.configuration.ingress.fqdn",
                "-o", "tsv",
            ],
            capture=True,
        )
        fqdn = fqdn_res.stdout.strip()
        base_url = f"https://{fqdn}"
        print(f"[DONE] Azure Container App URL: {base_url}", flush=True)
        print(f"       NEXT_PUBLIC_API_URL={base_url}/api/v1", flush=True)
        print(f"       NEXT_PUBLIC_AI_AGENT_URL={base_url}/agent", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
