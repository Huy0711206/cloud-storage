"""Prepare an existing CloudBox PostgreSQL 16 member without starting Patroni."""
from pathlib import Path
import hashlib
import hmac
import json
import os
import shutil
import subprocess as sp
import sys

members = {"primary":os.environ["CB_PRIMARY_IP"], "standby":os.environ["CB_STANDBY_IP"]}
name = sys.argv[1]
ip = members[name]
other = next(x for x in members.values() if x != ip)
if "inet "+ip+"/" not in sp.check_output(["ip","-o","-4","addr"],text=True):
    raise RuntimeError("Unexpected host")
base = Path("/opt/cloudbox")
conf = base/"ha"/"member"
os.umask(0o077)
conf.mkdir(exist_ok=True)
if sp.check_output(["docker","exec","cb-"+name,"psql","-U","cloud","-d","postgres","-Atc",
        "select system_identifier from pg_control_system()"],text=True).strip() != os.environ["CB_SYSTEM_ID"]:
    raise RuntimeError("Wrong cluster")
for f in ["node.crt","node.key","ca.crt"]:
    shutil.copyfile(base/"ha"/"tls"/f,conf/f)
cert = "standby" if name=="standby" else "server"
for ext in [".crt",".key"]:
    shutil.copyfile(base/"tls"/(cert+ext),conf/("db"+ext))
ca1=base/"tls"/"server.crt"
ca2=base/"tls"/"standby.crt" if name=="standby" else Path("/home/ubuntu/standby.crt")
for path,address in zip([ca1,ca2],members.values()):
    sp.run(["openssl","verify","-verify_ip",address,"-CAfile",path,path],check=True)
(conf/"db-ca.crt").write_text(ca1.read_text().strip()+"\n"+ca2.read_text())
lines=[line for line in (base/"tls"/"hba").read_text().splitlines() if "replication" not in line]
lines.extend(["local replication cb_stream trust",
              f"hostssl replication cb_stream {other}/32 scram-sha-256",
              f"hostssl postgres cb_rewind {other}/32 scram-sha-256"])
(conf/"hba").write_text("\n".join(lines)+"\n")
secret=(base/"repl").read_text().strip()
if len(secret)!=64:
    raise ValueError("Invalid replication secret")
rewind=hmac.new(secret.encode(),b"cloudbox/rewind/v1",hashlib.sha256).hexdigest()
if name=="primary":
    # Send the derived password over stdin only.
    statements = """
BEGIN;
SET LOCAL log_statement='none';
SET LOCAL password_encryption='scram-sha-256';
DO $create$
BEGIN
IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='cb_rewind') THEN
    CREATE ROLE cb_rewind LOGIN PASSWORD '%s';
END IF;
END $create$;
GRANT EXECUTE ON FUNCTION pg_catalog.pg_ls_dir(text,boolean,boolean),
    pg_catalog.pg_stat_file(text,boolean),pg_catalog.pg_read_binary_file(text),
    pg_catalog.pg_read_binary_file(text,bigint,bigint,boolean) TO cb_rewind;
COMMIT;
""" % rewind
    sp.run(["docker","exec","-i","cb-primary","psql","-X","-U","cloud","-d","postgres","-v","ON_ERROR_STOP=1"],
        input=statements,text=True,check=True,stderr=sp.DEVNULL)
tls=dict(sslmode="verify-full",sslrootcert="/ha/db-ca.crt")
auth=dict(superuser=dict(username="cloud"),replication=dict(username="cb_stream",password=secret,**tls),
          rewind=dict(username="cb_rewind",password=rewind,**tls))
api=dict(cafile="/ha/ca.crt",certfile="/ha/node.crt",keyfile="/ha/node.key")
dcs=dict(ttl=40,loop_wait=5,retry_timeout=7,maximum_lag_on_failover=0,check_timeline=True,
         synchronous_mode=True,synchronous_mode_strict=True,synchronous_node_count=1,
         postgresql=dict(use_pg_rewind=True,use_slots=True,parameters=dict(wal_log_hints="on",
             synchronous_commit="on",wal_keep_size="512MB",max_slot_wal_keep_size="2048MB")))
pg=dict(listen=ip+":5432",connect_address=ip+":5432",data_dir="/var/lib/postgresql/data",bin_dir="/usr/local/bin",
        use_unix_socket=True,use_unix_socket_repl=True,authentication=auth,
        remove_data_directory_on_rewind_failure=False,remove_data_directory_on_diverged_timelines=False,
        parameters=dict(ssl="on",ssl_cert_file="/ha/db.crt",ssl_key_file="/ha/db.key",hba_file="/ha/hba",
            unix_socket_directories="/var/run/postgresql",wal_log_hints="on",synchronous_commit="on",
            wal_keep_size="512MB",max_slot_wal_keep_size="2048MB"))
cfg=dict(scope="cloudbox",name="cloudbox_"+name,
         restapi=dict(listen=ip+":8008",connect_address=ip+":8008",verify_client="required",**api),
         ctl=dict(**api),watchdog=dict(mode="required",device="/dev/watchdog",safety_margin=-1),
         etcd3=dict(hosts=[h+":2379" for h in [*members.values(),os.environ["CB_ORIGIN_IP"]]],protocol="https",
                    use_proxies=True,cacert="/ha/ca.crt",cert="/ha/node.crt",key="/ha/node.key"),
         bootstrap=dict(dcs=dcs),postgresql=pg)
(conf/"patroni.yml").write_text(json.dumps(cfg))
for p in [conf,*conf.iterdir()]:
    os.chown(p,70,70)
    p.chmod(0o700 if p==conf else 0o600)
