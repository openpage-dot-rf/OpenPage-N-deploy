#!/usr/bin/env python3
"""Локальная миграция секретов Опенпейч из SOPS в Sealed Secrets."""

import json
import os
import subprocess
import sys
from pathlib import Path


NAMESPACE = "openpage-platform"
OUTPUT_DIR = (Path(__file__).resolve().parents[1] / "platform/overlays/production/secrets")
SECRET_KEYS = {
    "postgres": ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"),
    "minio": (
        "MINIO_ROOT_USER",
        "MINIO_ROOT_PASSWORD",
        "S3_ACCESS_KEY_ID",
        "S3_SECRET_ACCESS_KEY",),
    "backend": (
        "DJANGO_SECRET_KEY",
        "DJANGO_EMAIL_HOST_USER",
        "DJANGO_EMAIL_HOST_PASSWORD",
        "DJANGO_DEFAULT_FROM_EMAIL",
        "PUBLIC_KEY_SECRETS",),
}
CONFIG_KEYS = set("""
    DJANGO_DEBUG DJANGO_ALLOWED_HOSTS DJANGO_DATABASE_ENGINE POSTGRES_HOST POSTGRES_PORT
    DJANGO_EMAIL_BACKEND DJANGO_EMAIL_HOST DJANGO_EMAIL_PORT DJANGO_EMAIL_USE_TLS
    DJANGO_EMAIL_TIMEOUT REGISTRATION_CODE_TTL_MINUTES S3_ENDPOINT_URL
    S3_PUBLIC_ENDPOINT_URL S3_BUCKET_NAME S3_REGION_NAME KNOWLEDGE_BOOK_MAX_UPLOAD_BYTES
    DRF_NUM_PROXIES DRF_THROTTLE_AUTH_LOGIN_IP_RATE DRF_THROTTLE_AUTH_LOGIN_EMAIL_RATE
    DRF_THROTTLE_AUTH_REGISTER_IP_RATE DRF_THROTTLE_AUTH_REGISTER_EMAIL_RATE
    DRF_THROTTLE_AUTH_EMAIL_IP_RATE DRF_THROTTLE_AUTH_EMAIL_RATE
    DRF_THROTTLE_KNOWLEDGE_BOOK_UPLOAD_RATE DRF_THROTTLE_KNOWLEDGE_ARTICLE_IMAGE_UPLOAD_RATE
""".split())
EXCLUDED_KEYS = {"GRAFANA_ADMIN_PASSWORD"}
HELP = """Локальная миграция секретов Опенпейч.
Использование: migrate-sealed-secrets.py SOPS-ФАЙЛ ПУБЛИЧНЫЙ-СЕРТИФИКАТ
  шифрование: sops encrypt --input-type dotenv --output-type dotenv --output .env.prod.sops.new .env.prod
  дешифровка: sops decrypt --input-type dotenv --output-type dotenv .env.prod.sops.new
  SOPS-ФАЙЛ               зашифрованный dotenv с локальным ключом age
  ПУБЛИЧНЫЙ-СЕРТИФИКАТ    локальный файл сертификата контроллера Sealed Secrets
  -h, --help              показать справку"""


def run(command, data, error, env=None):
    try:
        return subprocess.run(
            command, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, env=env,).stdout
    except FileNotFoundError:
        raise SystemExit(f"Установите {command[0]} и добавьте его в PATH.")
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit(error)


def migrate(dotenv, certificate):
    paths = {group: OUTPUT_DIR / f"{group}-sealedsecret.yml.staged" for group in SECRET_KEYS}
    existing = [path.name for path in paths.values() if os.path.lexists(path)]
    if existing:
        raise SystemExit("Файлы уже существуют: " + ", ".join(existing))
    if not dotenv.is_file() or not certificate.is_file():
        raise SystemExit("Укажите два локальных файла: SOPS dotenv и публичный сертификат")
    try:
        encrypted = dotenv.read_bytes()
    except OSError:
        raise SystemExit("Не удалось прочитать SOPS-файл")

    # Исходный dotenv использует age. Отключаем внешние службы и команды получения ключа.
    other_backends = (b"sops_kms__", b"sops_gcp_kms__", b"sops_hckms__", b"sops_azure_kv__",
                      b"sops_hc_vault__", b"sops_pgp__", b"sops_key_groups__")
    if any(line.lower().startswith(other_backends) for line in encrypted.split(b"\n")):
        raise SystemExit("Для локальной миграции нужен SOPS dotenv с отдельной группой ключей age")
    sops_env = {key: value for key, value in os.environ.items()
                if key not in {"SOPS_KEYSERVICE", "SOPS_AGE_KEY_CMD"}}
    try:
        values = json.loads(run(
            ["sops", "decrypt", "--input-type", "dotenv", "--output-type", "json",
             "--enable-local-keyservice=true", "--filename-override", str(dotenv.absolute())],
            encrypted, "Не получилось расшировать переданный файл",
            env=sops_env,
        ))
    except ValueError:
        raise SystemExit("SOPS вернул некорректный JSON.")
    if not isinstance(values, dict):
        raise SystemExit("Ожидался JSON-объект с переменными dotenv.")
    print(f"SOPS-файл расшифрован. Получено переменных: {len(values)}.")

    required = {key for keys in SECRET_KEYS.values() for key in keys}
    invalid = sorted(key for key in required if not isinstance(values.get(key), str)
                     or not values[key].strip() or "\x00" in values[key])
    if invalid:
        raise SystemExit("Отсутствуют, пусты или некорректны: " + ", ".join(invalid))
    print(f"Проверены обязательные секретные переменные: {len(required)}.")

    manifests = {}
    for group, keys in SECRET_KEYS.items():
        name = f"openpage-{group}-secret"
        secret = {
            "apiVersion": "v1",
            "kind": "Secret",
            "type": "Opaque",
            "metadata": {"name": name, "namespace": NAMESPACE},
            "stringData": {key: values[key] for key in keys},
        }
        manifest = run(
            ["kubeseal", "--cert", str(certificate.absolute()), "--kubeconfig", os.devnull,
             "--scope", "strict", "--format", "yaml"],
            json.dumps(secret).encode(),
            f"Не удалось зашифровать {name}. Возможно ошибка с сертификатом для шифрования",
        )
        if not manifest.strip():
            raise SystemExit(f"kubeseal вернул пустой манифест для {name}")
        manifests[paths[group]] = manifest
        print(f"Зашифрован {name}.")

    # Все три результата готовы. Режим xb защищает даже от файла, появившегося после проверки.
    created = []
    try:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        for path, manifest in manifests.items():
            with path.open("xb") as output:
                created.append(path)
                output.write(manifest)
    except (OSError, KeyboardInterrupt):
        for path in created:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                print(f"Не удалось удалить {path.name} после сбоя записи", file=sys.stderr)
        raise SystemExit("Запись прервана - Либо нет прав на файл, либо есть файл .staged.")
    for path in created:
        print(f"Сохранён {path}")

    print(f"Итог: получено переменных — {len(values)}, зашифровано значений — "
          f"{len(required)}, создано SealedSecret — {len(created)}.")
    for group, keys in SECRET_KEYS.items():
        print(f"openpage-{group}-secret: " + ", ".join(keys))
    for label, keys in (
        ("Несекретные переменные для ручной сверки с ConfigMap", CONFIG_KEYS & values.keys()),
        ("Исключённые переменные", EXCLUDED_KEYS & values.keys()),
        ("Неизвестные переменные", values.keys() - required - CONFIG_KEYS - EXCLUDED_KEYS),
    ):
        print(f"{label} ({len(keys)}): " + (", ".join(map(ascii, sorted(keys))) or "нет"))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args in (["-h"], ["--help"]):
        print(HELP)
    elif len(args) != 2:
        raise SystemExit(HELP)
    else:
        try:
            migrate(*map(Path, args))
        except KeyboardInterrupt:
            raise SystemExit("Работа прервана.")
        finally:
            print("Изменения отменены")
