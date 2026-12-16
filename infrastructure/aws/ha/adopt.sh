#!/bin/bash
# One-time handover of the existing, synchronized CloudBox cluster only.
set -euo pipefail
role=${1:?primary or standby}
case "$role" in
  primary) ip=$CB_PRIMARY_IP; recovery=f ;;
  standby) ip=$CB_STANDBY_IP; recovery=t ;;
  *) exit 2 ;;
esac
cd /opt/cloudbox/ha
image=${CB_HA_IMAGE:?}
[[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]]
[[ "$CB_SYSTEM_ID" =~ ^[0-9]{19,20}$ ]]
pgdata=/var/lib/postgresql/data
old=cb-$role
test "$(docker inspect -f '{{.State.Running}}' "$old")" = true
test ! -e adopted
test "$(cat /sys/class/watchdog/watchdog0/state)" = inactive
test "$(cat /sys/class/watchdog/watchdog0/nowayout)" = 0
test "$(stat -c '%u:%g' /dev/watchdog)" = 70:70
test "$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$old")" = cb_pg
sql(){ docker exec "$old" psql -U cloud -d portal -X -v ON_ERROR_STOP=1 -Atc "$1"; }
test "$(sql 'select system_identifier from pg_control_system()')" = "$CB_SYSTEM_ID"
test "$(sql 'select pg_is_in_recovery()')" = "$recovery"
test "$(sql 'select count(*) from pg_prepared_xacts')" = 0
test "$(sql 'select count(*) from storage_uploads where expires_at>now()')" = 0
test "$(sql "select count(*) from pg_stat_activity where backend_type='client backend' and xact_start is not null and pid<>pg_backend_pid()")" = 0
etcd(){ docker exec cb-etcd /usr/local/bin/etcdctl --cacert=/tls/ca.crt --cert=/tls/node.crt --key=/tls/node.key --endpoints=https://"$ip":2379 "$@"; }
etcd endpoint health --cluster
if [ "$role" = primary ]; then
    test -z "$(etcd get /service/cloudbox/ --prefix --keys-only)"
    test "$(sql "select count(*) from pg_stat_replication where client_addr='$CB_STANDBY_IP' and application_name='cloudbox_standby' and sync_state='sync' and state='streaming'")" = 1
    sql 'checkpoint'
    sleep 2
    test "$(sql "select count(*) from pg_stat_replication where sync_state='sync' and replay_lsn>=pg_current_wal_flush_lsn()")" = 1
else
    test "$(etcd get /service/cloudbox/leader --print-value-only)" = cloudbox_primary
    test "$(sql "select count(*) from pg_stat_wal_receiver where sender_host='$CB_PRIMARY_IP' and status='streaming'")" = 1
fi
docker run --rm --network host --pull=never -v "$PWD/member:/ha:ro" -v cb_pg:$pgdata:ro --entrypoint patroni "$image" --validate-config --ignore-listen-port /ha/patroni.yml
install -d -m 700 adopted
docker cp "$old:$pgdata/postgresql.auto.conf" adopted/postgresql.auto.conf
docker cp "$old:$pgdata/postgresql.conf" adopted/postgresql.conf
docker update --restart=no "$old"
date -u
docker stop -t 90 "$old"
test "$(docker inspect -f '{{.State.ExitCode}}' "$old")" = 0
docker run --rm --pull=never -v cb_pg:$pgdata --entrypoint sh "$image" -ec '
cd "$PGDATA"
test "$(cat PG_VERSION)" = 16
test ! -f postmaster.pid
pg_controldata . | grep -q "system identifier: *$2$"
pg_controldata . | grep -q "cluster state: *shut down"
test ! -e postgresql.base.conf
if [ "$1" = primary ]; then
    test ! -e standby.signal
    grep -q "^synchronous_standby_names " postgresql.auto.conf
    grep "^synchronous_standby_names " postgresql.auto.conf >> postgresql.conf
    sed -i "/^synchronous_standby_names /d" postgresql.auto.conf
    touch .adopt-cloudbox-once
else
    test -e standby.signal
    sed -i "/^primary_conninfo /d" postgresql.auto.conf
fi' sh "$role" "$CB_SYSTEM_ID"
docker run -d --name cb-ha --network host --pull=never --restart=unless-stopped --stop-timeout=90 \
    --device=/dev/watchdog:/dev/watchdog:rw -v cb_pg:$pgdata -v "$PWD/member:/ha:ro" \
    --entrypoint sh "$image" -ec '
    test -f "$PGDATA/PG_VERSION"
    test -s "$PGDATA/global/pg_control"
    if [ -f "$PGDATA/.adopt-cloudbox-once" ]; then
        test "$1" = "$2"
        rm "$PGDATA/.adopt-cloudbox-once"
        pg_ctl -D "$PGDATA" -w -o "-c cluster_name=cloudbox -c listen_addresses=$1 -c ssl=on -c ssl_key_file=/ha/db.key -c ssl_cert_file=/ha/db.crt -c hba_file=/ha/hba -c wal_keep_size=512MB -c wal_log_hints=on" start
    fi
    exec patroni /ha/patroni.yml' sh "$ip" "$CB_PRIMARY_IP"
sleep 10
docker exec cb-ha patronictl -c /ha/patroni.yml list -f json
docker exec cb-ha psql -U cloud -d portal -Atc 'show wal_log_hints; show synchronous_commit; select pg_is_in_recovery()'
cat /sys/class/watchdog/watchdog0/state
date -u
