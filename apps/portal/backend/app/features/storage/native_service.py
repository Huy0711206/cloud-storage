"""Native storage operations. Mutations serialize on the owning User row in PostgreSQL."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import re
import threading
import unicodedata

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.models import User, Plan, utcnow
from .native_models import FileNode, FileShare, QuotaTrash, StorageGarbage, UploadSession, identifier
from .workspace_models import FileFavorite
from .migration_models import FileVersion

CHUNK_SIZE = 8 * 1024 * 1024
_owner_locks: dict[int, threading.RLock] = {}
_lock_map_guard = threading.Lock()


class StorageError(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def storage_root() -> Path:
    return Path(os.environ.get("STORAGE_ROOT", "/data/cloudbox")).resolve()


def blob_path(key: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", key or ""):
        raise StorageError(400, "Mã tệp không hợp lệ.")
    return storage_root() / "blobs" / key[:2] / key


def upload_path(key: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", key or ""):
        raise StorageError(400, "Mã phiên tải lên không hợp lệ.")
    return storage_root() / "uploads" / key


@contextmanager
def owner_lock(db: Session, owner_id: int, actor_id: int | None = None):
    # Stable ordering protects a team actor and sponsor without cross-team deadlocks.
    ids = sorted({owner_id, actor_id if actor_id is not None else owner_id})
    with _lock_map_guard:
        locks = [_owner_locks.setdefault(key, threading.RLock()) for key in ids]
    with ExitStack() as stack:
        for lock in locks:
            stack.enter_context(lock)
        try:
            owners = {key: lock_owner(db,key) for key in ids}
            yield owners
        except Exception:
            db.rollback()
            raise


@contextmanager
def owner_guard(db: Session, owner_id: int, actor_id: int | None = None):
    with owner_lock(db,owner_id,actor_id) as owners:
        if any(not owner.is_active or not owner.is_verified for owner in owners.values()):
            raise StorageError(403, "Tài khoản chưa được xác minh hoặc đã bị khóa.")
        yield


def lock_owner(db: Session, owner_id: int) -> User:
    user = db.query(User).filter_by(id=owner_id).populate_existing().with_for_update().first()
    if not user:
        raise StorageError(401, "Vui lòng đăng nhập.")
    db.expire(user, ["plan"])
    if user.plan_id is not None:
        db.query(Plan).filter_by(id=user.plan_id).populate_existing().first()
    return user


def valid_name(value: str) -> str:
    name = unicodedata.normalize("NFC", value.strip())
    if not name or len(name) > 255 or name in (".", "..") or any(c in name for c in "/\\\x00") or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise StorageError(400, "Tên phải có 1–255 ký tự, không chứa dấu phân cách đường dẫn hoặc ký tự điều khiển.")
    return name


def owned_node(db: Session, owner_id: int, node_id: str, deleted: bool = False) -> FileNode:
    n = db.query(FileNode).filter_by(id=node_id, owner_id=owner_id).populate_existing().first()
    if not n or (not deleted and n.deleted_at is not None):
        raise StorageError(404, "Không tìm thấy tệp hoặc thư mục.")
    return n


def parent_folder(db: Session, owner_id: int, parent_id: str | None):
    if parent_id:
        n = owned_node(db, owner_id, parent_id)
        if not n.is_folder:
            raise StorageError(400, "Vị trí đích phải là thư mục.")
        return n
    return None


def assert_available(db: Session, owner_id: int, parent_id: str | None, name: str, excluding: str | None = None):
    q = db.query(FileNode).filter_by(owner_id=owner_id, parent_id=parent_id, name=name).filter(FileNode.deleted_at.is_(None))
    if excluding:
        q = q.filter(FileNode.id != excluding)
    if q.first():
        raise StorageError(409, "Đã có tệp hoặc thư mục cùng tên tại vị trí này.")


def quota_usage(db: Session, user: User) -> dict:
    used = int(db.query(func.coalesce(func.sum(FileNode.size), 0)).filter_by(owner_id=user.id, is_folder=False).scalar() or 0)
    versions = int(db.query(func.coalesce(func.sum(FileVersion.size), 0)).filter(FileVersion.owner_id==user.id,FileVersion.blob_key.is_not(None)).scalar() or 0)
    held = (db.query(func.coalesce(func.sum(FileNode.size), 0)).join(QuotaTrash)
            .filter(FileNode.owner_id == user.id, FileNode.deleted_at.is_not(None)).scalar())
    used += versions - int(held)

    reserved = int(db.query(func.coalesce(func.sum(UploadSession.size), 0)).filter_by(owner_id=user.id, state="pending").filter(UploadSession.expires_at > utcnow()).scalar() or 0)
    from app.features.billing.entitlements import effective_plan
    plan = effective_plan(user)
    free = db.query(Plan).filter_by(code="free").populate_existing().first() if not plan else None
    total = int(plan.quota_gb if plan else ((free.quota_gb if free else 1) if user.plan or user.role=="admin" else 0)) * 1024**3
    return {"recovery_bytes": int(held), "used": used, "total": total, "reserved": reserved, "available": max(0, total-used-reserved), "percent": min(100, round(100 * used/total)) if total else 0, "trash_counts": True,"versions_counts":True,"versions_used":versions}


def serialize_node(node: FileNode) -> dict:
    return {"id": node.id, "name": node.name, "is_folder": node.is_folder, "parent_id": node.parent_id,
            "size": node.size, "modified_at": node.modified_at.isoformat()+"Z", "deleted_at": node.deleted_at.isoformat()+"Z" if node.deleted_at else None,
            "mime_type": node.mime_type, "sha256": node.sha256}


def descendants(db: Session, node: FileNode, include_deleted: bool = False) -> list[FileNode]:
    result, frontier, seen = [node], [node.id], {node.id}
    while frontier:
        q = db.query(FileNode).filter(FileNode.owner_id == node.owner_id, FileNode.parent_id.in_(frontier))
        if not include_deleted:
            q = q.filter(FileNode.deleted_at.is_(None))
        children = [n for n in q.populate_existing().all() if n.id not in seen]
        seen.update(n.id for n in children)
        result.extend(children)
        frontier = [n.id for n in children]
    return result


def ancestor_nodes(db: Session, owner_id: int, parent_id: str | None) -> list[dict]:
    result, seen = [], set()
    while parent_id:
        if parent_id in seen:
            raise StorageError(409, "Cấu trúc thư mục không hợp lệ.")
        seen.add(parent_id)
        n = owned_node(db, owner_id, parent_id)
        result.append({"id": n.id, "name": n.name})
        parent_id = n.parent_id
    return list(reversed(result))


def list_nodes(db: Session, user: User, parent_id: str | None, search: str = "", trash: bool = False,
               sort: str = "name", offset: int = 0, limit: int = 200, *, favorites=False, kind="all",
               modified_days=None, min_size=None):
    from .access import fresh_user, scoped_parent, team_node_ids
    from .discovery import filter_nodes, parent_locations
    user = fresh_user(db,user.id)
    scoped_parent(db,user,None,parent_id)
    q = db.query(FileNode).filter_by(owner_id=user.id)
    hidden = team_node_ids(db,user.id)
    if hidden:q=q.filter(FileNode.id.notin_(hidden))
    finding = bool(search or favorites or kind != "all" or modified_days or min_size is not None)
    stars = db.query(FileFavorite.node_id).filter_by(user_id=user.id)
    if trash:
        q = q.filter(FileNode.deleted_at.is_not(None), FileNode.trash_root_id == FileNode.id)
    else:
        q = q.filter(FileNode.deleted_at.is_(None))
        if favorites:
            q = q.filter(FileNode.id.in_(stars.statement))
        if not finding:
            q = q.filter(FileNode.parent_id == parent_id)
        q = filter_nodes(q, kind, modified_days, min_size)
    if search:
        q = q.filter(FileNode.name.ilike("%"+search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")+"%", escape="\\"))
    order = {"name": FileNode.name.asc(), "name_desc": FileNode.name.desc(), "size": FileNode.size.desc(), "modified": FileNode.modified_at.desc()}.get(sort, FileNode.name.asc())
    offset=max(0,offset);limit=min(500,max(1,limit));count=q.count()
    nodes = q.order_by(FileNode.is_folder.desc(), order, FileNode.id).offset(offset).limit(limit).all()
    next_offset=offset+len(nodes)
    items = [serialize_node(node) for node in nodes]
    if trash and nodes:
        deadlines = {row.node_id: row.restore_until for row in db.query(QuotaTrash).filter(
            QuotaTrash.owner_id == user.id, QuotaTrash.node_id.in_([node.id for node in nodes]))}
        for item in items:
            if item["id"] in deadlines:
                item["restore_until"] = deadlines[item["id"]].isoformat() + "Z"
    if not trash and nodes:
        starred = {row[0] for row in stars.filter(FileFavorite.node_id.in_([node.id for node in nodes]))}
        locations = parent_locations(db, user.id, nodes) if finding else {}
        for item in items:
            item["starred"] = item["id"] in starred
            if finding:
                item["location"] = locations[item["id"]]
    return {"items": items, "ancestors": ancestor_nodes(db,user.id,parent_id), "usage": quota_usage(db,user), "limit":limit,"offset":offset,"has_more":next_offset<count,"next_offset":next_offset if next_offset<count else None,"total_count":count}


def create_folder(db: Session, user: User, name: str, parent_id: str | None, *, team_id: str | None = None):
    from .access import scope_guard, scoped_node, scoped_parent
    from .team_activity import record_activity
    actor = user
    with scope_guard(db,user,team_id=team_id,write=True) as (user,team,_):
        name = valid_name(name)
        parent_id = scoped_parent(db,user,team,parent_id)
        assert_available(db,user.id,parent_id,name)
        n = FileNode(owner_id=user.id,parent_id=parent_id,name=name,is_folder=True)
        db.add(n)
        record_activity(db, team, actor, "folder", n)
        db.commit()
        return serialize_node(n)


def update_node(db: Session, user: User, node_id: str, changes: dict, *, team_id: str | None = None):
    from .access import scope_guard, scoped_node
    from .team_activity import record_activity
    actor = user
    with scope_guard(db,user,team_id=team_id,write=True) as (user,team,_):
        n = scoped_node(db,user,team,node_id,mutable=True)
        old_name, old_parent = n.name, n.parent_id
        _update_scoped_node(db, user, team, n, changes)
        if n.name != old_name:
            record_activity(db, team, actor, "rename", n)
        if n.parent_id != old_parent:
            record_activity(db, team, actor, "move", n)
        db.commit()
        return serialize_node(n)


def _update_scoped_node(db, user, team, node, changes):
    from .access import scoped_parent
    name = valid_name(changes.get("name", node.name))
    parent = scoped_parent(db, user, team, changes.get("parent_id", node.parent_id))
    if parent in {child.id for child in descendants(db, node, True)}:
        raise StorageError(409, "Không thể di chuyển thư mục vào chính nó hoặc thư mục con.")
    assert_available(db, user.id, parent, name, node.id)
    node.name, node.parent_id, node.modified_at = name, parent, utcnow()


def trash_node(db: Session, user: User, node_id: str, *, team_id: str | None = None):
    from .access import scope_guard, scoped_node
    from .team_activity import record_activity
    actor = user
    with scope_guard(db,user,team_id=team_id,write=True) as (user,team,_):
        n = scoped_node(db,user,team,node_id,mutable=True)
        _trash_scoped_node(db, n)
        record_activity(db, team, actor, "trash", n)
        db.commit()
        return {"ok":True,"usage":quota_usage(db,user)}


def _trash_scoped_node(db, node):
    now = utcnow()
    for child in descendants(db, node):
        child.deleted_at, child.trash_root_id = now, node.id


def restore_node(db: Session, user: User, node_id: str, *, team_id: str | None = None, automatic=False):
    from .access import scope_guard, scoped_node, scoped_parent
    from .team_activity import record_activity
    actor = user
    with scope_guard(db,user,team_id=team_id,write=True) as (user,team,_):
        n = scoped_node(db,user,team,node_id,True,mutable=True)
        if not n.deleted_at or n.trash_root_id != n.id:
            raise StorageError(409,"Hãy khôi phục thư mục gốc trong thùng rác.")
        if n.parent_id:
            p = db.query(FileNode).filter_by(id=n.parent_id).populate_existing().first()
            if not p or p.deleted_at:
                n.parent_id = team.root_id if team else None
        n.parent_id = scoped_parent(db,user,team,n.parent_id)
        held = db.get(QuotaTrash, n.id)
        if automatic and (not held or held.owner_id != user.id or held.moved_at != n.deleted_at):
            raise StorageError(409, "Tệp không còn thuộc diện tự động khôi phục.")
        if held:
            if held.restore_until <= utcnow() and held.warned_at:
                raise StorageError(409, "Đã hết hạn khôi phục.")
            if n.size > quota_usage(db, user)["available"]:
                raise StorageError(409, "Không đủ dung lượng để khôi phục tệp này.")
            original = n.name
            suffix = 1
            while db.query(FileNode).filter_by(owner_id=user.id, parent_id=n.parent_id,
                                                name=n.name, deleted_at=None).first():
                n.name = f"{original[:210]} (khôi phục {suffix})"
                suffix += 1
            db.delete(held)
        assert_available(db,user.id,n.parent_id,n.name,n.id)
        for child in db.query(FileNode).filter_by(owner_id=user.id,trash_root_id=n.id).all():
            child.deleted_at = child.trash_root_id = None
            child.modified_at = utcnow()
        record_activity(db, team, actor, "restore", n)
        db.commit()
        return serialize_node(n)


def collect_garbage(db: Session, limit: int = 100) -> int:
    """Retry committed deletion jobs. Never visits the retained Nextcloud source."""
    from .blobs import get_store
    from botocore.exceptions import BotoCoreError, ClientError
    count=0
    for job in db.query(StorageGarbage).order_by(StorageGarbage.created_at).limit(limit).with_for_update(skip_locked=True).all():
        try:
            if job.kind=="upload":
                from .multipart import cleanup
                if not cleanup(db, job.object_key):
                    upload_path(job.object_key).unlink(missing_ok=True)
            elif job.kind=="blob":
                # Fail closed if a reference exists; a bad job must never erase live bytes.
                if db.query(FileNode).filter_by(blob_key=job.object_key).first() or db.query(FileVersion).filter_by(blob_key=job.object_key).first():continue
                get_store().delete(job.object_key)
            else:continue
        except (OSError, BotoCoreError, ClientError):continue
        db.delete(job);count+=1
    db.commit()
    return count


def purge_node(db: Session, user: User, node_id: str, confirm_id: str, *, team_id: str | None = None, expired_only=False):
    if confirm_id!=node_id:raise StorageError(400,"Vui lòng xác nhận đúng mục cần xóa vĩnh viễn.")
    from .access import scope_guard, scoped_node
    from .team_activity import record_activity
    from .version_models import ReplacementUpload
    actor = user
    with scope_guard(db,user,team_id=team_id,write=True) as (user,team,_):
        if team and actor.id != team.owner_id:
            raise StorageError(403, "Chỉ chủ nhóm được xóa vĩnh viễn.")
        root=scoped_node(db,user,team,node_id,True,mutable=True)
        if not root.deleted_at or root.trash_root_id!=root.id:raise StorageError(409,"Chỉ có thể xóa vĩnh viễn mục gốc trong thùng rác.")
        if expired_only:
            entry = db.get(QuotaTrash, root.id)
            if (not entry or not entry.warned_at or entry.owner_id != user.id or root.is_folder
                    or entry.moved_at != root.deleted_at or entry.restore_until > utcnow()):
                return
        nodes=descendants(db,root,True)
        if team and root.is_folder:
            # A child trashed earlier is a separate entry, outside this confirmation.
            selected = {n.id for n in nodes if n.trash_root_id == root.id and n.deleted_at}
            for child in nodes:
                if child.parent_id in selected and child.id not in selected:
                    if not child.deleted_at or child.trash_root_id != child.id:
                        raise StorageError(409, "Nội dung thư mục đã thay đổi. Hãy tải lại thùng rác.")
                    child.parent_id = team.root_id
            nodes = [n for n in nodes if n.id in selected]
        ids={n.id for n in nodes}
        if root.is_folder and db.query(QuotaTrash).filter(QuotaTrash.node_id.in_(ids)).first():
            raise StorageError(409, "Hãy xử lý tệp đang được giữ để khôi phục trước khi xóa thư mục.")
        keys={n.blob_key for n in nodes if n.blob_key}
        versions=db.query(FileVersion).filter(FileVersion.owner_id==user.id,FileVersion.node_id.in_(ids)).all()
        keys.update(v.blob_key for v in versions if v.blob_key)
        # Replacing one file reserves space even if its parent folder survives.
        replacements = db.query(ReplacementUpload.upload_id).filter(ReplacementUpload.node_id.in_(ids))
        uploads = db.query(UploadSession).filter(
            UploadSession.owner_id == user.id,
            UploadSession.parent_id.in_(ids) |
            ((UploadSession.state == "pending") & UploadSession.id.in_(replacements)),
        ).with_for_update().all()
        cleanup_keys = set(keys)
        for upload in uploads:
            if upload.state=="pending":
                cleanup_keys.add(upload.id)
                upload.state="aborted"
                db.add(StorageGarbage(kind="upload",object_key=upload.id))
                db.add(StorageGarbage(kind="blob",object_key=upload.id))
            if upload.parent_id in ids:
                upload.parent_id=None
        record_activity(db, team, actor, "purge", root)
        db.flush()
        db.query(QuotaTrash).filter(QuotaTrash.owner_id == user.id, QuotaTrash.node_id.in_(ids)).delete(synchronize_session=False)
        db.query(FileShare).filter(FileShare.owner_id==user.id,FileShare.node_id.in_(ids)).delete(synchronize_session=False)
        db.query(FileVersion).filter(FileVersion.owner_id==user.id,FileVersion.node_id.in_(ids)).delete(synchronize_session=False)
        db.query(FileFavorite).filter(FileFavorite.node_id.in_(ids)).delete(synchronize_session=False)
        # A single statement permits PostgreSQL to check self-FKs after all subtree rows are removed.
        db.query(FileNode).filter(FileNode.owner_id==user.id,FileNode.id.in_(ids)).delete(synchronize_session=False)
        for key in keys:db.add(StorageGarbage(kind="blob",object_key=key))
        db.commit()
    collect_garbage(db,max(100,len(keys)+len(uploads)*2))
    pending = db.query(StorageGarbage.id).filter(StorageGarbage.object_key.in_(cleanup_keys)).first()
    return {"ok":True,"purged_count":len(ids),"cleanup_pending":pending is not None,"usage":quota_usage(db,user)}


def expire_uploads(db: Session, owner_id: int | None = None) -> int:
    from .blobs import get_store
    q=db.query(UploadSession).filter(UploadSession.state=="pending", UploadSession.expires_at<=utcnow())
    if owner_id is not None:q=q.filter_by(owner_id=owner_id)
    rows=q.with_for_update().all()
    for upload in rows:
        upload.state="expired"
        from .multipart import Transfer
        if db.get(Transfer, upload.id):
            db.add_all([StorageGarbage(kind="upload", object_key=upload.id),
                        StorageGarbage(kind="blob", object_key=upload.id)])
        else:
            upload_path(upload.id).unlink(missing_ok=True)
            get_store().delete(upload.id)
    db.flush()
    return len(rows)


# Compatibility interface: all scopes execute the same lifecycle implementation.
def start_upload(db, user, name, parent_id, size, replace_node_id=None, *, team_id=None, request_token=None):
    from .uploads import start_upload as operation
    return operation(db,user,name,parent_id,size,replace_node_id,team_id=team_id,request_token=request_token)


def append_chunk(db, user, upload_id, data, offset, *, team_id=None, request_token=None):
    from .uploads import append_chunk as operation
    return operation(db,user,upload_id,data,offset,team_id=team_id,request_token=request_token)


def finish_upload(db, user, upload_id, *, team_id=None, request_token=None):
    from .uploads import finish_upload as operation
    return operation(db,user,upload_id,team_id=team_id,request_token=request_token)


def abort_upload(db, user, upload_id, *, team_id=None, request_token=None):
    from .uploads import abort_upload as operation
    return operation(db,user,upload_id,team_id=team_id,request_token=request_token)


def create_share(db:Session,user:User,node_id:str,expires_at=None,password=None):
    from .share_service import create
    return create(db,user,node_id,expires_at,password)


def list_shares(db:Session,user:User,node_id:str):
    from .access import personal_node, fresh_user
    user=fresh_user(db,user.id)
    personal_node(db,user,node_id)
    from .share_service import metadata
    return [{**metadata(db,user,s),"id":s.id,"created_at":s.created_at.isoformat()+"Z","revoked":s.revoked_at is not None,"permission":"read"} for s in db.query(FileShare).filter_by(owner_id=user.id,node_id=node_id).order_by(FileShare.created_at.desc()).all()]


def all_shares(db:Session,user:User):
    from .access import fresh_user, team_node_ids
    user=fresh_user(db,user.id)
    hidden=team_node_ids(db,user.id)
    from .share_service import metadata
    return {"items":[{**metadata(db,user,share),"id":share.id,"file_id":node.id,"name":node.name,"is_folder":node.is_folder,"created_at":share.created_at.isoformat()+"Z","permission":"read","revoked":share.revoked_at is not None}
                     for share,node in db.query(FileShare,FileNode).join(FileNode,FileShare.node_id==FileNode.id).filter(FileShare.owner_id==user.id,FileShare.node_id.notin_(hidden)).order_by(FileShare.created_at.desc()).all()]}


def revoke_share(db:Session,user:User,share_id:str):
    from .access import scope_guard, scoped_node
    with scope_guard(db,user,write=True) as (user,_,__):
        s=db.query(FileShare).filter_by(id=share_id,owner_id=user.id).first()
        if not s:raise StorageError(404,"Không tìm thấy liên kết.")
        scoped_node(db,user,None,s.node_id,deleted=True)
        s.revoked_at=utcnow();db.commit();return {"ok":True}


def shared_node(db:Session,root:FileNode,node_id:str):
    from .access import assert_personal_node
    assert_personal_node(db,root.owner_id,root.id)
    assert_personal_node(db,root.owner_id,node_id)
    n=owned_node(db,root.owner_id,node_id)
    cursor=n;seen=set()
    while cursor:
        if cursor.id==root.id:return n
        if cursor.id in seen:break
        seen.add(cursor.id)
        cursor=owned_node(db,root.owner_id,cursor.parent_id) if cursor.parent_id else None
    raise StorageError(404,"Tệp không thuộc liên kết chia sẻ này.")
