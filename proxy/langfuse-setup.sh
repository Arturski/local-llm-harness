#!/usr/bin/env bash
# proxy/langfuse-setup.sh - self-hosted Langfuse for one user on the model server, reachable on its localhost only.
#   ./proxy/langfuse-setup.sh     run on the server, from the repository; then ./proxy/install.sh to connect the proxy
# Keeps 7 days of traces. Safe to re-run (keeps .env and data). The first login is in ~/langfuse/.env (LANGFUSE_INIT_USER_*).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
D="$HOME/langfuse"; mkdir -p "$D"; cd "$D"
docker compose version >/dev/null 2>&1 || sudo DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=900 install -y -qq docker-compose-v2 >/dev/null
curl -fsSL https://raw.githubusercontent.com/langfuse/langfuse/main/docker-compose.yml -o docker-compose.yml
# the official file publishes the web UI and the file store on every interface: bind them to localhost
sed -i -E 's|^(\s*)- 3000:3000$|\1- 127.0.0.1:3000:3000|; s|^(\s*)- 9090:9000$|\1- 127.0.0.1:9090:9000|' docker-compose.yml
grep -qE '^\s*- 127\.0\.0\.1:3000:3000$' docker-compose.yml && grep -qE '^\s*- 127\.0\.0\.1:9090:9000$' docker-compose.yml || { echo "compose file changed: ports not rebound"; exit 1; }
# ClickHouse logs far more about itself than Langfuse stores in traces: warnings only, profilers off, its own logs kept 7 days
install -m 0644 "$HERE/clickhouse-logging.xml" "$HERE/clickhouse-profiler.xml" "$D/"
sed -i -E 's|^(\s*)- langfuse_clickhouse_logs:/var/log/clickhouse-server$|&\n\1- ./clickhouse-logging.xml:/etc/clickhouse-server/config.d/logging.xml:ro\n\1- ./clickhouse-profiler.xml:/etc/clickhouse-server/users.d/profiler.xml:ro|' docker-compose.yml
grep -q 'clickhouse-logging.xml' docker-compose.yml || { echo "compose file changed: ClickHouse settings not mounted"; exit 1; }
if [ ! -f .env ]; then
  r() { openssl rand -hex "$1"; }; u() { python3 -c 'import uuid; print(uuid.uuid4())'; }
  umask 077
  cat > .env <<ENV
# Generated $(date +%F). Local Langfuse for the harness. Keep private.
NEXTAUTH_URL=http://localhost:3300
NEXTAUTH_SECRET=$(r 32)
SALT=$(r 32)
ENCRYPTION_KEY=$(r 32)
POSTGRES_PASSWORD=$(r 16)
CLICKHOUSE_PASSWORD=$(r 16)
REDIS_AUTH=$(r 16)
MINIO_ROOT_PASSWORD=$(r 16)
TELEMETRY_ENABLED=false
LANGFUSE_INIT_ORG_ID=local
LANGFUSE_INIT_ORG_NAME=local
LANGFUSE_INIT_PROJECT_ID=harness
LANGFUSE_INIT_PROJECT_NAME=harness
LANGFUSE_INIT_PROJECT_PUBLIC_KEY=pk-lf-$(u)
LANGFUSE_INIT_PROJECT_SECRET_KEY=sk-lf-$(u)
LANGFUSE_INIT_USER_EMAIL=admin@bob.local
LANGFUSE_INIT_USER_NAME=admin
LANGFUSE_INIT_USER_PASSWORD=$(r 12)
ENV
  # the compose file derives these from the passwords above
  . ./.env
  cat >> .env <<ENV
DATABASE_URL=postgresql://postgres:${POSTGRES_PASSWORD}@postgres:5432/postgres
LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY=${MINIO_ROOT_PASSWORD}
LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY=${MINIO_ROOT_PASSWORD}
LANGFUSE_S3_BATCH_EXPORT_SECRET_ACCESS_KEY=${MINIO_ROOT_PASSWORD}
ENV
fi
chmod 600 .env
docker compose up -d langfuse-web langfuse-worker 2>&1 | tail -3     # not the AI gateway: it would listen on every interface
for i in $(seq 1 90); do curl -sf http://127.0.0.1:3000/api/public/health >/dev/null && break; sleep 2; done
curl -s http://127.0.0.1:3000/api/public/health; echo

# keep only the last 7 days of traces (change the number in ~/langfuse/retention-days)
[ -f "$D/retention-days" ] || echo 7 > "$D/retention-days"
install -m 0555 "$HERE/langfuse-retention" "$D/langfuse-retention"
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/langfuse-retention.service" <<UNIT
[Unit]
Description=delete Langfuse traces older than the retention window

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 $D/langfuse-retention
StandardOutput=append:$D/retention.log
StandardError=append:$D/retention.log
UNIT
cat > "$HOME/.config/systemd/user/langfuse-retention.timer" <<UNIT
[Unit]
Description=daily Langfuse retention cleanup

[Timer]
OnCalendar=*-*-* 04:30:00
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now langfuse-retention.timer >/dev/null 2>&1
echo "retention: $(cat "$D/retention-days") days, cleaned daily at 04:30"
