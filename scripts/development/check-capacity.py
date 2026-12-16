"""Disposable local capacity test. All traffic stays on a new, internal Docker network."""

import argparse
import json
import os
import secrets
import subprocess
import time
from pathlib import Path

IMAGE = "cloudbox-portal:readiness"
SEED = """
from app.core.database import SessionLocal
from app.core.models import User, Plan
from app.core.security import hash_password
import os
with SessionLocal() as db:
    assert db.bind.url.database == "cloudbox_qa"
    assert db.query(User).count()==0
    plan=db.query(Plan).filter_by(code="free").one()
    digest=hash_password(os.environ["QA_PASSWORD"])
    db.add_all(User(email=f"qa{i}@example.invalid", full_name=f"QA {i}", is_verified=True,
                    password_hash=digest, plan_id=plan.id) for i in range(400))
    db.commit()
"""
CLIENT = """
import asyncio, httpx, time, json, os, collections, math
clock=time.monotonic
payload=b'a'*65536
async def run():
    count=int(os.environ['VUS'])
    seconds=int(os.environ['SECONDS_QA'])
    start=clock()
    end=start+seconds
    stats=[]
    errors=collections.Counter()
    durations=collections.defaultdict(list)
    cancelled=collections.Counter()
    async def user(i):
        await asyncio.sleep(i/count*min(15,seconds/4))
        async with httpx.AsyncClient(base_url='http://portal:8000',timeout=6,trust_env=False) as c:
            async def call(method,path,kind,**kw):
                t=clock()
                code=0
                try:
                    r=await c.request(method,path,**kw)
                    code=r.status_code
                    if code not in ((303,) if kind=='login' else (200,201,204)):
                        raise ValueError()
                    if kind=='download' and r.content!=payload:
                        code=-1
                        raise ValueError()
                    return r
                except asyncio.CancelledError:
                    cancelled[kind]+=1
                    raise
                except (ValueError,httpx.HTTPError):
                    errors[f'{kind}:{code}']+=1
                    raise
                finally:
                    ms=(clock()-t)*1000
                    stats.append((ms,code))
                    durations[kind].append(ms)
            try:
                await call('POST','/login','login',data=dict(email=f'qa{i}@example.invalid',password=os.environ['QA_PASSWORD']))
                folder=(await call('POST','/api/files/folders','folder',json=dict(name='QA-'+os.environ['VUS']))).json()['id']
                u=(await call('POST','/api/uploads','init',json=dict(name='data.txt',parent_id=folder,size=len(payload)))).json()['id']
                await call('PUT','/api/uploads/'+u,'upload',headers={'upload-offset':'0'},content=payload)
                file=(await call('POST','/api/uploads/'+u+'/complete','complete')).json()['id']
                link=(await call('POST','/api/files/'+file+'/shares','share',json={})).json()['id']
                await call('DELETE','/api/shares/'+link,'unshare')
            except (ValueError,httpx.HTTPError):
                return
            j=0
            paths=[('/api/files','list'),('/api/files?q=data','search'),('/account/sessions','sessions'),('/api/files/'+file+'/download','download'),('/dashboard','dashboard')]
            while clock()<end:
                path,kind=paths[j%len(paths)]
                try: await call('GET',path,kind)
                except (ValueError,httpx.HTTPError): pass
                j+=1
                await asyncio.sleep(1)
    tasks=[asyncio.create_task(user(i)) for i in range(count)]
    prev=bad=0
    reason=''
    while clock()<end and not all(t.done() for t in tasks):
        await asyncio.sleep(min(60,max(0,end-clock())))
        window=stats[prev:]
        prev=len(stats)
        if not window: break
        bad=bad+1 if sorted(x[0] for x in window)[math.ceil(.95*len(window))-1]>2000 else 0
        if sum(code<=0 or code>=400 for _,code in window)>.01*len(window) or bad>=2:
            reason='error rate or latency'
            for t in tasks:t.cancel()
            break
    for result in await asyncio.gather(*tasks,return_exceptions=True):
        if isinstance(result,Exception): raise result
    elapsed=clock()-start
    values=sorted(ms for ms,_ in stats)
    print(json.dumps(dict(vus=count,seconds=round(elapsed,2),requests=len(stats),rps=round(len(stats)/elapsed,2),
        latency_ms=[round(values[math.ceil(len(values)*p)-1],2) for p in (.5,.95,.99)],
        errors=errors,cancelled=cancelled,status=collections.Counter(code for _,code in stats),stop=reason,
        operations={k:len(v) for k,v in durations.items()},
        KiBps={k:round(len(durations[k])*64/(sum(durations[k])/1000),2) for k in ('upload','download') if durations[k]})))
asyncio.run(run())
"""


def main(smoke):
    net = "cb-load-" + secrets.token_hex(5)
    env = dict(
        os.environ,
        QA_PASSWORD=secrets.token_hex(18),
        POSTGRES_PASSWORD=secrets.token_hex(20),
        SECRET_KEY=secrets.token_hex(32),
    )
    env["DATABASE_URL"] = (
        "postgresql+psycopg2://postgres:" + env["POSTGRES_PASSWORD"] + "@db/cloudbox_qa"
    )

    def docker(*args, stdin=None, timeout=90):
        return subprocess.check_output(
            ["docker", *args], text=True, env=env, input=stdin, timeout=timeout
        ).strip()

    docker("network", "create", "--internal", net)
    ids = []

    def start(name, *args):
        ids.append(
            docker(
                "run",
                "-d",
                "--pull=never",
                "--network",
                net,
                "--network-alias",
                name,
                "--name",
                net + "-" + name,
                "--cpus=2",
                "--memory=2g",
                *args,
            )
        )
        return ids[-1]

    def wait(cid, cmd):
        for _ in range(60):
            if (
                docker(
                    "exec",
                    cid,
                    "sh",
                    "-c",
                    cmd + " >/dev/null 2>&1 && echo ok || echo wait",
                )
                == "ok"
            ):
                return
            time.sleep(1)
        raise TimeoutError("not ready")

    try:
        db = start(
            "db",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=cloudbox_qa",
            "postgres:16-alpine",
        )
        wait(db, "pg_isready -h 127.0.0.1 -U postgres")
        app = start(
            "portal",
            "-e",
            "DATABASE_URL",
            "-e",
            "SECRET_KEY",
            "-e",
            "BASE_URL=http://portal:8000",
            "-e",
            "STORAGE_ROOT=/tmp",
            IMAGE,
        )
        wait(
            app,
            "python -c 'import httpx;httpx.get(\"http://127.0.0.1:8000/readyz\").raise_for_status()'",
        )
        docker("exec", "-i", "-e", "QA_PASSWORD", app, "python", "-", stdin=SEED)
        loader = start("loader", IMAGE, "sleep", "5400")
        for n, seconds in (
            [(5, 15)]
            if smoke
            else [
                (5, 180),
                (10, 300),
                (25, 300),
                (50, 600),
                (100, 600),
                (200, 600),
                (400, 600),
            ]
        ):
            print("stage", n, seconds, flush=True)
            proc = subprocess.Popen(
                [
                    "docker",
                    "exec",
                    "-i",
                    "-e",
                    "QA_PASSWORD",
                    "-e",
                    f"VUS={n}",
                    "-e",
                    f"SECONDS_QA={seconds}",
                    loader,
                    "python",
                    "-",
                ],
                env=env,
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
            proc.stdin.write(CLIENT)
            proc.stdin.close()
            samples = []
            high = None
            while proc.poll() is None:
                lines = docker(
                    "stats",
                    "--no-stream",
                    "--format",
                    "{{.CPUPerc}} {{.MemUsage}}",
                    db,
                    app,
                    loader,
                ).splitlines()
                connections = docker(
                    "exec",
                    db,
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "cloudbox_qa",
                    "-Atc",
                    "select count(*) from pg_stat_activity",
                )
                samples.append([int(time.time()), *lines, int(connections)])
                cpu = float(lines[0].split("%")[0]) / 2
                high = (high or time.monotonic()) if cpu > 85 else None
                if high and time.monotonic() - high > 180:
                    raise RuntimeError("DB CPU above 85% for 180s")
                try:
                    proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    pass
            if proc.returncode:
                raise RuntimeError("Load client failed")
            row = json.loads(proc.stdout.read())
            print(json.dumps(row), flush=True)
            if not smoke:
                with Path("infrastructure/aws/private/readiness-load.jsonl").open(
                    "a"
                ) as f:
                    f.write(json.dumps(dict(row, samples=samples)) + "\n")
            if row["stop"] or sum(row["errors"].values()) > 0.01 * row["requests"]:
                break
    finally:
        for cid in reversed(ids):
            docker("rm", "-fv", cid)
        docker("network", "rm", net)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    main(parser.parse_args().smoke)
