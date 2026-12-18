---
name: cloudbox-aws
description: Dùng cho CloudBox trên AWS Academy khi Start Lab, gặp lỗi 502/503, kiểm tra target ALB, ASG hoặc phát hành EC2.
---

# CloudBox AWS

Đọc mục vòng đời Lab và cập nhật LT mới nhất trong `infrastructure/aws/OPERATIONS.vi.md`. Xem `infrastructure/aws/lab_capacity.py` tại `transition` và `prerequisites` để hiểu điều kiện phục hồi.

- Phân biệt Lab Ready, trạng thái Origin và hai DB, đa số etcd, đồng bộ PostgreSQL, desired capacity, target healthy và HTTP công khai. Ghi thời điểm và vùng. Nếu thiếu truy cập AWS, nói rõ phần suy luận từ mã.
- Khi 503, kiểm tra target và sự kiện ASG trước khi đổi capacity. Khi 502, đối chiếu tunnel, readiness, bootstrap và phiên bản image. Không bật tay máy con ASG. Khi DB chưa đồng bộ, không bỏ qua điều kiện bảo vệ để ép chạy.
- Với phát hành được yêu cầu, đối chiếu digest, schema, backup, template có thể quay lui. Dừng thay máy nếu target mới lỗi. Kiểm tra phiên cũ, tải xuống và checksum sau thay máy. Nếu mở SSH tạm trong phạm vi được phép, ghi ID, gỡ chính quy tắc đó rồi kiểm tra lại.
- Tách sự kiện scale khỏi gián đoạn Lab. Ghi cả thời gian tới Healthy và số lỗi ALB/target. Xem `infrastructure/aws/test_lab_capacity.py` khi đánh giá logic.
