# Bản đồ CloudBox

```text
cloud-storage/
  apps/portal/
    frontend/                 # React, src/main.tsx, check/build chính
    backend/                  # FastAPI, app.main:app
  packages/design-system/     # token/font còn sử dụng
  infrastructure/docker/     # db-init local
  infrastructure/aws/        # hạ tầng AWS, cấu hình private chỉ ở máy cục bộ
  scripts/
    development/              # khởi động thủ công
    maintenance/              # sinh thiết kế CloudBox
    operations/one-off/       # tác vụ có điều kiện, không chạy QA
  docs/                       # hiện hành và lịch sử
  artifacts/qa/               # manifest, kiểm thử và fingerprint
  docker-compose.yml          # db/portal, giữ volume/project identity
  docker-compose.named.yml
  start-local.ps1 / .cmd
```

Không còn legacy/, apps/portal/legacy, frontend/src/legacy và optional build configs. Dữ liệu Nextcloud nguồn/volume/database không thuộc các thư mục source đó; vẫn được giữ. Các thư mục private và CSV ở vị trí cũ.

Giữ tên frontend/backend và các features authentication/accounts/storage/billing/payments/administration. Đăng ký thuộc authentication; billing quản lý gói/giá/kỳ hạn, payments giữ giao dịch/chữ ký/callback; Order vẫn ở core.models. Không đổi schema để dọn tên.

## Cơ sở dữ liệu

Đường dẫn sau tính từ [backend/app](../../apps/portal/backend/app). Xem định nghĩa thực tế khi cần tên cột, khóa hay ràng buộc. Không duy trì một bản sao schema trong Markdown.

| Câu hỏi | Nguồn cần đọc |
|---|---|
| Kết nối và khởi động | [core/database.py](../../apps/portal/backend/app/core/database.py), lifespan trong [main.py](../../apps/portal/backend/app/main.py), core/bootstrap.py |
| Người dùng, gói, đơn, phiên web | [core/models.py](../../apps/portal/backend/app/core/models.py) |
| Xác thực và kiểm toán | features/authentication/auth_models.py, features/administration/audit.py |
| Tệp, phiên bản, chia sẻ | Trong features/storage chọn native_models.py, version_models.py hoặc share_models.py |
| Nhóm và cộng tác | features/storage/workspace_models.py và collaboration_models.py |
| Dữ liệu nhập cũ | features/storage/migration_models.py, migrate.py và rehearse.py. Chỉ đọc khi tra cứu |

Lifespan gọi Base.metadata.create_all rồi kiểm tra manifest di trú và seed. Không dựa vào create_all để nâng cấp cột có sẵn. Khi thay đổi schema, đối chiếu DB đang dùng, chuẩn bị đường nâng cấp và quay lui, thử trên DB riêng. Không khởi động ứng dụng trỏ vào DB thật để khám phá schema.

PostgreSQL giữ metadata và quyền. Đối chiếu [phiên tải](../../apps/portal/backend/app/features/storage/uploads.py) với [truyền S3](../../apps/portal/backend/app/features/storage/transfer_s3.py) khi xử lý lỗi giữa ghi object và commit. Kiểm tra cả chủ kho, phạm vi nhóm, dung lượng giữ chỗ và dọn dẹp khi thử lại. Xem [sơ đồ và phục hồi PostgreSQL](../../infrastructure/aws/OPERATIONS.vi.md) cho HA.

## Quyết định kỹ thuật

| Chủ đề | Trạng thái và nguồn |
|---|---|
| Phạm vi kho và giao dịch metadata | Đã chọn theo [ADR 0001](../adr/0001-storage-scope-and-upload-transactions.md). Phần filesystem có bối cảnh lịch sử |
| S3 | [ADR 0002](../adr/0002-storage-s3.md) và [quy trình di trú](../operations/S3-MIGRATION.md) |
| PostgreSQL HA | [ADR 0003](../adr/0003-postgresql-ha.md) |
| ASG và thuật toán ALB | [ADR 0004](../adr/0004-routing.md) |
| Ba vùng, phiên, phát hành | [Phân tích phương án](../../artifacts/qa/decisions-2026-12-16.md) và [thử HA cô lập](../../artifacts/qa/cloudbox-ha-2026-12-16.md). Mô phỏng ba vùng chưa chứng minh đã triển khai trên AWS |

Ghi quyết định mới có ảnh hưởng lâu dài trong docs/adr với ngày, trạng thái, lý do, hệ quả và liên kết bằng chứng. Nếu thay thế quyết định cũ, dẫn lại quyết định đó. Chỉ thêm liên kết vào bảng này. [Tiến độ](../../PROGRESS.md) ghi mốc theo ngày, không sao chép quy trình. Xem [quy tắc phát triển](../development/DEVELOPMENT.md) cho build và test.
