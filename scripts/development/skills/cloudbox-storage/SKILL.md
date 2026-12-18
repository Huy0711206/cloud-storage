---
name: cloudbox-storage
description: Dùng khi xử lý upload, resume, tải xuống, chia sẻ tệp, kho nhóm, phiên bản và dung lượng CloudBox.
---

# CloudBox Storage

Đọc ADR 0001 từ `docs/adr/0001-storage-scope-and-upload-transactions.md` khi có vấn đề phân quyền. Đường dẫn backend dưới `apps/portal/backend/app/features/storage`.

- Upload trực tiếp đi từ `apps/portal/frontend/src/features/storage/directUpload.ts`. So sánh `direct_parts` với nhánh qua backend `append_chunk`. Phân biệt wrapper trong `native_service.py` và logic trong `uploads.py`. Dùng `graphify query upload --seed apps_portal_backend_app_features_storage_uploads_start_upload --depth 1 --budget 500`, kiểm chứng nơi gọi bằng mã.
- Theo dõi actor, chủ chịu dung lượng, team, request, tệp thay thế và giữ chỗ từ start đến finish hoặc abort. Kiểm tra scope_guard trong `access.py`, giới hạn trong `capacity.py`, multipart trong `multipart.py`. Không suy quyền từ owner đơn lẻ.
- Đối chiếu offset, part, kích thước và checksum sau retry. Kiểm tra trường hợp S3 xong nhưng commit DB lỗi. Không coi ETag multipart là SHA-256. Đối chiếu thùng rác và phiên bản trước khi xác định object thừa. Không in URL ký.
- Chọn test liên quan trong `apps/portal/backend/tests/test_multipart.py`, `test_upload_retry.py` hoặc `test_plan_capacity.py`. Ghi rõ đường upload thực sự đã kiểm tra.
