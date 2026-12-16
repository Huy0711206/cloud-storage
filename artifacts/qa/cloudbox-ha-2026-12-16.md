# CloudBox trên AWS Academy ngày 16/12/2026

Giờ Việt Nam, UTC+7. Các lần thay phiên bản có tăng số máy thủ công được tách khỏi bài thử theo chính sách CPU.

## S3 và thay phiên bản

- LT 7 chạy không có NFS. Đã tắt nfs-server, đổi tên tệp export, đóng TCP 2049, gỡ NFSDown và giữ lại dữ liệu nguồn. LT 8 thêm hai máy PostgreSQL với verify-full, target_session_attrs=read-write và connect_timeout=4. LT 9 thêm bản sửa khi bốn luồng upload tiếp tục cùng lúc nhưng chỉ còn một phần. Image mpu-2bce0f6, SHA-256 tệp gzip 6a2a2ffd2f688f3119fa0f1e16456ba5e3318ced3b86d8d36431d95b308137a5. Đã xác minh lại từ S3.
- Phiên bản cuối có cả hai cờ multipart và direct. Test cục bộ cho 24 trường hợp upload và cộng tác, 2 trường hợp cấu hình HA và 1 bài thử tiếp tục tải. Bài thử bốn luồng mô phỏng API và fetch. Chromium CI chạy trên môi trường riêng, không chứng minh mọi tài khoản thật đã tải trực tiếp lên S3.

## Auto Scaling với LT 8

Tải CPU có giới hạn 170% trên 2 vCPU, tối đa 390 giây, từ 10:13:18. Trung bình CPU từng phút từ 10:14 đến 10:19 lần lượt 86,18%, 86,13%, 86,40%, 86,78%, 85,83%, 86,56%. Không đổi desired trong giai đoạn kiểm thử. Activity của nhóm báo Successful cho cả hai thao tác.

| Giờ | Sự kiện |
| --- | --- |
| 10:17:43 | AlarmHigh gọi cloudbox-cpu-60, tăng 1 lên 2. Hai máy sau đó healthy |
| 10:20 | CPU giảm xuống 41,37%, sau đó khoảng 2–3% |
| 10:36:46 | AlarmLow gọi cùng policy sau 15 kỳ dưới 42%, giảm 2 về 1 |
| 10:38 | Đã kiểm tra một target healthy và một máy InService |

410 mẫu cho mỗi cặp đường truy cập và endpoint, từ 10:11:49 tới 10:39:26. Toàn bộ 1.640 mẫu HTTP 200. Lấy mẫu khoảng bốn giây một lần không loại trừ sự cố ngắn giữa hai mẫu.

| Đường truy cập | Endpoint | p95 ms | Tối đa ms |
| --- | --- | ---: | ---: |
| ALB nội bộ | /readyz | 47 | 101 |
| ALB nội bộ | /login | 11 | 75 |
| HTTPS công khai | /readyz | 851 | 1.034 |
| HTTPS công khai | /login | 824 | 1.025 |

## PostgreSQL thật

- Chuyển cả hai máy sang Patroni 4.1.6, dùng lại volume cb_pg, PostgreSQL 16, WAL hints, synchronous_commit=on, synchronous_mode_strict, một bản sao đồng bộ, pg_rewind và watchdog phần mềm bắt buộc. Dùng ba voter etcd 3.6.5 trên Origin và hai máy DB. TLS xác thực hai chiều cho etcd và REST. Chứng chỉ node hạn một năm. Không mở các cổng nội bộ ra Internet.
- Khi khởi động lại máy chính để tiếp quản, cả hai đường có một mẫu /readyz 503 lúc 10:42:12. Mẫu giây tiếp theo là 200.
- Trước thử chuyển vai trò, đã xác minh cả ba voter, đăng ký sync trong DCS, hai chiều xác thực tài khoản phục hồi, WAL đã replay và không có upload còn hạn. Lúc 10:44:33,291 dừng có kiểm soát container quản lý máy chính. Lúc 10:44:35,099 REST và khóa leader xác nhận máy dự phòng đã tự tiếp quản. Không ép promote. Lúc 10:44:44,158 máy cũ đã quay lại làm Sync Standby ở timeline 2, độ trễ phát lại 0. Một mẫu HTTP 503 trên mỗi đường lúc 10:44:34, mẫu kế tiếp 200. Không đồng nhất khoảng thời gian quan sát leader với thời gian ghi khả dụng. Khi chưa đủ bản sao, ghi có thể chờ SyncRep.
- Dấu WAL kiểm thử trên máy chính mới ở 0/3633F58. Máy cũ phát lại tới 0/3633FB8. Kết nối ứng dụng đã chọn đúng máy ghi thứ hai trong danh sách. Thử dump trực tiếp từ leader mới trong bộ nhớ, phục hồi lên cloudbox_qa cô lập. 27 bảng, 15 người dùng, 7 đơn, 4 gói, 343 nút, 8 phiên bản, 336/336 đối tượng khớp SHA-256.
- Bài thử tắt đột ngột và mất quorum dùng cụm Docker tách biệt. Không dùng kết quả dừng có kiểm soát để dự đoán thời gian mất nguồn EC2. Origin và máy chính ban đầu cùng us-east-1b. Mất vùng này khiến cụm thiếu quorum. Dừng toàn bộ Lab cũng gây gián đoạn.
- Không đổi DNS hoặc thanh toán. Không đăng ký email. HADegraded, ReplicationLag và PublicDown được gửi từ Origin. 11 alarm CloudBox hiển thị OK tại lần kiểm tra sau chuyển vai trò.

## Theo dõi khi chuyển cơ sở dữ liệu và sửa thời gian chờ

Trong 12 phút từ 10:40:49 tới 10:52:48, lấy một mẫu /readyz mỗi giây trên mỗi đường từ Origin bằng curl. ALB trả 718/720 lượt 200 và hai lượt 503. Đường công khai trả 717/720 lượt 200, hai lượt 503 cùng thời điểm và một lượt 502 riêng lúc 10:48:52. Đợt này tách biệt với 1.640 mẫu Auto Scaling. Công cụ urllib trước đó nhận 403 qua đường công khai nên được thay bằng curl trước khi bàn giao DB.

CloudWatch ghi nhận HTTPCode_ELB_502_Count bằng 1 trong phút đó. Không có bản ghi truy cập ALB để kết luận nguyên nhân gốc. Uvicorn mặc định chờ 5 giây, ALB chờ 60 giây. LT 10 kế thừa LT 9, chỉ thay thời gian giữ kết nối nhàn rỗi của Uvicorn lên 75 giây để hạn chế rủi ro đóng kết nối trước ALB. Xem [hướng dẫn AWS](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-load-balancer-attributes.html).

Sau khi chuyển vai trò, thử trực tiếp image mpu-2bce0f6 với S3 thật, phiên DB tách biệt và khóa cloudbox-qa ngẫu nhiên. Đã kiểm tra OPTIONS và PUT với Origin công khai. Tệp 32.768 byte được tải bằng PUT và tệp 8.391.732 byte được tải theo thứ tự phần 2 rồi phần 1. Cả hai khớp SHA-256. Đã dọn các phiên bản thử. Gói JS công khai chứa logic upload có cùng SHA-256 với gói trong image.
