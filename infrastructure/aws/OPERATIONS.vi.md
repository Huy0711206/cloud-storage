# Vận hành CloudBox trên AWS Academy

## Đường đi của yêu cầu

```mermaid
flowchart LR
    Browser --> Cloudflare
    Cloudflare --> OriginTunnel
    Cloudflare --> AppTunnel
    OriginTunnel --> ALB
    AppTunnel --> ALB
    ALB --> ASG["ASG 1–2 EC2 (CPU 60%)"]
    ASG --> Primary
    Primary -->|TLS, sync| Standby
    ASG -->|multipart qua backend| S3
    Browser -->|PUT ký trước| S3
    ASG -->|blob hoàn chỉnh| S3
    Origin -->|pg_dump, SHA256| S3
    Origin --> CloudWatch --> SNS
```

Origin chạy connector, sao lưu và thu thập số liệu. Launch Template 7 dùng S3 trực tiếp và hỗ trợ upload qua backend. Không quay về phiên bản 5 hoặc 6 khi NFS đã tắt. Trước khi cần quay về 6, khôi phục export, dịch vụ và quyền 2049 riêng cho nhóm app, kiểm tra mount và phiên upload dở.

## Phiên Lab và cảnh báo

- Start Lab, chờ đèn xanh và kiểm tra IP bằng Console. Luôn xác minh host key đã ghim. Chỉ cho SSH từ IP quản trị được duyệt trong thời gian thao tác, gỡ đúng rule tạm khi kết thúc.
- Kiểm tra Primary ghi được, Standby đang recovery, hai cờ CLOUDBOX_MULTIPART và CLOUDBOX_DIRECT bằng 1, timer backup và metrics active. Xem ASG Activity, ALB Target Health và cloud-init trước khi thay máy. Đợi /readyz và /login cùng trả 200 qua ALB và HTTPS. 1033 cần kiểm tra kết nối tunnel. Với 503, xem số target sẵn sàng trước khi điều chỉnh ASG. Không chuyển về database cũ trên Origin.
- Dashboard CloudBox gồm 12 biểu đồ. Các alarm gửi tới cloudbox-operations. Cần xác nhận subscription riêng để nhận email. Khi Lab dừng, thiếu dữ liệu có thể kích hoạt alarm. CPU tính trên nhóm app, RAM và đĩa chỉ đo Origin. ReplicationLag=99999 là mất kết nối, thiếu số đo hoặc mất streaming. Xem trực tiếp pg_stat_replication khi có cảnh báo.
- Chi phí cần theo dõi gồm 4 EC2 khi tải thấp, 5 khi tăng tải, EBS, IPv4, ALB/LCU, CloudWatch custom metrics, alarm, SNS, request S3, dung lượng các phiên bản và truyền dữ liệu. Kiểm tra số dư Lab trước và sau mỗi buổi. Không suy ra chi phí từ thời gian Lab đơn thuần.

## Dựng lại cấu hình

Thư mục private và CSV nằm ngoài Git. Dùng render.py --help với thông số đã kiểm tra trong Console để tạo private/rendered. SHA256 lấy từ artifact đã xác minh. Không đặt mật khẩu vào đối số. Cài cert công khai của Primary qua kênh đã xác thực tại /opt/cloudbox/private/primary.crt trên Origin. Không sao chép server.key. Cấu hình SSM phải là SecureString. User data nền v3 tương ứng LT v4. refresh_tls.py chỉ dành cho bước nâng từ v4 sau khi đặt CLOUDBOX_REVIEWED_USER_DATA trỏ tới bản nền đã đối chiếu. Script tạo phiên bản mới và không đổi ASG. LT v5 đang dùng chứng chỉ ghim với verify-full. Gia hạn trước 15/12/2027 UTC và cập nhật cả client lẫn launch template khi thay chứng chỉ.

Cài cloudbox_ops.py và host_metrics.py dưới /opt/cloudbox/monitor, metrics.env dưới /opt/cloudbox/private. Áp dụng replication.sql đã render trên portal bằng chủ DB, kiểm tra chỉ cloudbox_backup và chủ sở hữu gọi được hàm. Cài service/timer tương ứng trong /etc/systemd/system. Backup dùng backup-daily.py tại /usr/local/sbin/cloudbox-backup-next.py và drop-in primary.conf. Xác minh CLOUDBOX_PRIMARY trước khi bật timer, phiên bản này dừng nếu thiếu địa chỉ DB. Chạy systemctl daemon-reload rồi kiểm tra timer, journal và thời gian bản dump mới nhất.

## Khôi phục và chuyển đổi DB

1. S3 giữ phiên bản cũ 30 ngày và hủy multipart bỏ dở sau 7 ngày. Bản dump lúc 02:00 Việt Nam xoay theo ngày UTC. DB và blob cùng bucket, không có bản chống xóa độc lập. Dùng restore_check.py trên Origin, với Docker, postgres:16-alpine có sẵn và quyền đọc S3. Công cụ kiểm tra SHA-256, restore vào tmpfs cô lập rồi kiểm tra mọi blob được tham chiếu. Tăng dung lượng QA nếu DB vượt giới hạn 192 MiB. Không dùng để ghi đè production.
2. Khi mất Primary, chặn ghi và cô lập máy cũ trước khi promote. Ghi lại WAL cuối, so sánh pg_last_wal_receive_lsn() và pg_last_wal_replay_lsn(), chờ replay bắt kịp. Nếu chưa xác định phần ghi bị mất, giữ chế độ bảo trì và đánh giá RPO với chủ dữ liệu. Không cho hai Primary cùng ghi.
3. Trên Standby đã kiểm tra, thực hiện SELECT pg_promote(true, 60), xác minh pg_is_in_recovery() là false. Cập nhật chứng chỉ đúng SAN, quyền truy cập, endpoint SSM, backup.pgpass, drop-in, metrics và LT mới. Kiểm tra TLS, số bản ghi, tệp, đơn hàng và sao lưu trước khi mở ghi. Dựng Standby mới từ Primary vừa promote. Không khởi động lại máy cũ với vai trò ghi.
4. Nếu phải phục hồi từ dump, khôi phục sang máy mới cô lập, dựng lại role và quyền, đối chiếu từng blob với phiên bản đúng tại thời điểm backup. Chỉ chuyển đường ghi sau kiểm tra toàn vẹn. Diễn tập promote riêng, không thử trực tiếp trên DB phục vụ.

## Phát hành và rollback

CI chạy kiểm thử rồi đóng gói image linux/amd64, lưu artifact ba ngày. Xác minh sha256sum -c portal.sha256 trước khi tải lên cloudbox-release/<sha256>.gz. Dùng LT có TLS đã kiểm tra làm nền và chỉ đổi digest của image. Không chạy lại user data cũ lên production. Ghi lại LT, digest, trạng thái migration và desired trước triển khai.

Lab từ chối StartInstanceRefresh. Trong cửa sổ tải thấp, đổi phiên bản LT của nhóm, tăng desired từ 1 lên 2 và giữ máy cũ. Chờ cloud-init hoàn tất, kiểm tra TLS, mount, tunnel, cả hai target healthy và probe. Nếu thất bại, khôi phục LT trước, chỉ loại máy thử sau khi máy cũ healthy. Nếu đạt, giữ máy mới khi giảm desired, kiểm tra lại phiên bản thực tế và đặt mặc định LT. Khi cần rollback sau khi máy cũ đã rời nhóm, thực hiện chu kỳ tương tự với digest trước và cấu hình TLS hiện tại. Kiểm tra tương thích schema trước rollback. Không hạ DB hoặc xóa volume để quay lui ứng dụng.

## Đồng bộ PostgreSQL và kiểm thử riêng

Primary dùng synchronous_commit=on và synchronous_standby_names='FIRST 1 (cloudbox_standby)'. Khi mất standby, giao dịch có thể chờ ở SyncRep. Kiểm tra pg_stat_replication, pg_stat_activity và pg_stat_wal_receiver. Khôi phục kết nối replication trước khi cho phép ghi tiếp. Nếu yêu cầu hết thời gian chờ, đối chiếu trạng thái giao dịch trước khi thử lại. Không tự hạ xuống async.

Chạy thử trong thư mục ha trên máy Linux có Docker với quyền tạo mạng nội bộ và chown tệp tạm.

~~~sh
docker build -t cloudbox-patroni:qa .
docker pull gcr.io/etcd-development/etcd:v3.6.5
python3 rehearse.py
QA_PAUSE=1 python3 rehearse.py
~~~

Đây là cụm tạm độc lập. Chưa bật tự chuyển vai trò trên dữ liệu thật. Trước khi chuyển, cần kiểm tra cô lập primary cũ, quorum qua TLS, kết nối ứng dụng và backup tới đúng leader, khôi phục sau đổi timeline và sau khi Lab bật lại. Không dùng thông tin xác thực, mạng HTTP hoặc quy tắc trust của bài thử trên các máy thật.