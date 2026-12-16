# Kiểm thử phiên đăng nhập, ALB và ASG ngày 16/12/2026

## Điều tra ASG (giờ Việt Nam)

CloudTrail StopInstances lúc 13:54:06 ghi nhận exec7023251 gọi dừng cả 4 máy, đồng thời có sự kiện resource cho máy ứng dụng. ASG phát hiện máy dừng lúc 13:55:30, AutoScaling gọi TerminateInstances cho máy cũ lúc 13:56:31. CloudTrail ghi nhận RunInstances lúc 13:55:31, 13:56:37, 13:58:49, 14:02:52 và 14:11:06. Năm hoạt động bị Cancelled trước InService với Client.InternalError: Client error on launch. Lần 14:27:16 thành công. Đây là chuỗi ASG bù số máy thiếu khi Desired=1. Chưa có bằng chứng quy lỗi khởi động nội bộ cho mã CloudBox hoặc xác nhận người nhấn End Lab. EC2 cũ đã Terminated.

## Đăng nhập

LT 11 kế thừa LT 10, thay image cloudbox-portal:devices-1612. SHA-256 gói nén 7efc70067f17cec04b1afb7e42a28adb4a47288afcecc22db4f4db8fde27287a. Đã thấy bảng web_sessions trên PostgreSQL. Tài khoản thử riêng qua ALB có 30/30 lần đọc tệp trả 200 trước thu hồi, yêu cầu thiếu CSRF trả 403, sau thu hồi 30/30 lần trả 401, phiên còn lại trả 200. Không ghi định danh target cho từng request.

Trên PC, backend 227 passed, 12 skipped, 1 cảnh báo Starlette về TestClient/httpx. TypeScript và Vite build thành công. Microsoft Edge chạy với SQLite tạm đã qua đăng nhập, tìm kiếm, chia sẻ, khôi phục, nhóm, thông báo, thu hồi thiết bị khác và kiểm tra lại phiên hiện tại. OTP và thanh toán dùng kiểm thử cô lập, không giao dịch thật. Quy trình Lab có 3 kiểm thử mô phỏng đạt.

## So sánh ALB

Hai t3.small LT 11. Không bật stickiness. Mỗi lượt 600 giây, 4 thao tác đồng thời mỗi giây qua ALB nội bộ từ Origin. Dashboard, danh sách tệp, tìm kiếm, danh sách phiên và mỗi phút một chuỗi tạo upload, gửi 64 byte, hủy. Mỗi chuỗi upload tính là một thao tác. Tải cố định này không đo thông lượng tối đa hay tốc độ S3 trực tiếp. Có kiểm tra phiên độc lập trong lượt đầu.

| Thuật toán | Số thao tác | p50 ms | p95 ms | p99 ms | Lỗi |
|---|---:|---:|---:|---:|---:|
| Round Robin | 7200 | 31,859 | 69,292 | 203,487 | 0 |
| Least Outstanding Requests | 7200 | 31,994 | 67,438 | 195,376 | 0 |

P95 giảm 2,68%, dưới ngưỡng 10%. Giữ Round Robin. Hai bên đều xấp xỉ 4 thao tác/giây. [Chi tiết từng lượt và CPU](alb-2026-12-16.json) dùng 9 phút CloudWatch trọn vẹn mỗi lượt. Từng máy có CPU trung bình dưới 4%. ASG tự trả về 1/1/2 sau khi đo. Cảnh báo CloudBox-ASGLaunchAttempts gửi về SNS cloudbox-operations, không đăng ký email.

## Kiểm thử bảo trì thật trên ASG

- Lúc 17:20:37, bắt đầu quy trình end --apply sau khi nhóm về một máy. Không có phiên người dùng khác hoặc upload đang chờ. Hai DB và Origin tiếp tục hoạt động. Không kết thúc phiên Academy.
- ASG xác nhận lần thu hẹp thành công 17:22:28. Công cụ xác nhận 0/0/0 và không có instance sau khi đợi 60 giây, lúc 17:23:31. Trình kiểm thử gọi dịch vụ systemd khôi phục thay cho sự kiện khởi động lại Origin. Chưa thử khởi động lại toàn bộ Lab.
- [Mẫu /readyz](cloudbox-lab-cycle-2026-12-16.csv) ghi nhận lần lỗi đầu 17:20:53, lần HTTP 200 trở lại 17:24:45, khoảng 232 giây. Có 70 mẫu 503, 20 mẫu 502 và 1 lần không nhận được mã HTTP. Khoảng thời gian này tách biệt với kiểm thử ALB.
- 17:25:06, dịch vụ xác nhận 1/1/2, target Healthy, trang công khai trả thành công. EC2 mới i-0762aaed52b1c59d5 dùng LT 11. Cookie cũ của tài khoản thử được máy mới chấp nhận (200), logout (303), sử dụng lại (401). Dọn dữ liệu thử gồm 62 upload đã hủy, ba phiên còn lại, một tài khoản và tệp thông tin đăng nhập thử trên Origin.
- Cảnh báo PublicDown và HTTPCode_ELB_5XX_Count phát hiện được gián đoạn. Chưa đo việc bật/tắt máy DB và Origin của cả Lab khi Academy hết thời gian. Không dùng quy trình dừng ASG khi đang phục vụ người dùng.
- Kiểm tra 17:26, bốn EC2 chạy, bốn ổ gp3 đều đang gắn, 100 GiB. PublicDown đã OK, cảnh báo ELB 5xx vẫn ALARM theo cửa sổ thống kê trước đó. Origin báo HADegraded 0, ReplicationLag 0, PublicDown 0. Quy tắc SSH tạm sgr-05b80a584a6db9a1c đã gỡ. Nhóm cloudbox-origin-sg còn hai quy tắc inbound 2379–2380.
- Cập nhật cuối đợt kiểm tra, cảnh báo ELB 5xx tự về OK lúc 17:42:32. Giữ nguyên ngưỡng. [68 mẫu sau phục hồi](cloudbox-after-cycle-2026-12-16.csv) gồm 34 lượt /login và 34 lượt /readyz đều trả HTTP 200.
