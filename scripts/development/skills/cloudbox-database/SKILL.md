---
name: cloudbox-database
description: Dùng khi phân tích schema, migration, giao dịch PostgreSQL, Patroni, etcd, sao lưu hoặc khôi phục CloudBox.
---

# CloudBox Database

Chọn một nhánh theo yêu cầu.

- Schema và giao dịch. Tra mục Cơ sở dữ liệu trong `docs/architecture/PROJECT-STRUCTURE.md`. Từ model như `WebSession`, kiểm tra nơi ghi, commit, rollback và đọc lại trong `apps/portal/backend/app`. Đối chiếu schema đang sử dụng nếu có quyền đọc. `create_all` không thay thế migration cột.
- HA. Xem `infrastructure/aws/ha/member.py`, `infrastructure/aws/ha/voter.py` và mục Patroni trong `infrastructure/aws/OPERATIONS.vi.md`. Xác định leader bằng trạng thái cụm, không dựa vào tên EC2. Ghi số voter sẵn sàng, vai trò sync, độ trễ, đường kết nối TLS. Khi thiếu quorum hoặc replica đồng bộ, bảo toàn giao dịch, không ép promote hoặc hạ điều kiện ghi.
- Backup. Đọc `infrastructure/aws/backup-daily.py` và `infrastructure/aws/restore_check.py`. Phân biệt có dump với phục hồi đã kiểm chứng. Chỉ diễn tập trên DB cô lập. So sánh khóa ngoại, user, đơn, phiên bản và SHA-256 của object theo cùng mốc. Không ghi đè DB đang phục vụ.
- Khi báo cáo, tách thời gian bầu leader, mở lại ghi và tái gia nhập. Gắn kết quả với môi trường thực hay mô phỏng.
