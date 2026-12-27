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
    ASG -->|TLS read-write| Leader
    Leader -->|TLS, sync| Standby
    Leader --> etcd
    Standby --> etcd
    Origin --> etcd
    ASG -->|multipart qua backend| S3
    Browser -->|PUT ký trước| S3
    ASG -->|blob hoàn chỉnh| S3
    Origin -->|pg_dump, SHA256| S3
    Origin --> CloudWatch --> SNS
```

Origin chạy connector, sao lưu và thu thập số liệu. Từ Launch Template 7, ứng dụng dùng S3 trực tiếp và hỗ trợ upload qua backend. Không quay về phiên bản 5 hoặc 6 khi NFS đã tắt. Trước khi cần quay về 6, khôi phục export, dịch vụ và quyền 2049 riêng cho nhóm app, kiểm tra mount và phiên upload dở.

## Phiên Lab và cảnh báo

- Start Lab, chờ đèn xanh và kiểm tra IP bằng Console. Luôn xác minh host key đã ghim. Chỉ cho SSH từ IP quản trị được duyệt trong thời gian thao tác, gỡ đúng rule tạm khi kết thúc.
- Kiểm tra Primary ghi được, Standby đang recovery, hai cờ CLOUDBOX_MULTIPART và CLOUDBOX_DIRECT bằng 1, timer backup và metrics active. Xem ASG Activity, ALB Target Health và cloud-init trước khi thay máy. Đợi /readyz và /login cùng trả 200 qua ALB và HTTPS. 1033 cần kiểm tra kết nối tunnel. Với 503, xem số target sẵn sàng trước khi điều chỉnh ASG. Không chuyển về database cũ trên Origin.
- Dashboard CloudBox gồm 12 biểu đồ. Các alarm gửi tới cloudbox-operations. Cần xác nhận subscription riêng để nhận email. Khi Lab dừng, thiếu dữ liệu có thể kích hoạt alarm. CPU tính trên nhóm app, RAM và đĩa chỉ đo Origin. ReplicationLag=99999 là mất kết nối, thiếu số đo hoặc mất streaming. Xem trực tiếp pg_stat_replication khi có cảnh báo.
- Chi phí cần theo dõi gồm 4 EC2 khi tải thấp, 5 khi tăng tải, EBS, IPv4, ALB/LCU, CloudWatch custom metrics, alarm, SNS, request S3, dung lượng các phiên bản và truyền dữ liệu. Kiểm tra số dư Lab trước và sau mỗi buổi. Không suy ra chi phí từ thời gian Lab đơn thuần.

## Dựng lại cấu hình

Thư mục private và CSV nằm ngoài Git. Dùng render.py --help với thông số đã kiểm tra trong Console để tạo private/rendered. SHA256 lấy từ artifact đã xác minh. Không đặt mật khẩu vào đối số. Cài cert công khai của Primary qua kênh đã xác thực tại /opt/cloudbox/private/primary.crt trên Origin. Không sao chép server.key. Cấu hình SSM phải là SecureString. User data nền v3 tương ứng LT v4. refresh_tls.py chỉ dành cho bước nâng từ v4 sau khi đặt CLOUDBOX_REVIEWED_USER_DATA trỏ tới bản nền đã đối chiếu. Script tạo phiên bản mới và không đổi ASG. LT v5 đã dùng chứng chỉ ghim với verify-full. Gia hạn trước 15/12/2027 UTC và cập nhật cả client lẫn launch template khi thay chứng chỉ.

Cài cloudbox_ops.py và host_metrics.py dưới /opt/cloudbox/monitor, metrics.env dưới /opt/cloudbox/private. Áp dụng replication.sql đã render trên portal bằng chủ DB, kiểm tra chỉ cloudbox_backup và chủ sở hữu gọi được hàm. Cài service/timer tương ứng trong /etc/systemd/system. Backup dùng backup-daily.py tại /usr/local/sbin/cloudbox-backup-next.py và drop-in primary.conf. Xác minh CB_ORIGIN_IP và CLOUDBOX_PRIMARY trước khi bật timer, phiên bản này dừng nếu thiếu địa chỉ DB. Chạy systemctl daemon-reload rồi kiểm tra timer, journal và thời gian bản dump mới nhất.

## Khôi phục và chuyển đổi DB

1. S3 giữ phiên bản cũ 30 ngày và hủy multipart bỏ dở sau 7 ngày. Bản dump lúc 02:00 Việt Nam xoay theo ngày UTC. DB và blob cùng bucket, không có bản chống xóa độc lập. Dùng restore_check.py trên Origin, với Docker, postgres:16-alpine có sẵn và quyền đọc S3. Công cụ kiểm tra SHA-256, restore vào tmpfs cô lập rồi kiểm tra mọi blob được tham chiếu. Tăng dung lượng QA nếu DB vượt giới hạn 192 MiB. Không dùng để ghi đè production.


2. Nếu phải phục hồi từ dump, khôi phục sang máy mới cô lập, dựng lại role và quyền, đối chiếu từng blob với phiên bản đúng tại thời điểm backup. Chỉ chuyển đường ghi sau kiểm tra toàn vẹn. Diễn tập promote riêng, không thử trực tiếp trên DB phục vụ.

## Phát hành và rollback

CI chạy kiểm thử rồi đóng gói image linux/amd64, lưu artifact ba ngày. Xác minh sha256sum -c portal.sha256 trước khi tải lên cloudbox-release/<sha256>.gz. Dùng LT có TLS đã kiểm tra làm nền và chỉ đổi digest của image. Không chạy lại user data cũ lên production. Ghi lại LT, digest, trạng thái migration và desired trước triển khai.

Lab từ chối StartInstanceRefresh. Trong cửa sổ tải thấp, đổi phiên bản LT của nhóm, tăng desired từ 1 lên 2 và giữ máy cũ. Chờ cloud-init hoàn tất, kiểm tra TLS hai máy DB, S3, tunnel, cả hai target healthy và probe. Nếu thất bại, khôi phục LT trước, chỉ loại máy thử sau khi máy cũ healthy. Nếu đạt, giữ máy mới khi giảm desired, kiểm tra lại phiên bản thực tế và đặt mặc định LT. Khi cần rollback sau khi máy cũ đã rời nhóm, thực hiện chu kỳ tương tự với digest trước và cấu hình TLS hiện tại. Kiểm tra tương thích schema trước rollback. Không hạ DB hoặc xóa volume để quay lui ứng dụng.

## Cụm PostgreSQL do Patroni điều phối

Tên cloudbox_primary và cloudbox_standby chỉ tên máy ban đầu. Sau khi chuyển vai trò, xác định leader qua DCS, REST và SQL trước khi thao tác. Không khởi động cb-primary hoặc cb-standby cũ cùng volume cb_pg. Không chạy pg_promote, xóa khóa DCS, hạ xuống async, reinit hoặc chạy pg_resetwal để xử lý sự cố.

### Kiểm tra

- Trên mỗi máy DB, chạy `sudo docker exec cb-ha patronictl -c /ha/patroni.yml list -f json`. Cần một Leader và một Sync Standby cùng timeline. Kiểm tra `show-config` với cùng tham số. DCS có synchronous_mode và synchronous_mode_strict bật, synchronous_node_count bằng 1, maximum_lag_on_failover bằng 0, check_timeline bật, TTL 40 giây và loop_wait 5 giây.
- Kiểm tra `sudo docker exec cb-ha psql -U cloud -d portal -Atc "select pg_is_in_recovery();show synchronous_commit;show synchronous_standby_names;show wal_log_hints"`. Trên leader đối chiếu pg_stat_replication, flush_lsn và replay_lsn. Trên standby xem pg_stat_wal_receiver. Trạng thái sync trong PostgreSQL chưa đủ để kết luận Patroni đã cấp quyền tiếp quản. Phải đối chiếu cả DCS.
- Trên leader, `cat /sys/class/watchdog/watchdog0/state` phải là active. Chế độ required dùng softdog với safety_margin -1. Đây là watchdog phần mềm, không bảo đảm cô lập khi cả kernel hoặc hypervisor bị treo. Khi mất khóa có thể xảy ra khởi động lại máy DB.
- Mỗi máy chạy cb-etcd qua 2379 và 2380, chỉ cho IP riêng của thành viên cụm. Cổng 8008 chỉ cho các máy HA qua TLS hai chiều. Origin giữ khóa cấp chứng chỉ trong /opt/cloudbox/ha/issuer. Không sao chép vào Git. Chứng chỉ node có hạn 365 ngày. Kiểm tra cả hai bộ TLS PostgreSQL và HA trước khi thay. Duy trì CA cũ trong giai đoạn đổi.
- Hai trong ba thành viên etcd ở cùng vùng sẵn sàng. Mất cả vùng đó làm cụm không đủ đa số, không được ép promote. Nếu AWS Lab ngừng toàn bộ, không có máy nào phục vụ. Sau Start Lab, kiểm tra thời gian hệ thống, docker, softdog, quorum, leader, synchronous standby, TLS, backup và target ASG.
- Khi không đủ bản sao, giao dịch ghi có thể chờ SyncRep. Ứng dụng hoặc người dùng có thể hết thời gian chờ trước khi biết kết quả. Đối chiếu giao dịch trước khi thử lại, đặc biệt với thanh toán. Không tự động phát lại yêu cầu ghi.
- Khi máy cũ trở lại, Patroni có thể dùng pg_rewind. Nếu thiếu WAL hoặc không xác định được timeline, dừng phục hồi tự động, giữ nguyên dữ liệu, xác minh bản sao độc lập và điều tra trước khi dựng lại máy phụ.
- HADegraded kiểm tra cả ba voter và vai trò qua REST. ReplicationLag yêu cầu streaming, sync và đúng máy. Cả hai chỉ số do Origin gửi. Không dùng riêng /readyz làm bằng chứng có thể ghi đồng bộ.

### Tệp triển khai

Các script trong ha dành cho cấu hình hiện có, không phải trình chạy lại sau reboot. Đặt CB_PRIMARY_IP, CB_STANDBY_IP, CB_ORIGIN_IP, CB_SYSTEM_ID và CB_HA_IMAGE trong tệp riêng trên máy triển khai. Xác minh system_identifier, digest image, chứng chỉ và quyền trước mọi thao tác. Các script cần Linux, Docker và Python 3.

1. voter.py request tạo CSR trên từng máy. Kiểm tra hash trước khi dùng voter.py issue trên Origin. Chỉ phân phối CA công khai và chứng chỉ tương ứng. Dùng voter.py start rồi health kèm tên máy origin, primary hoặc standby.
2. member.py chuẩn bị cấu hình cho primary hoặc standby đang chạy. watchdog.sh thiết lập thiết bị trước docker. adopt.sh thực hiện bàn giao một lần, có kiểm tra trước khi dừng máy cũ. Chỉ nhận bàn giao máy phụ khi leader đã được xác minh. Các tệp cấu hình ban đầu lưu trong /opt/cloudbox/ha/adopted, không chứa bản sao dữ liệu. Không phục hồi cấu hình cũ khi timeline đã đổi.
3. ha_template.py tạo phiên bản ứng dụng lấy LT 7 làm nền. Phải có db-pair.crt gồm hai chứng chỉ PostgreSQL, db-pair.pgpass gồm hai dòng đúng IP với quyền 0600 trên Origin. render.py --ha-origin tạo settings cho backup và metrics. CLOUDBOX_PRIMARY chứa hai địa chỉ cách nhau bằng dấu phẩy. Chọn read-write, verify-full. Thay đổi địa chỉ cần cập nhật cả SAN, DCS, SG, pg_hba, pgpass, LT và giám sát.
4. Kiểm thử tách biệt với `python3 ha/test_settings.py`. Từ thư mục ha trên máy Linux kiểm thử riêng với Docker:

~~~sh
docker build -t cloudbox-patroni:qa .
docker pull gcr.io/etcd-development/etcd:v3.6.5
python3 rehearse.py
QA_PAUSE=1 python3 rehearse.py
~~~

Mạng HTTP trong bài thử chỉ dùng trong Docker nội bộ và không mở cổng ra ngoài.

## Phiên trình duyệt và vận hành Lab từ LT 11

Ứng dụng dùng cookie ký kèm mã phiên ngẫu nhiên. Bảng web_sessions được tạo bổ sung bởi SQLAlchemy khi khởi động. Cookie trước LT 11 phải đăng nhập lại. Mỗi phiên có thời hạn tối đa 7 ngày tính từ lúc đăng nhập. Đổi hoặc đặt lại mật khẩu và khóa tài khoản thu hồi toàn bộ phiên. Trong Tài khoản & bảo mật, người dùng có thể thu hồi từng phiên khác hoặc mọi phiên khác. Tên thiết bị chỉ là suy đoán từ User-Agent.

Tránh phục hồi trực tiếp LT 10 sau khi đã có người dùng LT 11. Bản cũ chỉ kiểm tra uid, có thể chấp nhận lại cookie đã thu hồi. Nếu cần quay lui, giữ phần kiểm tra web_sessions hoặc thay khóa ký của tất cả máy trước khi nhận lưu lượng và yêu cầu đăng nhập lại. Không xóa bảng khi quay lui.

### Kết thúc và khôi phục Lab

Chỉ chạy khi không còn người dùng thao tác hoặc tải tệp. Báo trước khoảng thời gian ngừng phục vụ. Trên Origin kiểm tra rồi xem trước bằng hai lệnh đầu. Lệnh cuối dừng ứng dụng.

    sudo python3 /opt/cloudbox/monitor/lab_capacity.py status
    sudo python3 /opt/cloudbox/monitor/lab_capacity.py end
    sudo python3 /opt/cloudbox/monitor/lab_capacity.py end --apply

Công cụ yêu cầu nhóm ổn định 1/1/2, kiểm tra S3, tunnel, HA và tuổi backup, lưu trạng thái tại /opt/cloudbox/private/asg-before-lab.json và đặt Min/Desired/Max về 0/0/0 để ngăn cả chính sách CPU tạo lại máy. Chờ Verified rồi mới End Lab. Nếu Lab tự hết giờ trước bước này, ASG vẫn có thể tạo lại máy.

Sau Start Lab, Origin chạy cloudbox-lab-resume.service khi có bản ghi trên. Dịch vụ kiểm tra điều kiện trước khi khôi phục 1/1/2, chờ target Healthy và kiểm tra /login cùng /readyz. Nếu bản sao, tunnel hoặc sao lưu chưa đạt yêu cầu, xử lý nguyên nhân rồi chạy lại.

    sudo journalctl -u cloudbox-lab-resume.service
    sudo python3 /opt/cloudbox/monitor/lab_capacity.py start --apply

Nếu cần cứu hộ sau khi đã kiểm tra HA nhưng công cụ lỗi, đặt Min 1, Desired 1, Max 2 trong cloudbox-asg. Xác minh target và trang công khai, sau đó chạy lại start --apply để hoàn tất. Giữ ASG và Launch Template hiện có.

CloudBox-ASGLaunchAttempts theo dõi số lần ASG bắt đầu tạo EC2 trong 15 phút, lấy mẫu mỗi phút từ Origin. Từ 3 lần sẽ báo CloudWatch/SNS. Khi Origin tắt, số liệu này cũng dừng. Không có người nhận email.

Chỉ chạy benchmark_alb.py trên Origin trong cửa sổ kiểm thử riêng khi có hai máy ứng dụng khỏe, Min/Desired/Max 2/2/2 và tài khoản thử dạng cb-qa-…@example.invalid. Chạy từ thư mục nhà, tệp qa-devices/account quyền 0600 gồm email và mật khẩu thử cách nhau bằng khoảng trắng. Chạy benchmark_report.py sau khi CloudWatch có đủ dữ liệu. Nếu tiến trình bị ngắt, kiểm tra thuật toán và trả ASG về 1/1/2. Hủy các upload thử còn chờ, thu hồi phiên, xóa đúng dữ liệu thử và tệp xác thực thử.

## Kinh nghiệm vận hành LT 12 ngày 17/12/2026

### Kiểm tra từ 18/12/2026

Sau Start Lab, nếu có bản ghi bảo trì, dịch vụ resume chỉ khôi phục đúng nhóm và mẫu đã lưu. Khi hết giờ đột ngột, ASG tự thử tạo máy theo lịch AWS. Không hạ desired về 0 để ép thử lại. Trên Origin, cloudbox-boot-check.service kiểm tra sau resume và thử lại mỗi phút khi lỗi, tối đa 40 lần trong ba giờ. Kiểm tra thủ công sau phát hành bằng lệnh sau.

    sudo python3 /opt/cloudbox/monitor/lab_capacity.py verify
    sudo journalctl -b -u cloudbox-boot-check -u cloudbox-lab-resume
    sudo systemctl list-timers cloudbox-restore-check.timer
    sudo journalctl -u cloudbox-restore-check

Chỉ chấp nhận ASG có 1 hoặc 2 máy InService đúng phiên bản LT cố định, khớp tập target healthy, HA tốt, trễ tối đa 60 giây, backup tối đa 26 giờ, S3 truy cập được và cả hai đường dẫn trả 200. Nếu S3 lỗi, dừng phát hành kể cả khi login còn hoạt động. HeadBucket chưa chứng minh quyền ghi. Khi phát hành, ghi SHA Git, SHA-256 gói, LT cũ và mới. Nếu máy mới sai phiên bản hoặc không đạt kiểm tra sau thời gian khởi động trong khi máy cũ tốt, dừng refresh và quay lại LT đã xác minh theo báo cáo bên dưới. Nếu lỗi chung ở DB hoặc S3, xử lý phụ thuộc trước.

Timer restore chạy sau 15 phút từ lúc boot và mỗi ngày khi máy bật. Bỏ qua nếu dấu restore-verified trong thư mục private mới hơn 7 ngày. Nếu Lab chạy ngắn, chạy sudo systemctl start cloudbox-restore-check.service. Kiểm tra nhật ký khi dump vượt 64 MiB, hơn 2.000 đối tượng hoặc tổng dung lượng khai báo vượt 1 GiB. Không bỏ giới hạn tự động. PostgreSQL kiểm thử dùng tmpfs và không có mạng. Script trên Origin đọc S3. Đối chiếu số đối tượng có digest với tổng số.

Quay lui riêng đợt này trên Origin bằng cách dừng và tắt hai unit mới dưới đây khi không có restore đang chạy. Giữ dịch vụ resume và lịch sao lưu hiện hữu.

    sudo systemctl disable --now cloudbox-boot-check.service cloudbox-restore-check.timer
    sudo install -m644 /opt/cloudbox/monitor/phase5/lab_capacity.previous /opt/cloudbox/monitor/lab_capacity.py

AWS Ready có thể xuất hiện trước khi EC2 chạy. Sau Start Lab, kiểm tra đúng tài khoản, vùng, trạng thái cloudbox-app-01 và hai DB. Nếu vẫn Stopped sau khi phiên ổn định, khởi động ba máy đó và kiểm tra IP mới của Origin bằng Console. Giữ xác minh khóa máy chủ SSH. Không khởi động thủ công máy ứng dụng thuộc ASG.

Khi có bản ghi bảo trì, chờ cloudbox-lab-resume.service kiểm tra HA. Nếu ReplicationLag là 99999, đọc nhật ký cloudbox-metrics.service và kiểm tra vai trò Patroni trước. Chờ lần thử lại sau 60 giây. Không ép promote. Khi nhóm đã chạy, kiểm tra đúng LT, target healthy, /login, /readyz, đăng nhập và tải lại một tệp có SHA-256.

Target group cloudbox-tg dùng least_outstanding_requests. Nếu thông lượng giảm, lỗi tăng hoặc độ trễ xấu đi khi có hai target cùng cấu hình, đổi thuộc tính load_balancing.algorithm.type về round_robin và kiểm tra lại. Xem [số liệu và quy trình quay lui LT](../../artifacts/qa/cloudbox-aws-2026-12-17.md).

### 22/12/2026 — Phục hồi 503 sau khi Lab dừng ngoài quy trình (LT 12)

Origin dùng boot_retry.py trong /opt/cloudbox/monitor và 50-retry.conf trong /etc/systemd/system/cloudbox-boot-check.service.d/ (root, 0644). Sau daemon-reload, boot-check chạy bước này trước verify. Chỉ thử khi uptime 60–1800 giây, nhóm 1/1/2 rỗng, không bảo trì, không suspended, không có target, LT12 và lần gần nhất Failed/Cancelled có Client.InternalError từ ít nhất 60 giây trước. Kiểm tra prerequisites và đọc lại nhóm trước khi yêu cầu desired=1. Tối đa hai lần mỗi boot cách nhau ít nhất 180 giây, đánh dấu trong /run/cloudbox-asg-retry.{0,1}. Khi đổi LT phải rà soát lại điều kiện. Không hạ desired về 0 để thử.

Trước demo trên Origin chạy sudo python3 /opt/cloudbox/monitor/lab_capacity.py verify và kiểm tra trang chủ. Nếu lỗi, xem sudo journalctl -b -u cloudbox-boot-check -u cloudbox-lab-resume và ASG Activity. Đối chiếu RunInstances với Decrypt trong CloudTrail bằng instance ID. Không thay quyền KMS dựa riêng vào Client.InternalError.

Hoàn tác riêng bước thử lại trên Origin (giữ verify và resume):

    sudo mv /etc/systemd/system/cloudbox-boot-check.service.d/50-retry.conf /etc/systemd/system/cloudbox-boot-check.service.d/50-retry.conf.disabled
    sudo systemctl daemon-reload
    sudo systemctl start cloudbox-boot-check.service

### 25/12/2026 — Phục hồi khi có máy Standby LT12

Áp dụng mục này thay cho điều kiện nhóm rỗng chỉ dùng LT12 ở trên. Trên Origin, cài đồng thời `lab_capacity.py` và `boot_retry.py` từ cùng commit vào `/opt/cloudbox/monitor`. Kiểm tra bằng `sudo systemctl start cloudbox-boot-check.service` và `sudo journalctl -u cloudbox-boot-check -n 20`. Dịch vụ oneshot kết thúc với Result=success là bình thường.

- Chỉ thử lại khi nhóm 1/1/2 dùng LT12, LT13 hoặc LT14, không có máy phục vụ hay đang khởi động, không có target nào và không bảo trì. Cho phép tối đa một máy Healthy ở Standby cùng mẫu LT12. Không đưa máy dự phòng vào phục vụ. Khi thay LT, rà lại danh sách phiên bản được phép.
- Trong giây 20–1800 sau boot, lần Failed hoặc Cancelled gần nhất phải có Client.InternalError và đã qua 60 giây. Kiểm tra S3, tunnel, etcd, HA và độ trễ. Nếu bản sao quá 26 giờ, thử tạo bản sao bằng dịch vụ có sẵn tối đa một lần mỗi boot rồi kiểm tra lại. Nếu còn lỗi, xem journal của cloudbox-backup và cloudbox-metrics. Không bỏ qua kiểm tra.
- Đọc lại cấu hình, danh sách máy, target và hoạt động ASG ngay trước khi yêu cầu lại desired=1. Giữ giới hạn hai lần mỗi boot, cách nhau tối thiểu 180 giây. Lệnh verify không yêu cầu cấp máy hay sao lưu. Lệnh end vẫn từ chối khi còn Standby.
- Khi kiểm tra lỗi 503, đối chiếu HTTPCode_ELB_503_Count với HTTPCode_Target_5XX_Count và lịch sử cấp máy. Khi Lab tắt hoặc chưa có target sẵn sàng, dịch vụ vẫn có thể gián đoạn.
- Để quay lui riêng hai script về mốc trước, lấy hai tệp từ 158fdd7 và giữ ngưỡng uptime 20 giây theo fast-boot.vi.md. Cách cũ sẽ không tự phục hồi với LT14 và Standby. Khi cần quay lui ứng dụng, dùng LT13 theo quy trình phát hành ở trên, giữ nguyên bốn bảng bổ sung và đối chiếu đơn cùng lịch kích hoạt trước khi mở lại thanh toán.

### 25/12/2026 — Start Lab quá sớm và LT15

Nếu Lab báo Ready nhưng web vẫn “Đang kết nối”, trước hết xem trạng thái cloudbox-app-01 và hai máy cloudbox-db. Khi cả ba dừng, trên CloudTrail us-east-1 đối chiếu StopInstances và StartInstances của vai trò vocareum. Lúc 18:54:19 và 18:54:42 giờ Việt Nam ngày 25/12, lệnh thứ hai bị Client.IncorrectInstanceState. Origin tắt nên boot-check chưa thể chạy. Nên chờ cả ba máy về stopped trước lần Start Lab tiếp theo. Tránh bấm End lần nữa khi đang chờ khởi động.

- LT15 kế thừa LT14, giữ nguyên ảnh portal. Trên máy ứng dụng, cloudbox-lab-start.service chạy một lần mỗi boot, tách khỏi quá trình khởi động portal. Dùng journalctl -u cloudbox-lab-start -b để xem kết quả. Chỉ máy InService duy nhất đúng mẫu của nhóm 1/1/2 được phép thử lại. Không bật máy Standby của ASG.
- Chỉ thử một lần với đúng ba ID, VPC và tên đã ghim khi cả ba đều stopped do cùng lệnh dừng. Phải có hai lần đọc cách nhau 30 giây cùng xác nhận lệnh Start của Lab lỗi trạng thái trong 120 giây sau Stop và chưa quá 15 phút. Dừng nếu có lệnh Stop mới, lịch sử thiếu hoặc trạng thái thay đổi. Không có lịch chạy định kỳ. Nếu không có máy ứng dụng, CloudTrail về muộn hoặc thiếu quyền thì cần kiểm tra thủ công.
- Để dựng lại, truyền nội dung UserData đã giải mã của LT14 cùng cấu hình riêng vào lab_start_template.inject. Cấu hình gồm account, vpc, group (ARN nhóm) và targets (ánh xạ ID tới tên của ba máy cố định). Không đưa cấu hình hay UserData thật vào Git. Kiểm tra bash -n và so sánh toàn bộ trường ngoài UserData trước khi ghim nhóm. Cài boot_retry.py tương ứng trên Origin.
- Nếu cần quay lui, ghim lại LT14 và mặc định 14, dùng quy trình thay máy ở trên để máy đang phục vụ khớp mẫu. Trên máy LT15 còn tồn tại có thể dừng và vô hiệu hóa cloudbox-lab-start.service. Trả boot_retry.py về 71bb02d. Giữ nguyên dữ liệu, máy dự phòng và dung lượng nhóm.
- Chỉ xử lý thủ công sau khi xác nhận Lab đang Ready và thực sự cần bật. Nếu lệnh Start thất bại và máy đã dừng hẳn, khởi động đúng ba máy cố định rồi kiểm tra boot-check, HA, ALB và phiên trình duyệt. Thời gian Lab tắt và thời gian máy đang khởi động vẫn có thể gián đoạn.

### LT16 — Phân biệt lệnh dừng máy dự phòng

Dùng LT16 thay LT15 cho lần cấp máy mới. Sau Start Lab thất bại, phiên vocareum/resource có thể gửi StopInstances chỉ cho máy dự phòng LT12. LT15 dừng phục hồi trong trường hợp này. Với LT16 thêm trường standby vào cấu hình, lấy đúng ID của máy Healthy ở Standby LT12 trong nhóm hiện tại. Chỉ bỏ qua sự kiện của đúng phiên tài nguyên này khi đích duy nhất là máy dự phòng đã ghim. Lệnh dừng từ phiên Lab, máy khác, cả nhóm hoặc một trong ba máy cố định vẫn chặn phục hồi. Khi thay máy dự phòng, đối chiếu lại ID trước khi dựng mẫu. Kiểm tra và quay lui về LT14 như trên.

### LT17 — Kiểm tra trước khi cài Docker

Mẫu này chỉ dùng cho gói 158fdd7 trên nền LT14 và danh sách máy của LT16. Khi AMI đã có boto3, dịch vụ kiểm tra chạy ngay trước apt. Cùng lúc đó máy tải gói từ S3, kiểm tra SHA-256 và chuẩn bị cấu hình trong thư mục riêng. Máy phải đợi cả hai việc thành công mới được nạp image. Nếu thiếu boto3, máy vẫn cài các gói như cũ rồi mới chạy hai bước này.

Khi máy đang dừng hoặc nhóm còn chuyển trạng thái, thử lại sau 5 giây trong 30 giây đầu. Các lần này không tính là xác nhận. Giới hạn chờ cộng dồn 390 giây, tối đa 14 cặp truy vấn CloudTrail và vẫn cần hai xác nhận giống nhau cách nhau 30 giây. Thay đổi sau lần xác nhận đầu sẽ hủy phục hồi. End Lab đơn lẻ không đủ điều kiện.

Trên Origin, đặt fast_boot.py, lab_start.py, lab_start_template.py và boot_retry.py cùng thư mục ngoài monitor, kiểm tra hash theo commit. Dùng sudo python3 -B fast_boot.py check để dựng thử. Chỉ khi đúng phiên bản, HA, backup, target và trang công khai đều tốt mới chạy create. So sánh toàn bộ LT17 trước khi cài boot_retry.py vào /opt/cloudbox/monitor và chạy activate. Không thay dung lượng hoặc ép thay máy. Máy LT16 đang chạy vẫn giữ nguyên đến lần thay tự nhiên. Sau lần khởi động, dùng lab_capacity.py verify và kiểm tra journal của cloudbox-lab-start.

Để quay lui, dùng cùng bộ script và lệnh rollback khi nhóm và phiên bản mặc định cùng là 17. Xác minh cả hai đã về 16, khôi phục boot_retry.py từ 30c64c1 rồi đối chiếu lại sau lần thay máy tự nhiên. Nếu AWS chỉ hoàn thành một phần, đối chiếu độc lập phiên bản của ASG và mặc định trước khi trả từng giá trị về 16. Giữ LT14, LT16 và máy Standby LT12.

### Portal tạm trên Origin trong lúc chờ LT17

Chỉ áp dụng cho đúng mẫu LT17 và gói 158fdd7 đã kiểm tra. Mặc định Nginx vẫn qua ALB. Portal tạm dùng cùng image, cùng S3 và cặp PostgreSQL TLS, cổng 18081 chỉ xuất bản trên loopback. Giới hạn 480 MiB và 0,65 CPU, bỏ quyền Linux, tắt bảo trì lặp, không seed hay tạo bảng. Kiểm tra schema và dấu mốc di trú trước khi phục vụ. SSM phải còn đúng phiên bản 1. Nếu đổi image, tham số SSM, chứng chỉ, ASG hoặc mẫu máy, hãy vô hiệu hóa dịch vụ và đánh giá lại.

Khi khởi động, nếu PostgreSQL chưa đồng bộ hoặc bản sao lưu chưa đạt yêu cầu, Portal tạm kiểm tra lại tối đa ba lần, cách nhau 5 giây. Chỉ dịch vụ kiểm tra khởi động hiện có được yêu cầu làm mới bản sao lưu. Portal vẫn phải thấy HADegraded bằng 0, độ trễ từ 0 đến 60 giây và bản sao lưu không quá 26 giờ. Nếu hết lượt, gặp lỗi khác hoặc ALB đã sẵn sàng, giữ tuyến mặc định và dọn Portal tạm. Chế độ check chỉ kiểm tra một lần. Xem các dòng Origin waiting trong nhật ký cùng thời điểm chạy cloudbox-backup.service.

1. Trên Origin, đặt bộ LT17 đã xác minh cùng origin_boot.py và cloudbox-origin-boot.service trong /opt/cloudbox/boot17 của root. Chạy sudo python3 -B origin_boot.py cache để tải đúng một lần từ kho phát hành. Chỉ đổi nhãn ngoài thành cloudbox-origin:158fdd7, đối chiếu cả SHA-256 gói và ID image. Không thay nhãn cũ.
2. Dùng tham số check để chạy thử cục bộ, xác minh /login, /readyz, HA, độ trễ và backup. Lệnh install lặp lại kiểm tra, xác thực cú pháp Nginx, giữ nguyên cấu hình đang chạy và bật dịch vụ cho lần khởi động kế tiếp. Không khởi động lại tunnel hoặc ALB để thử.
3. Khi khởi động, dịch vụ chỉ xét 180 giây đầu, còn ít nhất 900 MiB RAM và không có bảo trì. Định tuyến tạm qua tệp trong /dev/shm của proxy. Sau hai lần thấy đúng target Healthy và ALB trả 200, Nginx reload về ALB, đợi worker cũ thoát rồi dừng Portal. Sau 420 giây chưa đạt, trả đường về ALB và kiểm tra sự cố. Nếu ASG chậm, đường mặc định có thể còn gián đoạn. Theo dõi journalctl -b -u cloudbox-origin-boot -o short-monotonic và X-CloudBox-Route. Cuối cùng kiểm tra lab_capacity.py verify, docker ps và phiên trình duyệt. Không dùng HTTP 200 của trang chờ để tính thời gian.
4. Khi cần quay lui, chạy sudo python3 -B origin_boot.py rollback trước bước trả mẫu về LT16. Lệnh này tắt dịch vụ và đặt lại cấu hình gốc trên đĩa. Kiểm tra đường ALB, không còn container tạm hoặc tệp định tuyến trong /dev/shm. Bind của tiến trình đang chạy được cập nhật khi container khởi động lần sau. Giữ bộ script và bản cấu hình đã xác minh để đối chiếu.

### LT12 Standby — Chờ đường ALB trước khi kết nối

Máy Standby vẫn có thể được Academy bật lại. Docker với chính sách unless-stopped sẽ khởi động cb-redundant-tunnel ngay cả khi ALB chưa phục vụ được. Khi đó một phần yêu cầu bị trả 502 hoặc 503 dù Origin đã sẵn sàng. Không bật thủ công máy con, không sửa phiên bản LT12 và không dùng bước này cho các máy mới của ASG.

Trên đúng máy Standby đã được phê duyệt và đang chạy, đặt standby_tunnel.py và cloudbox-standby-tunnel.service trong /opt/cloudbox/standby-gate của root. Đối chiếu SHA-256. Chạy sudo python3 -B standby_tunnel.py prepare để xác thực cấu hình, kiểm tra đường phụ và lưu ID hai container cùng chính sách cũ vào previous.json. Không ghi đè bản này nếu container đã thay đổi. Lệnh apply chỉ chuyển quyền khởi động lại connector sang systemd, không dừng connector đang chạy, không thay token, cấu hình tunnel, proxy hoặc trạng thái ASG.

Khi connector chưa chạy, dịch vụ chờ hai lần GET /readyz trực tiếp qua cb-tunnel-proxy đều trả 200 và nhãn alb-secondary cách nhau 5 giây. Nếu gặp lỗi hoặc chuyển hướng, đếm lại từ đầu. Trong lúc chờ chỉ có Origin phục vụ sớm. Khi connector đang chạy, docker wait theo dõi nó. Nếu thoát, systemd kiểm tra lại điều kiện trước khi bật. Kiểm tra journalctl -b -u cloudbox-standby-tunnel và thời điểm docker inspect của connector. Khi đổi container, phải xem lại cấu hình đã lưu.

Quay lui bằng sudo python3 -B /opt/cloudbox/standby-gate/standby_tunnel.py rollback ngay trên máy đó. Xác minh dịch vụ đã tắt, chính sách cũ là unless-stopped, connector đang chạy, đường phụ và đường chính trả 200. Khôi phục chỉ tác động việc tự khởi động của connector, không phục hồi snapshot hoặc thay đổi dữ liệu. Nếu cần dừng riêng connector để bảo trì, dừng dịch vụ trước.

### LT18 — Phát hành thanh toán và giữ nguyên chính sách kho

LT18 dùng nguyên cấu hình LT17, chỉ thay SHA-256 của gói ứng dụng. Bản này ghép bốn tệp thanh toán trong bản đã kiểm thử `5296444` với nền `158fdd7`. Dùng `features/billing/routes.py` và `features/payments/{routes,sandbox,vnpay}.py` dưới `apps/portal/backend/app`. Giữ nguyên giao diện và `features/storage/quota_policy.py` của bản đang chạy. Các tệp trên phải khớp cả Git lẫn gói CI. Dùng Docker với nền `cloudbox-origin:158fdd7` đã xác minh, chỉ COPY bốn tệp vào đường dẫn cũ, không lấy cấu hình máy chủ vào gói. Kiểm tra các lớp cũ, lệnh chạy, môi trường mặc định và nhãn trước khi đóng gói. Khi lưu, đổi nhãn ngoài của bản xuất thành `cloud-storage-portal:native` và kiểm tra các blob. So sánh ID image thực tế và digest vì tên `cloudbox-portal:8659b67` bên trong mẫu máy là nhãn tương thích cũ.

| Thành phần | Giá trị cần đối chiếu |
|---|---|
| Gói đã phát hành | `40f57ceea9c8cae53fa90d330b924f452d7d4e40a975bc58bc646142cdf8b9f5` |
| ID image | `sha256:351b5c3e425f859d76e6ecbd0b70f355009e7e049e1abe76c4b680ad234c2886` |
| User data LT18 | `46dea2b030daca940600c77ce1b9b0e8e12de7ed8edb143d189798043459ac77` |
| Gói quay lui LT17 | `1d42e60ecaaaa007d1749f21712e8fc0c04f74829460a9f0652f313759ca8b4b` |

1. Xác minh bản sao lưu phục hồi được, HA, TLS, quyền truy cập S3, các đơn chờ và phiên tải lên. Kiểm tra `lab_capacity.py verify` trên nhóm cũ. Chỉ tạo phiên bản mới khi tập tin S3 đã khớp từng byte. Dùng `payment_template` trong `origin_boot.py` để đối chiếu cấu hình từ LT17 và so sánh toàn bộ LT18 trước khi ghim.
2. Để bộ LT17 nguyên tại `/opt/cloudbox/boot17`. Bộ LT18 đặt trong `/opt/cloudbox/boot18` gồm tệp Origin, service và retry mới cùng các tệp đã xác minh `fast_boot.py`, `lab_start.py`, `lab_start_template.py` và `alb-nginx.lt16` từ bộ cũ. Tham số SecureString vẫn ở phiên bản 1. Kiểm tra `origin_boot.py cache` và `origin_boot.py check` trên Origin trước khi cập nhật service. Bước check không mở tuyến tạm cho khách. Khi dịch vụ nghỉ và không có tệp định tuyến, giữ bản cũ rồi thay unit và `monitor/boot_retry.py` bằng đổi tên nguyên tử. Chạy `systemctl daemon-reload`, kiểm tra đường dẫn boot và cleanup. Không chạy lại lệnh install của LT17 trên Nginx đã cấu hình.
3. Khi cập nhật tại chỗ, giữ tag trước đó và `compose.alb.yml.before-5296444` trên máy ứng dụng. Chỉ đổi image khi cấu hình đã giải quyết qua biến môi trường của service cho kết quả giống nhau ở mọi trường khác. Cửa sổ khởi động lại có thể gây 502 khi chỉ có một target. Kiểm tra `/readyz`, `/login`, IPN không chữ ký, mã nguồn trong container, trạng thái ALB và khả năng đọc lại tệp. Khi ghim LT18 mà không thay EC2, máy cũ vẫn có thuộc tính LT17 dù đã chạy image mới. `lab_capacity.py verify` yêu cầu phiên bản máy trùng phiên bản nhóm, nên trong giai đoạn này đối chiếu cả ID image, target, mẫu nhóm và chỉ số HA riêng. Sau lần cấp máy tự nhiên tiếp theo, chạy lại lệnh verify. Giữ nguyên điều kiện kiểm tra nghiêm ngặt.
4. Nếu bản mới lỗi, còn máy cũ thì đối chiếu bản Compose đã lưu với SHA-256 `d68c0cc498f3e33f6bea28e432cb5a9b81e01a7f98b083d8ca83afad5fc280b8`, kiểm tra image trước đó, trả cấu hình về bản cũ và khởi động lại riêng `cloudbox-app.service`. Trả ASG cùng mặc định về LT17. Khi dịch vụ Origin nghỉ, phục hồi unit từ `boot17/cloudbox-origin-boot.service` và retry từ `monitor/boot_retry.py.before-LT18`, nạp lại systemd và xác minh. Nếu máy cũ đã rời nhóm, dùng quy trình phát hành trên LT17 sau khi kiểm tra tương thích. Không khôi phục DB, khởi động LT12 hay thay chính sách kho để quay lui mã ứng dụng.

VNPay có thể phản hồi khác nhau theo vị trí mạng. Đối chiếu riêng chuyển hướng từ trình duyệt, kết nối HTTPS đi từ EC2, IPN đến CloudBox và trạng thái đơn. Lỗi kết nối từ EC2 không chứng minh mã website được duyệt. Chỉ kết luận giao dịch thành công sau khi có thông báo hợp lệ hoặc kết quả đối soát hợp lệ cho đúng đơn.

### LT19 — VNPay và giao diện quản lý đơn

LT19 thay gói ứng dụng của LT18 và ghim phiên bản 2 của tham số SecureString hiện có. Việc tạo mẫu không tự chuyển nhóm máy hoặc service trên Origin. Kiểm tra phiên bản mặc định, phiên bản nhóm, image thật trên máy phục vụ và đường dẫn của service riêng biệt.

| Thành phần | Giá trị cần đối chiếu |
|---|---|
| Mã ứng dụng và giao diện đã qua CI | `4d561f8` |
| Gói sau khi giữ nguyên chính sách kho | `dd70ad45da2db990376bae41249ad47475e8b3b1dcb7a52f14f408d110b13956` |
| ID image | `sha256:f501e883dadcf6564e22a05885f8333ae606dc41018a42c528dab3576e3f9682` |
| User data LT19 | `8edb5c8ec99b7ddbc04311756ead6df0b57e5c4b9c1034e6d060f7bf70d88a70` |

1. Dùng nền LT18 đã xác minh. Lấy bảy tệp từ `apps/portal/backend/app` gồm `core/config.py`, `features/billing/routes.py`, `features/payments/{sandbox,service,vnpay}.py` và `shared/{frontend,http}.py`. Đối chiếu với gói CI, thay trọn cây `static/ui` bằng bản đã kiểm thử trên Linux và bỏ bytecode cũ trong lớp mới. Giữ nguyên `quota_policy.py` của `158fdd7`, chính sách kho tắt. Kiểm tra trong container tách mạng, đối chiếu từng tệp, cấu hình chạy và các lớp nền. Kiểm tra lại checksum sau khi tải xuống từ S3.
2. Khi không có giao dịch hoặc lượt tải lên đang chạy, xác nhận bản sao lưu, phục hồi, HA, TLS và ID đơn cuối trước khi đổi mã website. Mốc chuyển là ID lớn nhất trước đổi, không phải số lượng đơn. Giữ ba trường cấu hình đơn cũ theo [hướng dẫn thử VNPay](../../docs/development/DEVELOPMENT.md#thử-thanh-toán-vnpay). Chỉ thay các giá trị VNPay, kiểm tra các mục khác vẫn giống nhau. Không ghi giá trị riêng vào mẫu máy, lệnh hay nhật ký.
3. So sánh toàn bộ LT19 với kết quả `merchant_template` từ LT18. Trên Origin giữ nguyên `boot18`. Dùng bộ `boot19` với các tệp phụ trợ đã kiểm tra. Chạy `origin_boot.py cache` rồi `origin_boot.py check` từ thư mục mới. Chỉ thay unit và bản retry trong monitor khi không có tuyến tạm hay tiến trình đang phục vụ. Giữ bản cũ và nạp lại systemd. Không dùng `install` để ghi lại Nginx đã cấu hình.
4. Trước khi ghim, kiểm tra máy đang phục vụ dùng đúng image, cấu hình phiên bản 2 và target healthy. Mẫu máy mới có thể vẫn dùng tên tag tương thích cũ. Khi cập nhật tại chỗ cần giữ Compose và tệp riêng cũ có hậu tố `.before-4d561f8` và chỉ khởi động lại `cloudbox-app.service`. Ghim phiên bản nhóm và mặc định cùng lúc bằng `fast_boot.pin`, giữ 1/1/2 và Standby LT12. Đối chiếu cả hai giá trị sau khi ghi. Máy đang chạy có thể vẫn mang metadata LT18. Sau lần cấp máy tự nhiên, chạy `lab_capacity.py verify`. Kiểm tra trang chủ, đăng nhập, trạng thái sẵn sàng, giao diện mới, IPN sai chữ ký và một đơn thử được phép. Đối chiếu lịch sử và gói qua IPN hoặc QueryDR.
5. Nếu phải quay lui, kiểm tra đơn phát sinh sau mốc chuyển trước. Nếu đã có đơn mới, giữ bộ xử lý hai mã và cả hai khóa để đối soát, ưu tiên sửa tiếp trên nền LT19. Không phục hồi DB để đổi phiên bản mã nguồn. Nếu chưa có đơn mới và cần trở về hoàn toàn, xác minh gói LT18 và các bản lưu trước khi trả lại Compose, tệp riêng và service. LT18 đọc tham số mới nhất, nên cần khôi phục nội dung phiên bản 1 thành một phiên bản mới và đối chiếu trước khi trả nhóm và mặc định về LT18. Bộ Origin cũ kiểm tra phiên bản mới nhất bằng 1. Khi dùng bản phục hồi có số phiên bản cao hơn, phải kiểm tra trực tiếp tham số đã ghim ở phiên bản 1 và xác minh nội dung khôi phục khớp trước khi dùng lại bộ cũ. Kiểm tra lại đường dẫn unit, retry, HA và website. Giữ các bản phục hồi và máy Standby nguyên vẹn.
