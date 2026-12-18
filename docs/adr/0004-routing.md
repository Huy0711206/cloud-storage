# 0004 — Phân phối yêu cầu theo số yêu cầu đang xử lý

**Đã áp dụng ngày 17/12/2026.** Thay phần khuyến nghị giữ Round Robin trong [đánh giá ngày 16/12](../../artifacts/qa/decisions-2026-12-16.md). Các yêu cầu CloudBox có thời gian xử lý khác nhau. Trên hai target cùng phiên bản, Least Outstanding Requests vượt tiêu chí giảm p95 10% mà không làm xấu thông lượng hoặc tỷ lệ lỗi trong bài thử.

Giữ chính sách CPU của ASG độc lập với thuật toán ALB. Chỉ một target thì không có lợi ích chọn máy. Trọng số giữa target group cho canary là quyết định riêng. Khi tải thay đổi, lặp lại phép đo trước khi quyết định quay lại Round Robin.

Xem [phương pháp và kết quả](../../artifacts/qa/cloudbox-aws-2026-12-17.md).
