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

Lượt thứ ba có 42 cặp HTTP 200 liên tiếp từ 19:01:13 đến 19:12:15. Trong toàn lượt, mỗi đường dẫn đạt 47/48 HTTP 200. Lúc 19:12:31 với /readyz và 19:14:07 với /login, TLS hoàn tất sau 106 ms và 97 ms nhưng không nhận byte HTTP trong 15 giây. Cần đối chiếu log tunnel, ALB, portal và DB theo UTC (trừ 7 giờ). Kết quả không chứng minh dịch vụ liên tục hoặc phiên đăng nhập hoạt động trong suốt khoảng này.

## Tải hỗn hợp trên PC

Chạy `python scripts/development/check-capacity.py` trên Docker với image portal cục bộ 32bb9e42a453, PostgreSQL 16 và máy phát tải. Mỗi container giới hạn 2 CPU và 2 GiB RAM. Mạng nội bộ, tệp 64 KiB trên đĩa tạm. Đăng nhập tăng dần trong 15 giây, tạo thư mục, tải lên, hoàn tất, chia sẻ và thu hồi một lần rồi luân phiên danh sách, tìm kiếm, phiên, tải xuống kiểm tra nội dung và dashboard. Nghỉ 1 giây giữa lượt. Dùng chung DB QA giữa các mức. Mức CPU và RAM là đỉnh trong mẫu cách nhau khoảng 14 giây, CPU tính theo giới hạn hai lõi. Số phiên là tổng pg_stat_activity kể cả tiến trình nền. RPS gồm cả yêu cầu không thành công.

| Người dùng | Giây | Yêu cầu | Lỗi đã bắt | RPS | p50 ms | p95 ms | p99 ms | CPU app % | CPU DB % | App MiB | DB MiB | Phiên |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 180.41 | 890 | 0 | 4.93 | 13.88 | 39.18 | 78.26 | 3.57 | 2.5 | 88.4 | 47.8 | 10 |
| 10 | 300.7 | 2957 | 0 | 9.83 | 14.32 | 32.67 | 46.71 | 8.39 | 9.08 | 122.3 | 51.4 | 10 |
| 25 | 300.89 | 7356 | 0 | 24.45 | 15.36 | 46.52 | 70.52 | 24.0 | 7.83 | 140.4 | 53.7 | 11 |
| 50 | 601.01 | 29236 | 0 | 48.64 | 18.64 | 64.47 | 110.94 | 42.04 | 18.79 | 182.4 | 54.3 | 16 |
| 100 | 601.02 | 56657 | 0 | 94.27 | 39.8 | 164.71 | 249.84 | 64.22 | 25.78 | 547.7 | 79.0 | 21 |
| 200 | 60.04 | 843 | 386 | 14.04 | 1185.21 | 6007.24 | 6019.83 | 35.2 | 29.3 | 918.6 | 80.1 | 21 |

```mermaid
xychart-beta
    title "Độ trễ p95 ở các mức hoàn tất (ms)"
    x-axis "Người dùng" [5, 10, 25, 50, 100]
    y-axis "ms" 0 --> 180
    bar [39.18, 32.67, 46.52, 64.47, 164.71]
```

Năm mức đầu hoàn tất 97.096 yêu cầu không ghi nhận lỗi. Ở mức 100, tốc độ tính bằng tổng dữ liệu chia tổng thời gian từng yêu cầu upload và download lần lượt là 559,19 và 943,85 KiB/s. Đây là phép đo tệp nhỏ tại máy, không đo băng thông S3.

Mức 200 dừng theo ngưỡng lỗi sau một phút. 426 yêu cầu có mã thành công, 386 lỗi được bắt (45,79%), 31 lượt còn lại không nhận mã khi dừng. Tổng 417/843 không có phản hồi HTTP. Máy phát giới hạn chờ 6 giây. Bộ đếm ban đầu ghi cả yêu cầu bị hủy trong finally, không tách hủy theo thao tác. Đã bổ sung bộ đếm cho lần sau. Không dùng tốc độ truyền ở mức bị hủy. Không chạy 400.

Có 120 lỗi tại đăng nhập. Cả 5 mẫu DB có 21 phiên, CPU app sau mẫu đầu xuống dưới 2% hạn mức. Điều tra thời gian chờ lấy kết nối, giao dịch idle, hàng đợi worker và chi phí xác thực trước khi tăng pool hoặc đổi ASG. Không quy đổi 100 người dùng thử thành giới hạn AWS. [Số liệu gốc](capacity-2026-12-16.json) ghi CPU theo Docker, 100% tương ứng một lõi.

## Việc còn mở trên AWS

Chưa có phiên quản trị AWS trong lượt này để đối chiếu IAM, SG, S3, quota, chi phí, bản sao thật, trạng thái Lab, ASG, LT và log. Chưa thực hiện End/Start Lab, thử tải thật hoặc thay đổi hạ tầng. Các kết quả trước đó chỉ là mốc tham chiếu.

## Kiểm tra phiên và biểu mẫu

Phản hồi GET /login qua HTTPS trong đợt này trả 200, cookie có Secure, HttpOnly, SameSite=Lax và Max-Age 604800. Có Cache-Control private, no-store, Referrer-Policy no-referrer và X-Content-Type-Options nosniff. Chưa thấy HSTS, CSP hay X-Frame-Options trong mẫu này. Kiểm tra luồng nhúng và các miền phụ trước khi áp chính sách toàn miền.

Mã nguồn tạo SID mới khi đăng nhập, lưu SHA-256 của SID và thời điểm hết hạn 7 ngày trong web_sessions. OTP có thời hạn 600 giây, tối đa 5 lần thử, chờ gửi lại 60 giây. Chưa kiểm tra email thật.

Đã bổ sung xử lý Origin sai định dạng và token biểu mẫu không hợp lệ để trả 403. Bộ kiểm thử Origin và OTP có 35 ca đạt. Toàn bộ backend chạy cục bộ với SQLite có 230 đạt, 12 bỏ qua, 1 cảnh báo. Đây là thay đổi mã nguồn chưa được triển khai lên AWS. Không có bằng chứng thay đổi này giải quyết lỗi timeout GET.
