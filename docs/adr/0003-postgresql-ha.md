# 0003 — Ưu tiên dữ liệu khi chuyển vai trò PostgreSQL

**Đã áp dụng, ghi nhận ngày 17/12/2026.** Dùng Patroni, etcd và một standby đồng bộ nghiêm ngặt để ưu tiên các giao dịch đã xác nhận. Xác định leader tại thời điểm kết nối. Chấp nhận tạm dừng ghi khi thiếu bản sao đồng bộ. Không chuyển sang bất đồng bộ chỉ để tránh chờ.

Mất đa số voter có thể làm dịch vụ mất khả năng ghi. Bố trí ba vùng vẫn là đề xuất. Khôi phục từ backup giải quyết mất dữ liệu logic mà standby cũng có thể đã sao chép.

Xem [thử sự cố cô lập](../../artifacts/qa/cloudbox-ha-2026-12-16.md), [kiểm chứng AWS](../../artifacts/qa/cloudbox-aws-2026-12-17.md) và [quy trình HA](../../infrastructure/aws/OPERATIONS.vi.md).
