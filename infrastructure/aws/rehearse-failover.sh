#!/usr/bin/env bash
# Disposable PostgreSQL only. No host mounts, no published ports, no external network.
set -euo pipefail
net=cloudbox-failover-qa-$$
docker network create --internal "$net" >/dev/null
primary=''
replica=''
cleanup(){
  if [ -n "$replica" ]; then docker rm -f -v "$replica" >/dev/null; fi
  if [ -n "$primary" ]; then docker rm -f -v "$primary" >/dev/null; fi
  docker network rm "$net" >/dev/null
}
trap cleanup EXIT
pw=$(openssl rand -hex 24)
primary=$(docker run -d --network "$net" --network-alias primary --memory=260m --pull=never -e POSTGRES_DB=cloudbox_qa -e POSTGRES_PASSWORD="$pw" postgres:16-alpine)
sql(){ docker exec "$1" psql -X -v ON_ERROR_STOP=1 -U postgres -d cloudbox_qa -Atc "$2"; }
for n in $(seq 1 30); do if docker exec "$primary" pg_isready -h 127.0.0.1 >/dev/null; then break; fi; sleep 1; done
docker exec "$primary" sh -c 'echo "host replication postgres all scram-sha-256" >> "$PGDATA/pg_hba.conf"'
sql "$primary" 'select pg_reload_conf();create table qa_writes(id integer primary key);'
replica=$(docker run -d --network "$net" --memory=260m --pull=never -e PGPASSWORD="$pw" postgres:16-alpine sh -ec 'chown postgres "$PGDATA"; chmod 700 "$PGDATA"; su-exec postgres pg_basebackup -h primary -U postgres -D "$PGDATA" -R -X stream; exec su-exec postgres postgres')
for n in $(seq 1 40); do if docker exec "$replica" pg_isready -U postgres >/dev/null; then break; fi; sleep 1; done
test "$(sql "$replica" 'select pg_is_in_recovery()')" = t
sql "$primary" 'insert into qa_writes select generate_series(1,1000)'
for n in $(seq 1 20); do if [ "$(sql "$replica" 'select count(*) from qa_writes')" = 1000 ]; then break; fi; sleep 1; done
test "$(sql "$replica" 'select count(*) from qa_writes')" = 1000
docker stop -t 15 "$primary" >/dev/null
test "$(docker inspect --format '{{.State.Running}}' "$primary")" = false
test "$(sql "$replica" 'select pg_last_wal_receive_lsn()=pg_last_wal_replay_lsn()')" = t
test "$(sql "$replica" 'select pg_promote(true,30)')" = t
sql "$replica" 'insert into qa_writes values (1001)'
result=$(sql "$replica" 'select count(*),sum(id),pg_is_in_recovery() from qa_writes')
echo "$result"
test "$result" = '1001|501501|f'
