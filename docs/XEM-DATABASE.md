# Xem tài khoản và tệp trong CloudBox

Hãy [mở CloudBox](CHAY-CLOUDBOX.md) trước. Chọn **một** cách phù hợp, sau đó sang phần 4. Khi trình chiếu, dùng tài khoản mẫu cùng tệp tự tạo. Không chiếu cấu hình, email thật, mật khẩu, OTP hay thông tin khách hàng.

| Bạn đã mở web bằng cách nào? | Làm phần nào? | Dấu hiệu đúng |
|---|---|---|
| start-local.cmd --preview | 1 · SQLite | Tệp qa.db của phiên thử |
| Docker Desktop | 2 · PostgreSQL local | portal=# hoặc portal=> |
| AWS Academy | 3 · PostgreSQL trên EC2 | SSL connection và portal=> |

Nếu chỉ cần danh sách tài khoản, quản trị viên có thể chọn **Quản lý người dùng** trên [Docker local](http://localhost:8000/admin/users) hoặc [web của Lab](https://cloudbox.rachiba.top/admin/users). Ba tài khoản mặc định của preview là người dùng thường.

## 1. Mở SQLite khi đang chạy thử

1. Giữ cửa sổ đầu tiên đang chạy preview. **Đừng nhấn Enter** vì thao tác này kết thúc phiên và xóa dữ liệu mẫu.
2. Mở File Explorer, vào thư mục chứa start-local.cmd. Bấm thanh địa chỉ, gõ **powershell** rồi Enter. Đây là cửa sổ thứ hai.
3. Dán hai dòng sau vào cửa sổ thứ hai. Danh sách hiển thị các phiên theo thời điểm tệp database được sửa gần nhất.

```powershell
$ds = @(Get-ChildItem -Path '.\artifacts\harness\cloudbox-ui-*\qa.db' -File | Sort-Object LastWriteTime -Descending)
$ds | Select-Object LastWriteTime, FullName
```

Nếu không có dòng nào, quay lại bước A5 của hướng dẫn chạy. Nếu có nhiều phiên, đối chiếu thời gian và tên tệp demo. Dòng đầu là số 0, dòng thứ hai là số 1. Thay số trong ngoặc vuông khi cần.

```powershell
$db = $ds[0].FullName
$db
```

4. Sao chép **cả khối** sau, gồm hai dòng có dấu @. Lệnh Xem-CloudBox chỉ tồn tại trong cửa sổ này. Python mở SQLite ở chế độ chỉ đọc và đóng sau mỗi câu lệnh.

```powershell
function Xem-CloudBox {
    param([string]$Sql)
    @'
import pathlib, sqlite3, sys
uri = pathlib.Path(sys.argv[1]).resolve().as_uri() + "?mode=ro"
db = sqlite3.connect(uri, uri=True)
try:
    rows = db.execute(sys.argv[2])
    print(" | ".join(col[0] for col in rows.description))
    for row in rows:
        print(" | ".join(str(x) if x is not None else "-" for x in row))
finally:
    db.close()
'@ | & .\.venv-harness\Scripts\python.exe -X utf8 - $db $Sql
}
Xem-CloudBox "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
Xem-CloudBox "PRAGMA table_info(users);"
Xem-CloudBox "SELECT COUNT(*) AS tai_khoan FROM users;"
```

5. Dòng cuối thường cho kết quả **3** khi vừa mở. Dán tiếp để xem email mẫu và các tệp mới nhất.

```powershell
Xem-CloudBox "SELECT id, email, role FROM users ORDER BY id;"
Xem-CloudBox "SELECT owner_id, name, size FROM storage_nodes WHERE NOT is_folder AND deleted_at IS NULL ORDER BY modified_at DESC LIMIT 10;"
```

Với các câu SQL ở phần 4.2 trở đi, thay dòng SELECT trong mẫu dưới đây bằng cả câu truy vấn muốn chạy. Giữ hai dòng có dấu @ ở đầu và cuối. Chạy từng câu một.

```powershell
Xem-CloudBox @'
SELECT id, role, is_verified, is_active FROM users ORDER BY id;
'@
```

Đóng PowerShell thứ hai khi xong. Nếu khởi động lại preview, làm lại phần 1 để lấy đúng đường dẫn mới.

## 2. Mở PostgreSQL local trong Docker Desktop

1. Mở **Docker Desktop → Containers**. Mở nhóm dự án, kiểm tra db và portal đang chạy. Nếu chưa chạy, làm bước B3 hoặc B4 trong [hướng dẫn local](CHAY-CLOUDBOX.md).
2. Mở PowerShell ở thư mục có docker-compose.yml và .env. Dán hai dòng dưới đây. Lệnh dùng tên người dùng PostgreSQL trong container.

```powershell
docker compose -f docker-compose.yml ps
docker compose -f docker-compose.yml exec -e PGOPTIONS=-cdefault_transaction_read_only=on db sh -c 'exec psql -X -P pager=off -U "$POSTGRES_USER" -d portal'
```

3. Thấy **portal=#** hoặc **portal=>** thì chuyển đến phần 4. Nếu gặp lỗi dấu nháy trên Windows PowerShell và đã giữ POSTGRES_USER=cloud như mẫu, dùng lệnh sau.

```powershell
docker compose -f docker-compose.yml exec -e PGOPTIONS=-cdefault_transaction_read_only=on db psql -X -P pager=off -U cloud -d portal
```

Dù thấy tên nextcloud trong Compose, hãy chọn **portal**. [Tệp khởi tạo](../infrastructure/docker/db-init/) tạo thêm database này khi PostgreSQL khởi tạo lần đầu. Không cần mở cổng 5432 ra ngoài.

## 3. Mở PostgreSQL trên AWS Academy

### 3.1. Từ AWS Console vào terminal

1. Vào Lab đang hoạt động và bấm **AWS**. Nếu không thấy tab mới, kiểm tra biểu tượng chặn cửa sổ bật lên và tiện ích chặn tab. Chỉ cho phép trang Lab và AWS cần dùng.
2. Chọn vùng **N. Virginia (us-east-1)**. Tìm **EC2 → Instances**.
3. Bỏ chọn các dòng khác, tích đúng ô cạnh **cloudbox-app-01**. Không chọn cloudbox-app-asg hoặc hai máy db.
4. Bấm dấu **▼** cạnh **Connect → Connect with SSM Session Manager**. Nếu đang ở trang Connect to Linux instance, chọn **In web browser → SSM Session Manager → Connect**.
5. Chờ tab Session Manager hiện tên cloudbox-app-01 và dấu **$**. Đây là terminal Linux. Chưa nhập SQL ở đây. Dán bằng Ctrl+V hoặc chuột phải → Paste.

Trong lần kiểm tra ngày 28/12/2026, hai máy DB nằm trong mạng riêng và db-primary chưa có IAM instance profile cho SSM. Phiên SSM trên máy ứng dụng cloudbox-app-01 (Origin) kết nối được tới cụm PostgreSQL qua mạng riêng. **Không chọn cloud-storage-db-1 trên Origin** vì đó là database cũ.

### 3.2. Lấy địa chỉ cụm PostgreSQL

Tại dấu $, dán khối dưới đây. Lệnh chỉ lấy địa chỉ đã cấu hình cho dịch vụ sao lưu của đồ án.

```bash
DB_HOSTS=$(sudo systemctl cat cloudbox-backup.service | grep -oE 'CLOUDBOX_PRIMARY=[0-9.,]+' | tail -n 1 | cut -d= -f2)
printf '%s\n' "$DB_HOSTS"
```

Cần thấy hai IP nội bộ cách nhau bằng dấu phẩy. So với **EC2 → Instances → chọn từng máy DB → Details → Private IPv4 addresses**. Thứ tự có thể khác. Nếu trống hoặc sai, dừng và kiểm tra [cấu hình vận hành](../infrastructure/aws/OPERATIONS.vi.md). Không lấy IP của Lab khác.

### 3.3. Vào database portal

Dán nguyên khối vào cùng terminal. Giữ nguyên dấu gạch chéo cuối dòng. Lệnh mở trình khách tạm thời với TLS và cấu hình xác thực có sẵn theo [script sao lưu](../infrastructure/aws/backup-daily.py). Chỉ quản trị viên được phép sử dụng cấu hình này. Không cần đọc tệp mật khẩu hoặc chạy sao lưu.

```bash
sudo docker run --rm -it --pull=never \
  --mount type=bind,src=/opt/cloudbox/private/db-pair.crt,dst=/ca.crt,readonly \
  --mount type=bind,src=/opt/cloudbox/private/db-pair.pgpass,dst=/root/.pgpass,readonly \
  -e PGSSLMODE=verify-full -e PGSSLROOTCERT=/ca.crt \
  -e PGOPTIONS=-cdefault_transaction_read_only=on -e PGCONNECT_TIMEOUT=5 \
  postgres:16-alpine psql -X -w -P pager=off -h "${DB_HOSTS:?Missing DB hosts}" -U cloudbox_backup -d portal
```

Thấy **SSL connection** và **portal=>** là đã vào. Chỉ đọc là thiết lập mặc định cho phiên này. Tài khoản vận hành có thể có thêm quyền, nên không chia sẻ quyền điều khiển terminal cho người xem.

## 4. Dán lệnh xem dữ liệu

### 4.1. Kiểm tra PostgreSQL trước khi trình chiếu

Chỉ chạy ở dấu nhắc **portal=>** hoặc **portal=#**. Dán từng dòng và nhấn Enter. Lệnh bắt đầu bằng gạch chéo ngược không cần dấu chấm phẩy.

```sql
SHOW transaction_read_only;
SELECT current_database(), pg_is_in_recovery() AS dang_la_may_sao;
\dt
\d users
\d storage_nodes
```

Hai dòng đầu cần cho thấy **on** và **portal**. Nếu thấy off, gõ `SET default_transaction_read_only = on;` rồi kiểm tra lại. Giá trị t ở cột dang_la_may_sao nghĩa là đang phục hồi, thường là máy sao. Vai trò thực tế có thể đổi sau sự cố. Ba dòng cuối hiện danh sách bảng, cấu trúc tài khoản và cấu trúc kho tệp.

### 4.2. Có bao nhiêu tài khoản, bao nhiêu tệp?

Các câu SELECT từ đây dùng được cho PostgreSQL và SQLite theo mẫu ở phần 1.

```sql
SELECT COUNT(*) AS tai_khoan,
       (SELECT COUNT(*) FROM storage_nodes
        WHERE NOT is_folder AND deleted_at IS NULL) AS tep
FROM users;
```

Kết quả đếm bản ghi tài khoản và tệp có deleted_at trống, loại thư mục và không cộng bảng lịch sử phiên bản.

### 4.3. Ai đang dùng gói nào?

Khi trình chiếu, dùng email đã che bớt. Nếu vẫn có thể nhận ra chủ tài khoản, chỉ dùng bản mẫu.

```sql
SELECT u.id, substr(u.email, 1, 2) || '***' AS email_che,
       u.role, u.is_verified, u.is_active,
       p.name AS goi, p.quota_gb, u.plan_expires_at
FROM users u LEFT JOIN plans p ON p.id = u.plan_id
ORDER BY u.id;
```

role là quyền, is_verified cho biết email đã xác thực, is_active cho biết tài khoản có hoạt động. Gói trống có thể do người dùng chưa liên kết với bản ghi trong plans.

**Khi xem riêng với quyền quản trị**, dừng chia sẻ màn hình trước khi tìm email cũ bằng lệnh sau.

```sql
SELECT id, email, full_name, role, is_verified, is_active, created_at
FROM users ORDER BY id;
```

Muốn đăng nhập lại tài khoản của mình, vào Chrome → Trình quản lý mật khẩu, tìm tên miền CloudBox. Nếu chưa lưu, dùng **Quên mật khẩu?** ở môi trường có gửi thư hoặc đăng nhập bằng Google nếu đã dùng cách này. Trường password_hash lưu giá trị băm. Có thể minh họa scrypt mà không in giá trị băm.

```sql
SELECT COUNT(*) AS so_tai_khoan_dung_scrypt
FROM users WHERE password_hash LIKE 'scrypt$%';
```

### 4.4. Mỗi chủ kho có bao nhiêu tệp?

```sql
SELECT u.id AS chu_kho, COUNT(f.id) AS so_tep,
       ROUND(COALESCE(SUM(f.size), 0) / 1048576.0, 2) AS tong_mib
FROM users u
LEFT JOIN storage_nodes f ON f.owner_id = u.id
    AND NOT f.is_folder AND f.deleted_at IS NULL
GROUP BY u.id ORDER BY u.id;
```

Chủ kho không có tệp vẫn hiện số 0. Thống kê theo owner_id không thể hiện hết quyền chia sẻ, hạn mức nhóm, dung lượng giữ chỗ hay lịch sử phiên bản.

### 4.5. Tệp vừa tải lên nằm ở đâu?

Tải **Demo-CloudBox.txt** lên kho cá nhân của bạn. Thay số **5** bằng ID tài khoản của bạn tìm được ở mục 4.3. Muốn liệt kê các tệp khác trong kho thử, bỏ dòng AND name.

```sql
SELECT name, size AS so_byte, mime_type, modified_at,
       'blobs/' || substr(blob_key, 1, 2) || '/' || blob_key AS duong_dan
FROM storage_nodes
WHERE owner_id = 5 AND NOT is_folder AND deleted_at IS NULL
  AND name = 'Demo-CloudBox.txt'
ORDER BY modified_at DESC LIMIT 20;
```

Sao chép đủ cột duong_dan. Ví dụ mã tệp bắt đầu bằng ab thì đường dẫn bắt đầu bằng **blobs/ab/**. Nếu không có kết quả, kiểm tra ID, tên tệp, môi trường và thùng rác.

- **SQLite** · Trong PowerShell thứ hai chạy `explorer.exe (Split-Path $db)`. Vào **blobs**, mở thư mục theo hai ký tự đầu rồi tìm đúng mã. Không đổi tên hay sửa tệp trực tiếp.
- **Docker** · Mở **Docker Desktop → Containers → nhóm dự án → portal → Files**. Đi đến **/data/cloudbox/** rồi theo đường dẫn truy vấn trả về. Hoặc xem **Volumes → cloud-storage_cloudbox_data**.
- **AWS** · Mở tab AWS Console khác → tìm **S3 → Buckets**. Chọn bucket dữ liệu của ứng dụng. Nếu cần xác định tên, mở terminal SSM thứ hai trên Origin và chạy `sudo grep '^S3_BUCKET=' /opt/cloudbox/private/portal.env` tại dấu $. Chỉ lấy dòng này. Trong **Objects**, dán đường dẫn vào ô tìm theo prefix, chọn đối tượng khớp và so sánh **Size**. Giữ bucket ở chế độ riêng tư. Tải tệp của bạn xuống qua CloudBox để xem nội dung.

Đưa tệp demo vào thùng rác trên web rồi chạy lại truy vấn. Đổi `deleted_at IS NULL` thành `deleted_at IS NOT NULL` để xem bản ghi đã xóa mềm. Khôi phục trên web và thử lại điều kiện ban đầu.

### 4.6. Xem đơn của tài khoản thử

Thay 5 bằng ID của bạn. Không cần tạo giao dịch mới.

```sql
SELECT o.id, p.name AS goi, o.months, o.amount_vnd, o.status
FROM orders o JOIN plans p ON p.id = o.plan_id
WHERE o.user_id = 5 ORDER BY o.id DESC LIMIT 10;
```

pending là chờ, paid là đã thanh toán, failed là thất bại.

## 5. Thoát và xử lý khi gõ nhầm

- Thấy **portal->** sau khi dán? Nếu câu SQL đã đủ, gõ dấu `;` rồi Enter. Nếu không chắc, nhấn Ctrl+C để hủy câu đang nhập. Khi hiện **(END)**, nhấn **q**.
- Gõ `\q` rồi Enter để thoát PostgreSQL. Trên AWS, đợi dấu **$** rồi chọn **Terminate** trong tab **Session Manager** để đóng phiên. Tránh nhầm với **Terminate instance** ở EC2, thao tác đó xóa máy.
- **Connection failed** ở EC2 Instance Connect? Quay lại danh sách, chọn cloudbox-app-01 và **SSM Session Manager**. Nếu SSM báo Not connected, nhờ chủ Lab kiểm tra quyền và agent. Không tự sửa IAM hoặc Security Group.
- **Missing DB hosts**, lỗi TLS, thiếu image hoặc không đủ quyền? Kiểm tra lại máy Origin và cấu hình hiện hành. Giữ verify-full và không mở cổng 5432. Có thể tiếp tục trình diễn bằng bản local.
- SQLite báo **unable to open database file**? Kiểm tra preview còn chạy và làm lại phần 1.

**Gợi ý trình bày trong một phút.** Đếm tệp, tải tệp mẫu, đếm lại rồi chỉ ra tên và vị trí lưu. Database giữ tên, chủ kho và thông tin tệp. Nội dung nằm trên đĩa khi chạy local hoặc trong S3 khi chạy AWS. Cuối cùng tải tệp xuống qua web và so với bản ban đầu.
