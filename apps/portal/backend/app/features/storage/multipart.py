"""Session state is durable across app instances. Never persist signed URLs."""
import base64
import hashlib
import os
from uuid import uuid4

from botocore.exceptions import ClientError
from . import blobs
from .native_models import Transfer, TransferPart
from .native_service import StorageError


def check(condition):
    if not condition:
        raise StorageError(409, "Phần tải lên không khớp với phiên hiện tại.")


def checksum(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def begin(db, row):
    if os.getenv("CLOUDBOX_MULTIPART") != "1":
        return None
    store = blobs.get_store()
    if not isinstance(store, blobs.S3BlobStore):
        raise StorageError(503, "Thiếu cấu hình S3.")
    size = max(8 * blobs.BLOCK, (row.size + 9999) // 10000)
    tid = None
    if row.size > size:
        tid = store.client.create_multipart_upload(**store._args(row.id),
            ChecksumAlgorithm="SHA256", ServerSideEncryption="AES256")["UploadId"]
    transfer = Transfer(id=row.id, multipart=tid, part_size=size)
    db.add(transfer)
    db.flush()
    return transfer


def remote_parts(store, transfer):
    if not transfer.multipart:
        try:
            head = store.client.head_object(**store._args(transfer.id), ChecksumMode="ENABLED")
        except ClientError as e:
            if e.response["ResponseMetadata"]["HTTPStatusCode"] == 404:
                return {}
            raise
        return {1: dict(Size=head["ContentLength"], ETag=head["ETag"],
                        **{k:head[k] for k in ("ChecksumSHA256",) if k in head})}
    pages = store.client.get_paginator("list_parts").paginate(
        **store._args(transfer.id), UploadId=transfer.multipart)
    return {p["PartNumber"]: p for page in pages for p in page.get("Parts", [])}


def part(db, row, transfer, number, digest):
    remaining = row.size - (number-1)*transfer.part_size
    check(1 <= number <= 10000 and remaining > 0)
    try:
        valid = len(base64.b64decode(digest, validate=True)) == 32
    except (ValueError, TypeError):
        valid = False
    check(valid)
    p = db.get(TransferPart, (row.id, number))
    if p:
        check(p.checksum == digest)
    else:
        p = TransferPart(session=row.id, number=number, checksum=digest,
                         size=min(remaining, transfer.part_size))
        db.add(p)
        db.flush()
    return p


def params(store, t, p):
    args = dict(**store._args(t.id), ContentLength=p.size, ChecksumSHA256=p.checksum)
    if t.multipart:
        return "upload_part", dict(**args, UploadId=t.multipart, PartNumber=p.number)
    return "put_object", dict(**args, IfNoneMatch="*")


def write(store, t, p, data):
    check(len(data) == p.size and checksum(data) == p.checksum)
    op, args = params(store, t, p)
    try:
        p.etag = getattr(store.client, op)(**args, Body=data)["ETag"]
    except ClientError as exc:
        if t.multipart or exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
            raise
        existing = remote_parts(store, t)[1]
        check(existing["ChecksumSHA256"] == p.checksum and existing["Size"] == p.size)
        p.etag = existing["ETag"]


def append(db, row, t, data):
    store = blobs.get_store()
    if t.mode == "direct":
        number = row.received // t.part_size + 1
        p = part(db, row, t, number, checksum(data))
        write(store, t, p, data)
        return
    if not data:
        return
    number = row.received // t.part_size + 1
    pending = row.received % t.part_size
    if pending:
        check(t.tail)
        tail = store.client.get_object(Bucket=store.bucket, Key=t.tail)["Body"].read()
        check(len(tail) == pending and t.tail.endswith(checksum_hex(tail)))
        data = tail + data
    t.tail = None
    while data:
        length = min(t.part_size, row.size - (number-1)*t.part_size)
        if len(data) < length:
            # A new immutable tail keeps the last committed offset valid after rollback.
            t.tail = f"upload-staging/{row.id}/{uuid4().hex}-{checksum_hex(data)}"
            store.client.put_object(Bucket=store.bucket, Key=t.tail, Body=data,
                                    ChecksumSHA256=checksum(data), ServerSideEncryption="AES256")
            break
        block, data = data[:length], data[length:]
        write(store, t, part(db, row, t, number, checksum(block)), block)
        number += 1


def checksum_hex(data):
    return hashlib.sha256(data).hexdigest()


def sync(db, row, t):
    store = blobs.get_store()
    known = db.query(TransferPart).filter_by(session=row.id).order_by(TransferPart.number).all()
    try:
        actual = remote_parts(store, t)
    except ClientError as e:
        if e.response["Error"]["Code"] != "NoSuchUpload" or store.size(row.id) != row.size:
            raise
        check(row.received == row.size)
        return [p.number for p in known if p.etag]
    done = []
    received = 0
    for p in known:
        item = actual.get(p.number)
        if not item:
            p.etag = None
            continue
        check(item["Size"] == p.size and item.get("ChecksumSHA256", p.checksum) == p.checksum)
        p.etag = item["ETag"]
        done.append(p.number)
        if received == (p.number-1)*t.part_size:
            received += p.size
    row.received = received
    db.flush()
    return done


def finish(db, row, t):
    store = blobs.get_store()
    parts = db.query(TransferPart).filter_by(session=row.id).order_by(TransferPart.number).all()
    check(sum(p.size for p in parts) == row.size and all(p.etag for p in parts))
    if store.size(row.id) is None:
        if not row.size:
            store.client.put_object(**store._args(row.id), Body=b"", IfNoneMatch="*")
        elif t.multipart:
            manifest = [dict(PartNumber=p.number, ETag=p.etag, ChecksumSHA256=p.checksum) for p in parts]
            store.client.complete_multipart_upload(**store._args(row.id), UploadId=t.multipart,
                MultipartUpload={"Parts": manifest}, IfNoneMatch="*")
    check(store.size(row.id) == row.size)
    digest = hashlib.sha256()
    with store.open(row.id) as stream:
        for p in parts:
            block = stream.read(p.size)
            check(len(block) == p.size and checksum(block) == p.checksum)
            digest.update(block)
        check(not stream.read(1))
    return digest.hexdigest()


def cleanup(db, key):
    t = db.get(Transfer, key)
    if not t:
        return False
    store = blobs.get_store()
    if t.multipart:
        try:
            store.client.abort_multipart_upload(**store._args(key), UploadId=t.multipart)
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "NoSuchUpload":
                raise
    db.query(TransferPart).filter_by(session=key).delete()
    db.delete(t)
    return True
