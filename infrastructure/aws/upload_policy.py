"""Apply only the CloudBox origin rule and staging expiry; preserve unrelated rules."""
from cloudbox_ops import BUCKET, client
from botocore.exceptions import ClientError

s3 = client("s3")
args = {"Bucket": BUCKET}
if s3.get_bucket_versioning(**args).get("Status") != "Enabled":
    raise RuntimeError("Versioning required")
try:
    cors = s3.get_bucket_cors(**args)["CORSRules"]
except ClientError as exc:
    if exc.response["Error"]["Code"] != "NoSuchCORSConfiguration":
        raise
    cors = []
rules = s3.get_bucket_lifecycle_configuration(**args)["Rules"]
origin = dict(ID="CloudBoxSignedParts", AllowedOrigins=["https://cloudbox.rachiba.top"],
              AllowedMethods=["PUT"], AllowedHeaders=["content-type", "if-none-match",
              "x-amz-checksum-sha256"], ExposeHeaders=["ETag", "x-amz-checksum-sha256"],
              MaxAgeSeconds=600)
expiry = dict(ID="CloudBoxStaging", Status="Enabled", Filter={"Prefix": "upload-staging/"},
              Expiration={"Days": 2})
if not any(r.get("ID")==expiry["ID"] for r in rules):
    s3.put_bucket_lifecycle_configuration(**args, LifecycleConfiguration={"Rules": rules+[expiry]})
if not any(r.get("ID")==origin["ID"] for r in cors):
    s3.put_bucket_cors(**args, CORSConfiguration={"CORSRules": cors+[origin]})
print([r.get("ID") for r in s3.get_bucket_lifecycle_configuration(**args)["Rules"]])
print(s3.get_bucket_cors(**args)["CORSRules"])
