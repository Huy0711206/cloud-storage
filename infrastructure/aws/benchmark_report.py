"""Collect per-instance 1-minute CPU for completed ALB benchmark runs."""
import json
from datetime import datetime, timedelta
from pathlib import Path
import statistics


def collect(root, cw):
    reports = []
    for path in sorted(root.glob("run-*.json")):
        data = json.loads(path.read_text())
        report = data["report"]
        if len(data["rows"]) != 2400 or report["seconds"] < 600:
            raise ValueError("Incomplete benchmark")
        start = datetime.fromisoformat(report["start"])
        minute = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
        end = (start + timedelta(seconds=report["seconds"])).replace(second=0, microsecond=0)
        report["cpu"] = {}
        for instance in report["instances"]:
            points = cw.get_metric_statistics(
                Namespace="AWS/EC2", MetricName="CPUUtilization",
                Dimensions=[{"Name": "InstanceId", "Value": instance}],
                StartTime=minute, EndTime=end, Period=60, Statistics=["Average"]
            )["Datapoints"]
            values = [p["Average"] for p in points]
            report["cpu"][instance] = dict(minutes=len(values),
                average=round(statistics.mean(values), 3) if values else None,
                peak=round(max(values), 3) if values else None)
        reports.append(report)
    return reports


if __name__ == "__main__":
    import boto3
    print(json.dumps(collect(Path("qa-devices"), boto3.client("cloudwatch", region_name="us-east-1")), indent=2))
