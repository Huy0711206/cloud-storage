"""Exercise resumable multipart with synthetic data outside the production blob prefix."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from botocore.exceptions import ClientError
from uuid import uuid4
from cloudbox_ops import BUCKET, client

s3 = client("s3")
args = dict(Bucket=BUCKET, Key="cloudbox-qa/" + uuid4().hex)
chunks = [os.urandom(5 * 1024 * 1024) for _ in range(3)]
quota = sum(map(len, chunks))
upload = dict(args, UploadId=s3.create_multipart_upload(**args, ServerSideEncryption="AES256")["UploadId"])
version = None


def send(n):
    block = chunks[n-1]
    if sum(map(len, chunks[:n])) > quota:
        raise ValueError("QA quota exceeded")
    return s3.upload_part(**upload, PartNumber=n, Body=block,
                          ChecksumSHA256=b64encode(sha256(block).digest()).decode())


def download(_):
    return sha256(s3.get_object(**args, VersionId=version)["Body"].read()).digest()


try:
    chunks.append(b"x")
    try:
        send(4)
    except ValueError:
        print("QA over-quota part rejected before write")
    else:
        raise RuntimeError("quota guard failed")
    finally:
        chunks.pop()
    try:
        s3.upload_part(**upload, PartNumber=1, Body=b"corrupt",
                       ChecksumSHA256=b64encode(sha256(b"expected").digest()).decode())
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "BadDigest":
            raise
        print("S3 rejected incorrect checksum")
    else:
        raise RuntimeError("S3 accepted wrong digest")
    send(1)
    resumed = client("s3")
    first = resumed.list_parts(**upload)["Parts"]
    if len(first) != 1 or first[0]["Size"] != len(chunks[0]):
        raise RuntimeError("resume failed")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(send, [2, 3]))
    parts = resumed.list_parts(**upload)["Parts"]
    if sum(x["Size"] for x in parts) != quota:
        raise RuntimeError("size mismatch")
    manifest = [dict(PartNumber=x["PartNumber"], ETag=x["ETag"]) for x in parts]
    result = resumed.complete_multipart_upload(**upload, MultipartUpload={"Parts": manifest})
    version = result["VersionId"]
    expected = sha256(b"".join(chunks)).digest()
    with ThreadPoolExecutor(3) as pool:
        if not all(x == expected for x in pool.map(download, range(3))):
            raise RuntimeError("download mismatch")
    print("3 parts resumed, 3 concurrent SHA256 downloads passed", quota)
finally:
    if version:
        s3.delete_object(**args, VersionId=version)
    else:
        s3.abort_multipart_upload(**upload)
