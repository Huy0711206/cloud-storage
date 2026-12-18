---
name: cloudbox-testing
description: Dùng để lập kế hoạch QA, chạy test hồi quy, đối chiếu CI hoặc đánh giá tải và failover CloudBox.
---

# CloudBox Testing

Chọn phạm vi theo diff và `docs/development/DEVELOPMENT.md`.

- Chỉ tài liệu. Kiểm tra đường dẫn bằng `uv run --offline --no-project --python 3.12 scripts/development/check_context.py` và `git diff --check`. Không cần khởi động Portal.
- Mã ứng dụng. Chọn test gần thay đổi trước, ví dụ `apps/portal/backend/tests/test_origin_guard.py` cho Origin hoặc `apps/portal/frontend/tests/upload-retry.test.mjs` cho retry. Khi cần kiểm tra tổng hợp, đọc `scripts/development/check.ps1`, truyền Python có đủ dependency qua -PythonExecutable. Script đặt môi trường tạm, chạy pytest và các bước frontend. Đối chiếu `.github/workflows/check.yml` trước khi kết luận tương đương CI.
- PostgreSQL đồng thời chỉ chạy trên cloudbox_qa dùng một lần sau khi xác nhận đích. Không tự chạy gmail_smoke, diễn tập HA hoặc tạo tải thật. Nếu yêu cầu thử tải, xác định môi trường, ngưỡng dừng và giới hạn chi phí theo `artifacts/qa/decisions-2026-12-16.md` cùng chỉ dẫn hiện tại.
- Báo cáo lệnh, môi trường, số đạt, lỗi, bỏ qua và khoảng trống quan sát. Không suy năng lực AWS từ Docker local.
