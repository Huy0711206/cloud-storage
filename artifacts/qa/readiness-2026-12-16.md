# CloudBox – kiểm tra trước nâng cấp ngày 16/12/2026

## Phạm vi và cách đọc kết quả

Các bài phá lỗi dùng Docker trên PC, mạng riêng không công bố cổng. Chỉ phép đo HTTPS công khai đi qua hệ thống thật. Giờ đo theo UTC+7. Chưa xác nhận hiện trạng AWS Academy trong đợt này.

## PostgreSQL và etcd

Chạy `python infrastructure/aws/ha/rehearse.py` với image cloudbox-patroni:qa và etcd v3.6.5. Kết quả dưới đây là một lần chạy, chưa đủ để cam kết SLA.

| Tình huống | Quan sát |
|---|---|
| Tắt một thành viên etcd | 1.000 dòng được ghi và xuất hiện trên bản sao |
| Ngắt mạng máy dự phòng | Giao dịch ở trạng thái SyncRep, chưa báo thành công sau 5 giây kiểm tra. Một máy chính, một máy đang phục hồi. Khi nối lại, giao dịch hoàn tất và bản sao có đủ 1.001 dòng. Xóa dòng kiểm tra trước lần thử tiếp theo |
| Dừng đột ngột máy chính | Máy dự phòng lên chính sau 36,6 giây, đủ 1.000 dòng |
| Khởi động lại máy cũ | Sau 41,5 giây tính từ lúc gây lỗi, máy cũ đã thành bản sao và nhận thêm dòng mới |
| Kết nối libpq mới với hai địa chỉ | target_session_attrs=read-write chọn máy chính mới, dòng 1.002 được nhân bản |
| Mất hai thành viên etcd | Sau 45 giây không quan sát được máy nào cho ghi. Máy ngừng phục vụ cũng được tính là không khả dụng để ghi |

Lần thử đầu chờ 30 giây để PostgreSQL nhận ra kết nối bị ngắt và hết thời gian. Đã tăng giới hạn chờ kiểm thử lên 100 giây, giữ nguyên cấu hình PostgreSQL. Các mốc kiểm tra rời rạc chưa loại trừ mọi khả năng hai máy cùng ghi trong khoảng giữa hai mẫu. Kết nối libpq mới chưa xác minh việc tái sử dụng kết nối trong pool của portal.

## Diễn tập khôi phục dữ liệu QA

Dùng pg_dump -Fc từ cloudbox_qa của bài tải, PostgreSQL 16 Alpine mới với network=none và tmpfs, mô phỏng S3 bằng dữ liệu 64 KiB xác định trước. Khôi phục trong 3,16 giây, hoàn tất kiểm tra sau 4,30 giây. Có 28 bảng, 34 khóa ngoại đã xác thực, 400 tài khoản mẫu, 4 gói, 30 nút lưu trữ. Cả 15 đối tượng đều khớp kích thước và SHA-256. Bảng đơn hàng và phiên bản trống nên chưa thử dữ liệu lịch sử thực.

Cần chạy restore_check.py trên Origin và đối chiếu thời điểm giao dịch mới nhất trước khi đưa ra RPO. Tuổi của tệp dump tính từ lúc tải lên chỉ giúp phát hiện sao lưu trễ. Không lấy số đo QA làm RTO của dịch vụ.

## Theo dõi từ PC

Lượt đầu từ 18:52 đến 19:04 với giới hạn 6 giây có 40/42 lần /login và 41/42 lần /readyz trả HTTP 200. Ba lần còn lại curl ghi 000, tức không có mã HTTP. Không cộng các lượt đo chồng thời gian thành số sự cố riêng biệt.

Lượt thứ hai từ 18:57:53 đến 19:08:49 với giới hạn 15 giây có 40/41 lần /login và 41/41 lần /readyz trả 200. Lúc 19:00:17, TCP kết nối sau 48 ms nhưng /login không nhận byte phản hồi trước khi hết 15 giây. Thiếu thời gian bắt tay TLS trong lượt này nên chưa đủ dữ liệu xác định tầng gây lỗi.

## Mô phỏng mất vùng

| Biến môi trường khi chạy rehearse.py | Sự cố | Kết quả |
|---|---|---|
| QA_ZONE_LOSS=1 | Dừng máy chính và 2/3 thành viên etcd | 15 lần kiểm tra cách nhau 3 giây không thấy máy còn lại cho ghi. Sau khôi phục đủ 1.000 dòng và ghi thêm một dòng thành công trên cả hai máy |
| QA_THREE_ZONES=1 | Dừng máy chính và 1/3 thành viên etcd | Lên chính sau 40,7 giây với đủ 1.000 dòng. Máy cũ khởi động lại, trở thành bản sao và nhận dòng mới sau 46,1 giây tính từ lúc gây lỗi. Kết nối đa máy chọn đúng máy chính mới |

Chỉ mô phỏng lỗi tiến trình tương ứng với các vùng. Chưa tái hiện độ trễ liên vùng, hỏng ổ đĩa, dịch vụ tunnel, EC2 hoặc watchdog phần cứng. Xem [đề xuất và phương án quay lui](decisions-2026-12-16.md).
