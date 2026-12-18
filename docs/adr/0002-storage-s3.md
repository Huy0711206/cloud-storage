# 0002 — Tách nội dung tệp khỏi máy ứng dụng

**Đã áp dụng, ghi nhận ngày 17/12/2026.** Máy trong ASG có thể bị thay bất kỳ lúc nào. Lưu nội dung và các phần upload trên S3 giảm phụ thuộc vào ổ của từng máy và máy xuất NFS. PostgreSQL vẫn quyết định quyền truy cập, giữ chỗ và metadata theo [ADR 0001](0001-storage-scope-and-upload-transactions.md).

Chấp nhận hai đường truyền qua backend và PUT ký trước. Việc hoàn tất multipart và commit SQL có thể thất bại độc lập. Khi đối soát cần tính cả phiên bản, upload dở và tác vụ dọn lại. Quay về image đòi NFS cần phục hồi hạ tầng lưu trữ tương ứng.

Xem [kiểm chứng S3](../../artifacts/qa/cloudbox-s3-2026-11-27.md) và [quy trình vận hành](../../infrastructure/aws/OPERATIONS.vi.md).
