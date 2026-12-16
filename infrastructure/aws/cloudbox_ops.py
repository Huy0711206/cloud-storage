"""Run with the CloudBox origin role. No credentials in arguments or output."""
import boto3
from botocore.exceptions import ClientError
import json


import os
from pathlib import Path

REGION = "us-east-1"


def bucket_name():
    if os.environ.get("CLOUDBOX_BUCKET"):
        return os.environ["CLOUDBOX_BUCKET"]
    lines = Path("/opt/cloudbox/private/portal.env").read_text().splitlines()
    return next(s.split("=", 1)[1].strip() for s in lines if s.startswith("S3_BUCKET="))


BUCKET = bucket_name()


def client(service):
    return boto3.client(service, region_name=REGION)


def protect():
    s = client("s3")
    args = dict(Bucket=BUCKET)
    if not all(s.get_public_access_block(**args)["PublicAccessBlockConfiguration"].values()):
        raise RuntimeError("Review public access block")
    try:
        rules = s.get_bucket_lifecycle_configuration(**args)["Rules"]
    except ClientError as e:
        if e.response["Error"]["Code"] != "NoSuchLifecycleConfiguration":
            raise
        rules = []
    if s.get_bucket_versioning(**args).get("Status") != "Enabled":
        s.put_bucket_versioning(**args, VersioningConfiguration={"Status": "Enabled"})
    print("Versioning", s.get_bucket_versioning(**args)["Status"])
    if not rules:
        rule = dict(ID="CloudBoxHistory", Filter={"Prefix": ""}, Status="Enabled",
                    AbortIncompleteMultipartUpload={"DaysAfterInitiation": 7},
                    NoncurrentVersionExpiration={"NoncurrentDays": 30})
        s.put_bucket_lifecycle_configuration(**args, LifecycleConfiguration={"Rules": [rule]})
    print(s.get_bucket_lifecycle_configuration(**args)["Rules"])


def monitor():
    cw = client("cloudwatch")
    elb = client("elbv2")
    tg = elb.describe_target_groups(Names=["cloudbox-tg"])["TargetGroups"][0]
    lb = tg["LoadBalancerArns"][0].split("loadbalancer/")[1]
    if not lb.startswith("app/cloudbox-alb/"):
        raise RuntimeError("Unexpected ALB")
    base = dict(LoadBalancer=lb)
    target = dict(base, TargetGroup=tg["TargetGroupArn"].split(":")[-1])
    actions = []
    try:
        actions.append(client("sns").create_topic(Name="cloudbox-operations")["TopicArn"])
        print("SNS subscribers", len(client("sns").list_subscriptions_by_topic(
            TopicArn=actions[0])["Subscriptions"]))
    except ClientError as e:
        print("SNS", e.response["Error"]["Code"])
    widgets = []

    def add(metric, dims, stat, threshold, periods, ns="AWS/ApplicationELB", low=False):
        index = len(widgets)
        dimensions = [dict(Name=k, Value=v) for k, v in dims.items()]
        props = dict(region=REGION, title=metric, period=60, stat=stat,
                     metrics=[[ns, metric, *sum(map(list, dims.items()), [])]])
        widgets.append(dict(type="metric", x=index % 2 * 12, y=index // 2 * 6,
                            width=12, height=6, properties=props))
        if threshold is None:
            return
        stats = {"ExtendedStatistic": stat} if stat == "p95" else {"Statistic": stat}
        cw.put_metric_alarm(AlarmName="CloudBox-" + metric, Namespace=ns, MetricName=metric,
                            Dimensions=dimensions, Threshold=threshold, EvaluationPeriods=periods,
                            Period=300 if stat == "Sum" else 60, AlarmActions=actions,
                            TreatMissingData="breaching" if low or ns == "CloudBox" else "notBreaching",
                            ComparisonOperator="LessThanThreshold" if low else "GreaterThanThreshold",
                            **stats)

    add("HealthyHostCount", target, "Maximum", 1, 2, low=True)
    add("HTTPCode_ELB_5XX_Count", base, "Sum", 4, 1)
    add("HTTPCode_Target_5XX_Count", base, "Sum", 4, 1)
    add("TargetResponseTime", base, "p95", 2, 3)
    add("RequestCount", base, "Sum", None, 1)
    add("CPUUtilization", dict(AutoScalingGroupName="cloudbox-asg"), "Average", 80, 5, "AWS/EC2")
    for name, limit in {"OriginMemory": 85, "OriginDisk": 80, "ReplicationLag": 60,
                        "BackupHours": 26, "PublicDown": 0, "HADegraded": 0}.items():
        add(name, {}, "Maximum", limit, 3, "CloudBox")
    add("ASGLaunchAttempts", {}, "Maximum", 2, 1, "CloudBox")
    result = cw.put_dashboard(DashboardName="CloudBox", DashboardBody=json.dumps(dict(widgets=widgets)))
    print("dashboard", result["DashboardValidationMessages"])
    print("alarms", len(cw.describe_alarms(AlarmNamePrefix="CloudBox-")["MetricAlarms"]))


if __name__ == "__main__":
    for operation in (protect, monitor):
        try:
            operation()
        except ClientError as error:
            print(error.operation_name, error.response["Error"]["Code"])
            raise
