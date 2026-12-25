"""Quota grace periods. Enable destructive transitions only after a dry run."""
from datetime import timedelta
import logging
import os

from app.core.models import BillingNotice, User, utcnow
from app.shared.http import human_bytes, quota
from app.shared.mailer import MailDeliveryError, send_mail
from .access import team_node_ids
from .native_models import FileNode, QuotaTrash, QuotaWindow
from . import native_service as storage

log = logging.getLogger(__name__)
DAY = timedelta(days=1)


def notify(user, message):
    try:
        send_mail(user.email, "CloudBox — Dung lượng lưu trữ", message)
        return True
    except MailDeliveryError:
        log.warning("Quota notification pending for account %s", user.id)
        return False


def manage_quota(db, user, now):
    usage = storage.quota_usage(db, user)
    window = db.get(QuotaWindow, user.id)
    excess = usage["used"] - usage["total"]
    # Only completed bytes count. Keep the alert separate from the grace timer.
    key = f"storage-full-{user.id}"
    sent = db.get(BillingNotice, key)
    if excess == 0 and usage["total"] > 0:
        if not sent:
            capacity = quota(usage["total"] // 1024**3)
            text = (f"Bạn đã dùng hết {capacity} dung lượng CloudBox. "
                    "Bạn vẫn có thể xem và tải xuống tệp. "
                    "Hãy dọn tệp không cần thiết hoặc nâng cấp gói để tải thêm dữ liệu.")
            if notify(user, text):
                db.add(BillingNotice(event_key=key, user_id=user.id, message=text, sent_at=now))
    elif sent:
        db.delete(sent)
    if excess <= 0:
        if window:
            db.delete(window)
        return
    if not window:
        window = QuotaWindow(owner_id=user.id, opened_at=now, last_notice=-1)
        db.add(window)
    age = (now - window.opened_at).days
    milestone = max(day for day in (0, 7, 15, 23, 29) if day <= age)
    if milestone > window.last_notice:
        text = (f'Bạn đã dùng {human_bytes(usage["used"])} trên hạn mức {human_bytes(usage["total"])}. '
                f"Bạn đang vượt {human_bytes(excess)}. Hãy tải xuống, dọn tệp hoặc nâng cấp. "
                f"Còn ít nhất {max(1, 30-age)} ngày trước khi chuyển tệp vào thùng rác. "
                "Tệp được giữ thêm 30 ngày để khôi phục.")
        if notify(user, text):
            window.last_notice = milestone
            window.notified_at = now
        return
    if age < 30 or not window.notified_at or now - window.notified_at < DAY:
        return
    if os.getenv("CLOUDBOX_QUOTA_POLICY") != "enforce":
        return
    protected = team_node_ids(db, user.id)
    candidates = db.query(FileNode).filter_by(owner_id=user.id, deleted_at=None, is_folder=False).filter(
        FileNode.size > 0).order_by(FileNode.modified_at, FileNode.id)
    moved = 0
    for node in candidates:
        if node.id in protected:
            continue
        node.deleted_at = now
        node.trash_root_id = node.id
        db.add(QuotaTrash(owner_id=user.id, node_id=node.id, moved_at=now, restore_until=now + 30*DAY))
        moved += node.size
        if moved >= excess:
            break
    if moved:
        db.flush()
        notify(user, f"Đã chuyển {moved:,} byte vào thùng rác. Bạn có 30 ngày để khôi phục.")


def recover_or_expire(db, user_id, now):
    with storage.owner_lock(db, user_id) as owners:
        user = owners[user_id]
        rows = (db.query(QuotaTrash, FileNode).join(FileNode).filter(
            QuotaTrash.owner_id == user_id, FileNode.owner_id == user_id,
            FileNode.deleted_at == QuotaTrash.moved_at, FileNode.trash_root_id == FileNode.id).all())
        if not rows:
            db.commit()
            return
        active = [(entry, node) for entry, node in rows if entry.restore_until > now or not entry.warned_at]
        usage = storage.quota_usage(db, user)
        restore_all = sum(node.size for _, node in active) <= usage["available"]
        restore_ids = [node.id for _, node in active] if restore_all else []
        expired = []
        for entry, node in rows:
            if entry.warned_at is None and entry.restore_until <= now + 7*DAY:
                if notify(user, "Tệp trong thùng rác sắp hết hạn. Hãy khôi phục trong 7 ngày tới."):
                    entry.warned_at = now
                    entry.restore_until = max(entry.restore_until, now + 7*DAY)
            if entry.warned_at and entry.restore_until <= now:
                expired.append(node.id)
        db.commit()
    for node_id in restore_ids:
        storage.restore_node(db, user, node_id, automatic=True)
    if restore_ids:
        notify(user, f"Đã khôi phục {len(restore_ids)} tệp sau khi đủ dung lượng.")
    if os.getenv("CLOUDBOX_QUOTA_POLICY") == "enforce":
        for node_id in expired:
            storage.purge_node(db, user, node_id, node_id, expired_only=True)


def run_quota_policy(db):
    if os.getenv("CLOUDBOX_QUOTA_POLICY") not in ("notify", "enforce"):
        return
    now = utcnow()
    ids = [row[0] for row in db.query(User.id).filter_by(is_verified=True, is_active=True, role="user")]
    for user_id in ids:
        try:
            with storage.owner_lock(db, user_id) as owners:
                manage_quota(db, owners[user_id], now)
                db.commit()
            recover_or_expire(db, user_id, now)
        except Exception:
            db.rollback()
            log.exception("Quota maintenance failed for user %s", user_id)
