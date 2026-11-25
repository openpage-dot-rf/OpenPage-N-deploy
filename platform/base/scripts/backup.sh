#!/usr/bin/env bash
set -euo pipefail
umask 077
export LC_ALL=C

backup_dir="${OPENPAGE_BACKUP_DIR:-/var/backups/openpage}"
retention_days="${BACKUP_RETENTION_DAYS:-7}"

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

set_s3_alias() {
    local alias="$1" endpoint="$2" access_key="$3" secret_key="$4"
    # mc can print invalid credentials when alias validation fails.
    if ! printf '%s\n' "$access_key" "$secret_key" |
        mc alias set --api S3v4 --path on "$alias" "$endpoint" >/dev/null 2>&1; then
        fail "Could not configure S3 alias $alias."
    fi
}

: "${PGHOST:?}" "${PGDATABASE:?}" "${PGUSER:?}" "${PGPASSWORD:?}"
: "${S3_ENDPOINT_URL:?}" "${S3_BUCKET_NAME:?}" "${S3_ACCESS_KEY_ID:?}" "${S3_SECRET_ACCESS_KEY:?}"
: "${MC_CONFIG_DIR:?}"
[[ "$retention_days" =~ ^[1-9][0-9]{0,3}$ ]] || fail "BACKUP_RETENTION_DAYS must be a positive integer (1–9999)."

mkdir -p -- "$backup_dir"
# Scheduled and manual Jobs share this directory on the worker node.
exec 9>>"$backup_dir/.lock"
flock -n 9 || fail "Another backup holds the lock or the backup volume cannot be locked."

timestamp="$(date -u +'%Y-%m-%dT%H-%M-%SZ')"
generation="$backup_dir/$timestamp"
work_dir="$backup_dir/.incomplete"
generation_tmp="$work_dir/$timestamp"
source="backup-source/$S3_BUCKET_NAME"

[[ ! -e "$generation" ]] || fail "Backup generation already exists: $timestamp"
# A killed Pod can leave staging files. Remove them only while holding the lock.
trap 'rm -rf -- "$work_dir"' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
rm -rf -- "$work_dir"
mkdir -p -- "$generation_tmp/minio"

set_s3_alias backup-source "$S3_ENDPOINT_URL" "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY"

echo "Creating PostgreSQL backup"
pg_dump --no-password --format=custom --file="$generation_tmp/postgres.dump"
[[ -s "$generation_tmp/postgres.dump" ]] || fail "PostgreSQL backup is empty."
pg_restore --list "$generation_tmp/postgres.dump" >/dev/null

echo "Mirroring MinIO objects"
mc mirror --summary --overwrite "$source" "$generation_tmp/minio"
# mc mirror can skip individual permission errors. mc diff reports discrepancies and listing errors in its output.
mc diff --json "$source" "$generation_tmp/minio" >"$work_dir/minio.diff" 2>&1
[[ ! -s "$work_dir/minio.diff" ]] || fail "MinIO copy differs from the source or could not be verified."

(
    cd "$generation_tmp"
    postgres_bytes="$(stat -c '%s' postgres.dump)"
    minio_totals="$(
        find minio -type f -printf '%s\n' |
            awk '{ total += $1 } END { printf "%d %.0f\n", NR, total }'
    )"
    read -r minio_objects minio_bytes <<<"$minio_totals"
    printf '%s\n' \
        "created_at_utc=$timestamp" \
        "postgres_bytes=$postgres_bytes" \
        "minio_objects=$minio_objects" \
        "minio_bytes=$minio_bytes" > manifest.txt

    {
        sha256sum postgres.dump manifest.txt
        find minio -type f -print0 | sort -z | xargs -0 -r sha256sum
    } > SHA256SUMS
    sha256sum --check --strict --quiet SHA256SUMS
)

# Publish the verified generation before rotating older ones.
mv -T -- "$generation_tmp" "$generation"
find "$backup_dir" -mindepth 1 -maxdepth 1 -type d \
    -name '20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]-[0-9][0-9]-[0-9][0-9]Z' \
    ! -path "$generation" -mmin "+$((retention_days * 1440 - 1))" \
    -exec rm -rf -- {} +

cat "$generation/manifest.txt"
printf 'Backup completed: %s\n' "$generation"
