# CloudBox trên AWS Academy ngày 17/12/2026

Giờ Việt Nam (UTC+7). [Dữ liệu CloudWatch và các lượt đo ALB theo UTC](cloudbox-aws-2026-12-17.json) và [kiểm tra cô lập trên PC](readiness-2026-12-16.md).

## Bản phát hành và phục hồi

- Mã nguồn d6346bb2333a526cfcd7c31fa7327072dd6c808f. [CI của bản triển khai](https://github.com/Huy0711206/cloud-storage/actions/runs/49798980949). Gói Docker linux/amd64 89.155.895 byte, SHA-256 của tệp gzip 8fec74eb1b8056d293afcf6e00d325606b82241f9785e2dc1e151ab3002ca601. Đối chiếu tại PC, Origin và sau khi đọc lại từ S3.
- Launch Template 12 kế thừa 11, thay tên image và digest. Đã tăng nhóm lên hai máy, đợi hai target khỏe, xác minh cả hai kết nối TLS tới PostgreSQL ghi được, sau đó đưa máy LT 11 ra khỏi nhóm, trả Min/Desired/Max về 1/1/2 và đặt mặc định LT 12. Lần này không đổi schema. Tài khoản QA đăng nhập, tải lên 65.536 byte và tải lại đúng SHA-256 qua tên miền công khai. Phiên cũ vẫn đọc được sau chuyển máy.
- Khi cần quay lui, xác minh gói LT 11 còn trên S3 và tương thích schema. Đặt ASG dùng 11, tăng số máy từ một lên hai, giữ máy 12 tới khi target 11 healthy, kiểm tra TLS, phiên và checksum. Sau đó loại đúng máy 12 với giảm desired, xác nhận 1/1/2 rồi đặt mặc định 11. Không ghi đè DB.
- Hết giờ Lab gây HTTP 530 (Cloudflare 1033), rồi 503 khi ALB trống và 502 khi ứng dụng chưa sẵn sàng. ASG liên tục thử tạo lại EC2 và bị hủy với Client.InternalError khi Lab hết giờ. Trong hai lần khởi động không có bản ghi bảo trì, nhóm đặt 1/1/2 nhưng không có máy. Sau khi kiểm tra cả nhóm và target trống, đã hạ Min/Desired về 0 trong 4 giây rồi khôi phục 1/1. Không dùng cách này khi còn máy. Lần đầu cả hai đường dẫn trả 200 lúc 00:05:54, duy trì trên 10 phút trước thử tải.

## Tải CPU, mở rộng và thu hẹp

Hai vCPU t3.small Unlimited, một máy ứng dụng ban đầu. Tải bằng hai tiến trình ưu tiên thấp, giới hạn 165% của một lõi, tối đa 390 giây. Tải bắt đầu 00:16:24. CPU trung bình từng phút đạt 82,94%, 81,70% và 82,30%. CloudWatch ghi nhận credit balance chạm 0, chỉ số surplus credits charged bằng 0 trong các mẫu năm phút của cửa sổ đo. Không suy ra chi phí cả kỳ từ chỉ số này.

| Giờ | Quan sát |
|---|---|
| 00:20:43 | AlarmHigh kích hoạt cloudbox-cpu-60, Desired tự đổi từ 1 lên 2 sau 259 giây |
| 00:20:52 | ASG khởi tạo máy mới, EstimatedInstanceWarmup cấu hình 240 giây |
| 00:22:45 | Đầu tiên quan sát đủ hai target khỏe, sau khoảng 113 giây từ khi tạo máy |
| 00:22:47 | Dừng tải CPU |
| 00:38:46 | AlarmLow tự hạ Desired từ 2 về 1 sau 15 phút 59 giây hết tải |
| 00:40:35 | Quan sát nhóm còn một máy và một target khỏe |

Từ 00:16 đến trước 00:42 có 5.003 RequestCount và 5.003 HTTPCode_Target_2XX_Count, không có điểm dữ liệu 5xx. PC đo 37 lượt cho mỗi mục readiness, phiên và tải xuống đối chiếu SHA-256 từ 00:16:36 tới 00:24:35, tất cả đạt. Phiên PC bị tạm dừng sau đó. Chỉ có dữ liệu phía AWS cho giai đoạn thu hẹp, không đủ kết luận mọi khách bên ngoài đều truy cập được. Đỉnh CPU trung bình năm phút của hai DB lần lượt 3,29% và 1,70%. Nhật ký theo dõi báo trễ nhân bản 0 ở các mốc chuyển.

```mermaid
xychart-beta
    title "CPU máy ứng dụng đầu tiên, 00:16 đến 00:41 (UTC+7)"
    x-axis "Phút" 16 --> 41
    y-axis "CPU (%)" 0 --> 100
    line [29.0, 82.9, 81.7, 82.3, 80.2, 82.0, 82.7, 7.7, 5.6, 4.8, 5.4, 4.9, 4.9, 4.8, 5.6, 4.9, 2.2, 2.1, 2.2, 2.1, 1.9, 2.2, 2.3, 2.2, 2.2, 2.1]
```

## So sánh trên cùng hai máy LT 12

Bốn lượt theo thứ tự RR, LOR, LOR, RR. Mỗi lượt 120 giây, 10 yêu cầu mỗi giây, xen kẽ dashboard, danh sách, tìm kiếm, phiên và tải tệp có so khớp nội dung. Sử dụng ALB nội bộ từ Origin, không gồm đường truyền Cloudflare. Tải ghi được kiểm tra riêng.

| Thuật toán | Yêu cầu | Lỗi | RPS | p50 ms | p95 ms | p99 ms |
|---|---:|---:|---:|---:|---:|---:|
| Round Robin | 2.400 | 0 | 9,9998 | 49,68 | 122,38 | 284,00 |
| Least Outstanding Requests | 2.400 | 0 | 9,9998 | 49,09 | 99,25 | 171,00 |

P95 giảm 18,90%, vượt ngưỡng 10% với thông lượng đo được ngang nhau. Kết quả chỉ đại diện tải đã thử. Bài cũ ở 4 thao tác/giây cho mức giảm 2,68%. Không thay đổi chính sách CPU, thêm Redis, JWT hay nhóm canary.

## Dữ liệu và an toàn vận hành

Bản sao lưu đầu tiên trước cập nhật có 27 bảng và 33 khóa ngoại. Bản mới tạo trước chuyển ứng dụng có 28 bảng, 34 khóa ngoại, 15 người dùng, 7 đơn hàng, 4 gói, 343 nút và 8 phiên bản. Khôi phục vào PostgreSQL không nối mạng mất 3,29 giây, hoàn tất kiểm tra 336 đối tượng sau 10,99 giây. Khi kiểm tra lại buổi tối có thêm một tài khoản và một tệp QA, 337/337 đối tượng khớp SHA-256, 4,45 giây khôi phục và 11,32 giây cả kiểm tra. Tuổi bản sao lúc đó 58.992 giây. Đây là thời gian diễn tập, chưa phải cam kết RTO/RPO. Sao lưu ngày không bảo vệ mọi giao dịch kể từ lần sao lưu. Xóa nhầm tệp cần kiểm tra cả phiên bản S3.

Đối chiếu khóa và kích thước 337 đối tượng với SQL trong khi có tệp QA, tổng 335.961.069 byte, không thiếu, thừa hay sai kích thước. Không có tài khoản vượt quota, dung lượng đặt trước 0, ngân sách chung 20 GiB. Không còn multipart dở hay dữ liệu staging tại thời điểm đo. S3 bật cả bốn Block Public Access, BucketOwnerEnforced, SSE-S3, versioning. Không có bucket policy riêng. CORS PUT chỉ từ https://cloudbox.rachiba.top. Hủy multipart sau 7 ngày, dọn staging sau 2 ngày, phiên bản cũ sau 30 ngày.

Origin và app dùng LabInstanceProfile, IMDSv2 bắt buộc. LabRole có quyền rộng gồm SSM và EKS. Nên tách quyền từng vai trò khi môi trường cho phép. DB không có IP công khai. Cổng 8000 và 5432 nhận từ nhóm bảo mật. Cổng cụm chỉ dùng IP nội bộ. Nhóm launch-wizard-8 gắn kèm Origin vẫn có SSH từ một IP cũ, cần chủ sở hữu xác nhận trước khi loại. Giữ cảnh báo CloudWatch và SNS, chưa có đăng ký email.

Khi có hai app, kiểm kê thấy 5 EC2, 5 EBS gp3 mã hóa tổng 120 GiB. Đã kiểm tra lại khi ổn định, còn 4 EC2 và 4 volume tổng 100 GiB. Hai snapshot 8 GiB không mã hóa, EIP có liên kết. Chưa xác định các snapshot thuộc CloudBox. Trong vùng có 2 snapshot, 1 AMI, 1 EIP, 2 ALB và 3 target group. Chỉ xác nhận cloudbox-alb là ALB nội bộ của dự án. Không xóa tài nguyên chưa rõ sở hữu. Số dư Lab giảm từ 57,40 còn 54,10 USD giữa hai lần quan sát, gồm toàn tài khoản và có thể cập nhật trễ. Không thể dùng mức giảm này làm hóa đơn riêng đợt thử.

## Diễn tập vòng đời AWS Academy

- Lúc 18:26:16 cả hai đường dẫn đã hoạt động sau Start Lab. Cấu hình target group chuyển sang least_outstanding_requests sau khi đối chiếu hai phép đo, không bật stickiness hay slow start. Khi chỉ có một máy, lựa chọn thuật toán không chia tải được.
- Trước khi dừng, kiểm tra một phiên QA, không có phiên khác, không có upload, multipart hoặc truy vấn ứng dụng đang thực hiện. Cả ba voter etcd khỏe, đồng bộ đúng vai trò, trễ 0. Bắt đầu hạ nhóm lúc 18:27:09. Mẫu lỗi đầu lúc 18:27:36. Xác minh 0/0/0 lúc 18:30:04.
- Xác nhận End Lab 18:30:31, thấy Terminated và bấm Start Lab 18:30:37, AWS Ready 18:31:47. Console ban đầu báo từ chối DescribeInstances. Sau khi vào lại, cả Origin và hai DB vẫn Stopped. Phải chọn và khởi động đúng ba máy này. Không khởi động lại máy ASG cũ.
- Lúc 18:34:02, kết nối đầu tiên chỉ đọc, máy thứ hai chưa nhận kết nối. Giá trị 99999 là dấu hiệu chưa đọc được độ trễ. Bộ khôi phục không cấp máy ứng dụng lúc này. Lúc 18:35:04 systemd tự thử lại, trễ về 0 và ASG tự phục hồi 1/1/2. Hoạt động tạo EC2 ghi nhận 18:35:18, không phát sinh lượt tạo EC2 nào trong khoảng End/Start trước đó.
- Hai đường dẫn trả 200 trở lại lúc 18:36:59, khoảng 9 phút 23 giây từ mẫu lỗi đầu, 6 phút 22 giây từ Start Lab. Các mốc có sai số lấy mẫu khoảng 16 giây. Origin xác nhận Verified (1, 1, 2) lúc 18:37:30 và xóa trạng thái bảo trì. Kết quả là khôi phục ứng dụng tự động sau khi ba máy nền chạy, chưa phải khởi động toàn bộ Lab tự động.
- Máy mới chạy image d6346bb, cloud-init hoàn tất, portal healthy, DB chính qua TLS 1.3. Phiên cũ vẫn đọc được trang thiết bị và tệp đúng SHA-256 sau chu kỳ. Xóa tệp và tài khoản QA. Script ban đầu không tính 303 khi logout là thành công, kiểm tra lại bằng cookie cũ nhận 401. Sau dọn dẹp có 15 người dùng, 343 nút, 8 phiên bản, 336 đối tượng S3, không có upload dở. Đã tạo và phục hồi bản sao sạch, kiểm tra đủ 34 khóa ngoại và 336 SHA-256, khôi phục 3,33 giây và tổng kiểm tra 9,89 giây.

## Kiểm tra cuối đợt

- Đã thu hồi đúng quy tắc SSH tạm TCP 22 của PC bằng ID và kiểm tra mọi quy tắc khác giữ nguyên. cloudbox-origin-sg chỉ còn hai quy tắc inbound TCP 2379–2380. Không xóa khóa SSH hay thay đổi nhóm khác. Đã dọn bản tạm chứa cookie trên Origin và PC.
- Trong khoảng bảo trì, cảnh báo HealthyHostCount và HTTPCode_ELB_5XX_Count đã kích hoạt. Lúc 18:40, API target đã báo healthy, nhưng trạng thái cảnh báo còn phản ánh cửa sổ trước đó. Không vô hiệu hóa cảnh báo. Giữ CloudWatch và SNS, không đăng ký email.
- Sau khi rời Lab, luôn dùng quy trình hạ ASG trước khi bấm End. Không thể đảm bảo cùng kết quả nếu hết giờ đột ngột. Khi chỉ còn một máy ứng dụng, mất máy có thể khiến dịch vụ gián đoạn trong lúc ASG thay thế.
