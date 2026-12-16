"""Run an isolated cluster. No production PGDATA, host ports or AWS access."""
import json
import os
from pathlib import Path
import secrets
import subprocess as sp
import tempfile
import time

prefix = "cbha-" + secrets.token_hex(4)
nodes = []
etcd = "gcr.io/etcd-development/etcd:v3.6.5"
pw = secrets.token_hex(24)


def docker(*args, quiet=False):
    return sp.check_output(["docker", *args], text=True, timeout=45,
                           stderr=sp.DEVNULL if quiet else None).strip()


def wait(predicate, seconds=90):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            if predicate():
                return
        except sp.CalledProcessError:
            pass
        time.sleep(2)
    raise TimeoutError("Cluster condition not met")


def start(name, *args):
    node = docker("run", "-d", "--pull=never", "--network", prefix, "--network-alias", name,
                  "--hostname", name, "--memory=260m", *args)
    nodes.append(node)
    return node


def sql(node, query):
    return docker("exec", node, "psql", "-U", "postgres", "-d", "postgres", "-Atc", query, quiet=True)


def database(name, directory):
    auth = {role: dict(username=user, password=pw) for role, user in
            [("superuser", "postgres"), ("replication", "replicator"), ("rewind", "postgres")]}
    cfg = dict(scope=prefix, name=name, restapi=dict(listen="0.0.0.0:8008", connect_address=name+":8008"),
        etcd3=dict(hosts=[ip+":2379" for ip in voters], use_proxies=True),
        bootstrap=dict(dcs=dict(ttl=30, loop_wait=10, retry_timeout=10, maximum_lag_on_failover=0,
            check_timeline=True, synchronous_mode=True, synchronous_mode_strict=True,
            synchronous_node_count=1, postgresql=dict(use_pg_rewind=True, parameters=dict(
                wal_log_hints="on", synchronous_commit="on", password_encryption="scram-sha-256"))),
            initdb=["data-checksums", "encoding=UTF8"],
            pg_hba=["local all all trust","host replication replicator all scram-sha-256",
                    "host all all all scram-sha-256"]),
        postgresql=dict(listen="0.0.0.0:5432", connect_address=name+":5432",
            data_dir="/tmp/pgdata", bin_dir="/usr/local/bin", authentication=auth))
    path = Path(directory) / name
    path.write_text(json.dumps(cfg))
    os.chown(path,70,70)
    path.chmod(0o400)
    return start(name, "-v", str(path)+":/etc/cloudbox/patroni.yml:ro", "cloudbox-patroni:qa")


voters = []


def run(directory):
    names = ["e1","e2","e3"]
    cluster = ",".join(n+"=http://"+n+":2380" for n in names)
    peers = [start(n, etcd, "/usr/local/bin/etcd", "--name", n, "--data-dir", "/tmp/etcd",
        "--initial-cluster", cluster, "--initial-cluster-token", prefix,
        "--listen-peer-urls", "http://0.0.0.0:2380", "--initial-advertise-peer-urls", "http://"+n+":2380",
        "--listen-client-urls", "http://0.0.0.0:2379", "--advertise-client-urls", "http://"+n+":2379") for n in names]
    wait(lambda: docker("exec",peers[0],"/usr/local/bin/etcdctl","endpoint","health",quiet=True) is not None,30)
    voters.extend(docker("inspect","-f","{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",p) for p in peers)
    a = database("pg1", directory)
    wait(lambda: sql(a,"select pg_is_in_recovery()")=="f")
    b = database("pg2", directory)
    sync = "select count(*) from pg_stat_replication where state='streaming' and sync_state='sync'"
    wait(lambda: sql(a,sync)=="1")
    print("synchronous standby ready",flush=True)
    docker("stop","-t","8",peers[2])
    sql(a,"create table qa(id int primary key);insert into qa select generate_series(1,1000)")
    wait(lambda: sql(b,"select count(*) from qa")=="1000")
    docker("start",peers[2])
    print("quorum survives one voter loss",flush=True)
    wait(lambda: docker("exec",peers[2],"/usr/local/bin/etcdctl","endpoint","health",quiet=True) is not None)
    def registered():
        state = docker("exec",peers[0],"/usr/local/bin/etcdctl","get","/service/"+prefix+"/sync","--print-value-only")
        print("DCS",state,flush=True)
        return state and json.loads(state).get("sync_standby")=="pg2"
    wait(registered)
    start_at=time.monotonic()
    docker("kill",a)
    wait(lambda: sql(b,"select pg_is_in_recovery()")=="f",100)
    assert sql(b,"select count(*) from qa")=="1000"
    print("promoted with 1000 records",round(time.monotonic()-start_at,1),flush=True)
    docker("start",a)
    wait(lambda: sql(b,sync)=="1" and sql(a,"select pg_is_in_recovery()")=="t",120)
    sql(b,"insert into qa values(1001)")
    wait(lambda: sql(a,"select count(*) from qa")=="1001")
    print("former primary rejoined",flush=True)
    if os.getenv("QA_PAUSE"):
        docker("pause",peers[1],peers[2])
    else:
        docker("stop","-t","8",peers[1],peers[2])
    time.sleep(45)
    for node in [a,b]:
        try:
            writable = sql(node,"select not pg_is_in_recovery()")
        except sp.CalledProcessError:
            continue
        assert writable=="f"
    print("quorum loss stopped writes",flush=True)


if __name__=="__main__":
    docker("network","create","--internal",prefix)
    try:
        with tempfile.TemporaryDirectory() as directory:
            run(directory)
    except Exception:
        for node in nodes:
            print(docker("inspect","-f","{{.Config.Hostname}} {{.State.Status}}",node))
            logs = sp.run(["docker","logs","--tail=6",node],capture_output=True,text=True)
            print((logs.stderr+logs.stdout).replace(pw,"***")[-350:])
        raise
    finally:
        for node in reversed(nodes):
            sp.run(["docker","unpause",node],capture_output=True)
            docker("rm","-fv",node)
        docker("network","rm",prefix)
