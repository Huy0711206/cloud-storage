"""Provision private CloudBox voters. Each signing request keeps its key local."""
from pathlib import Path
import subprocess as sp
import os
import sys

nodes = {"origin":os.environ["CB_ORIGIN_IP"],"primary":os.environ["CB_PRIMARY_IP"],"standby":os.environ["CB_STANDBY_IP"]}
image = "gcr.io/etcd-development/etcd:v3.6.5"
base = Path("/opt/cloudbox/ha")
tls = base / "tls"
ca = base / "issuer"
mode, name = sys.argv[1:]
ip = nodes[name]
os.umask(0o077)


def run(*args):
    sp.run(args, check=True)


def local(address):
    network = sp.check_output(["ip","-o","-4","addr"],text=True)
    if "inet "+address+"/" not in network:
        raise RuntimeError("Wrong host")


if mode=="request":
    local(ip)
    tls.mkdir(parents=True,exist_ok=True)
    if not (tls/"node.key").exists():
        run("openssl","genpkey","-algorithm","EC","-pkeyopt","ec_paramgen_curve:P-256","-out",tls/"node.key")
    run("openssl","req","-new","-key",tls/"node.key","-subj","/CN=cb-"+name,"-out","/home/ubuntu/"+name+".csr")
    os.chmod("/home/ubuntu/"+name+".csr",0o644)
elif mode=="issue":
    local(nodes["origin"])
    ca.mkdir(parents=True,exist_ok=True)
    if not (ca/"ca.key").exists():
        run("openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:P-256","-nodes",
            "-days","1095","-subj","/CN=CloudBox HA CA","-addext","basicConstraints=critical,CA:TRUE",
            "-addext","keyUsage=critical,keyCertSign,cRLSign","-keyout",ca/"ca.key","-out",ca/"ca.crt")
    request=Path("/home/ubuntu")/(name+".csr")
    subject=sp.check_output(["openssl","req","-in",request,"-noout","-subject","-nameopt","RFC2253"],text=True)
    if subject.strip()!="subject=CN=cb-"+name:
        raise ValueError("Unexpected subject")
    ext=ca/(name+".ext")
    ext.write_text(f"basicConstraints=critical,CA:FALSE\nsubjectAltName=IP:{ip}\nextendedKeyUsage=serverAuth,clientAuth\n")
    cert=ca/(name+".crt")
    run("openssl","x509","-req","-in",request,"-CA",ca/"ca.crt","-CAkey",ca/"ca.key",
        "-CAcreateserial","-days","365","-extfile",ext,"-out",cert)
    run("install","-m","644",cert,"/home/ubuntu/"+name+".crt")
    run("install","-m","644",ca/"ca.crt","/home/ubuntu/ha-ca.crt")
elif mode=="start":
    local(ip)
    run("install","-m","644","/home/ubuntu/ha-ca.crt",tls/"ca.crt")
    run("install","-m","644","/home/ubuntu/"+name+".crt",tls/"node.crt")
    run("openssl","verify","-CAfile",tls/"ca.crt","-verify_ip",ip,tls/"node.crt")
    data=base/"etcd"
    data.mkdir(exist_ok=True)
    peer=f"https://{ip}:2380"
    client=f"https://{ip}:2379"
    cluster=",".join(f"{n}=https://{addr}:2380" for n,addr in nodes.items())
    run("docker","run","-d","--pull=never","--restart=unless-stopped","--name","cb-etcd",
        "--network=host","--memory=300m","--cap-drop=ALL","--security-opt=no-new-privileges",
        "-v",f"{tls}:/tls:ro","-v",f"{data}:/data",image,"/usr/local/bin/etcd",
        "--name",name,"--data-dir","/data","--initial-cluster",cluster,"--initial-cluster-token","cloudbox-ha-v1",
        "--listen-peer-urls",peer,"--initial-advertise-peer-urls",peer,
        "--listen-client-urls",client,"--advertise-client-urls",client,
        "--cert-file=/tls/node.crt","--key-file=/tls/node.key","--trusted-ca-file=/tls/ca.crt","--client-cert-auth",
        "--peer-cert-file=/tls/node.crt","--peer-key-file=/tls/node.key","--peer-trusted-ca-file=/tls/ca.crt",
        "--peer-client-cert-auth","--auto-compaction-retention=1h","--quota-backend-bytes=134217728")
elif mode=="health":
    local(ip)
    run("docker","exec","cb-etcd","/usr/local/bin/etcdctl","--cacert=/tls/ca.crt",
        "--cert=/tls/node.crt","--key=/tls/node.key","--endpoints=https://"+ip+":2379","endpoint","health","--cluster")
else:
    raise ValueError(mode)
