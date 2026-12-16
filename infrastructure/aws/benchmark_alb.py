"""Run on Origin with a disposable QA account file (mode 0600), from its home directory."""

import sys, time, json, datetime, statistics, concurrent.futures

sys.path.insert(0, "/opt/cloudbox/monitor")


def main():
    from cloudbox_ops import client

    a = client("autoscaling")
    g = "cloudbox-asg"
    lb = client("elbv2")
    tg = lb.describe_target_groups(Names=["cloudbox-tg"])["TargetGroups"][0][
        "TargetGroupArn"
    ]

    def group():
        return a.describe_auto_scaling_groups(AutoScalingGroupNames=[g])[
            "AutoScalingGroups"
        ][0]

    import requests
    from pathlib import Path

    email, pw = Path("qa-devices/account").read_text().split()
    base = (
        "http://"
        + lb.describe_load_balancers(Names=["cloudbox-alb"])["LoadBalancers"][0][
            "DNSName"
        ]
    )
    headers = {"Host": "cloudbox.rachiba.top", "Origin": "https://cloudbox.rachiba.top"}

    def login():
        r = requests.post(
            base + "/login",
            headers=headers,
            data=dict(email=email, password=pw),
            timeout=8,
            allow_redirects=False,
        )
        assert r.status_code == 303, r.status_code
        return {"session": r.cookies["session"]}

    if not email.startswith("cb-qa-") or not email.endswith("@example.invalid"):
        raise ValueError("QA account required")
    cookie = login()

    def req(method, path, **kw):
        return requests.request(
            method,
            base + path,
            headers=headers,
            cookies=cookie,
            allow_redirects=False,
            timeout=8,
            **kw,
        )

    rr = "round_robin"
    lor = "least_outstanding_requests"
    key = "load_balancing.algorithm.type"

    def routing(mode):
        lb.modify_target_group_attributes(
            TargetGroupArn=tg, Attributes=[dict(Key=key, Value=mode)]
        )
        assert (
            dict(
                (i["Key"], i["Value"])
                for i in lb.describe_target_group_attributes(TargetGroupArn=tg)[
                    "Attributes"
                ]
            )[key]
            == mode
        )

    def healthy():
        return sorted(
            x["Target"]["Id"]
            for x in lb.describe_target_health(TargetGroupArn=tg)[
                "TargetHealthDescriptions"
            ]
            if x["TargetHealth"]["State"] == "healthy"
        )

    def step(i):
        start = time.monotonic()
        kind = ["/dashboard", "/api/files", "/api/files?q=qa", "/account/sessions"][
            i % 4
        ]
        try:
            if i % 240 == 0:
                kind = "upload"
                r = req("POST", "/api/uploads", json=dict(name="qa.txt", size=64))
                assert r.status_code == 201
                path = "/api/uploads/" + r.json()["id"]
                try:
                    r = requests.put(
                        base + path,
                        headers={**headers, "upload-offset": "0"},
                        cookies=cookie,
                        data=b"a" * 64,
                        timeout=8,
                    )
                finally:
                    assert req("DELETE", path).status_code == 200
            else:
                r = req("GET", kind)
            code = r.status_code
        except Exception:
            code = 0
        return (kind, code, round(1000 * (time.monotonic() - start), 3))

    def summary(rows, elapsed):
        times = sorted(r[2] for r in rows)
        return dict(
            p50=statistics.median(times),
            p95=times[int(0.95 * len(times)) - 1],
            p99=times[int(0.99 * len(times)) - 1],
            errors=sum(r[1] != 200 for r in rows),
            rps=len(times) / elapsed,
        )

    ids = healthy()
    if len(ids) != 2 or group()["MinSize"] != 2 or not __debug__:
        raise RuntimeError("Require two healthy targets and Python assertions")
    allrows = {rr: [], lor: []}
    durations = {rr: 0, lor: 0}
    choice = rr
    try:
        for k, mode in enumerate([rr, lor, lor, rr, rr, lor]):
            routing(mode)
            time.sleep(12)
            assert healthy() == ids
            utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
            print("start", k, mode, utc, flush=True)
            start = time.monotonic()
            jobs = []
            with concurrent.futures.ThreadPoolExecutor(6) as pool:
                for batch in range(600):
                    time.sleep(max(0, start + batch - time.monotonic()))
                    if batch % 60 == 0:
                        assert healthy() == ids
                        assert sum(j.done() and j.result()[1] != 200 for j in jobs) < 5
                    jobs.extend(pool.submit(step, 4 * batch + i) for i in range(4))
                time.sleep(max(0, start + 600 - time.monotonic()))
            elapsed = time.monotonic() - start
            rows = [j.result() for j in jobs]
            assert healthy() == ids
            report = dict(
                mode=mode,
                start=utc,
                seconds=elapsed,
                instances=ids,
                **summary(rows, elapsed),
            )
            print(report, flush=True)
            Path(f"qa-devices/run-{k}.json").write_text(
                json.dumps(dict(report=report, rows=rows))
            )
            durations[mode] += elapsed
            allrows[mode].extend(rows)
        x, y = [summary(allrows[m], durations[m]) for m in (rr, lor)]
        if (
            y["p95"] <= x["p95"] * 0.9
            and y["rps"] >= x["rps"]
            and y["errors"] <= x["errors"]
        ):
            choice = lor
        print("aggregate", x, y, choice, flush=True)
    finally:
        try:
            routing(choice)
        finally:
            if len(healthy()) == 2:
                a.update_auto_scaling_group(
                    AutoScalingGroupName=g, MinSize=1, DesiredCapacity=1, MaxSize=2
                )


if __name__ == "__main__":
    main()
