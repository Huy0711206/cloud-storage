# Chuyển kho tệp CloudBox giữa ổ EC2 và S3

PostgreSQL trên EC2 vẫn là nguồn chính cho tài khoản, thông tin tệp, phiên bản, đơn hàng, quyền truy cập và quota. Đợt chuyển chỉ sao chép nội dung. Cả hai chế độ dùng cùng volume `cloud-storage_cloudbox_data` để giữ các phần tải dở. Laptop mặc định dùng `STORAGE_BACKEND=local`.

Bản AWS hoạt động ở chế độ S3 từ 29/11/2026. EC2 `cloudbox-app-01` sử dụng `LabInstanceProfile` do Academy cấp. Quyền này áp dụng cho nhiều dịch vụ của lab. Bucket S3 bật chặn truy cập công khai và mã hóa SSE-S3. Giữ vai trò này trên EC2 khi đang phục vụ từ S3. [Biên bản chuyển kho](../../artifacts/qa/cloudbox-s3-2026-11-27.md)

## Chuẩn bị

1. Kiểm tra ngân sách, vùng, quyền của instance profile và trạng thái phiên AWS Academy. Xin xác nhận của chủ dự án trước khi bật lab đang dừng, tạo tài nguyên tính phí, sao chép dữ liệu thật hoặc chuyển website. Để đủ thời gian hoàn thành và xử lý sự cố trước khi phiên lab kết thúc.
2. Phát hành image hỗ trợ hai chế độ với kho hiện hành vẫn ở `local`. Chép script `scripts/operations/s3-cutover.sh` của đúng bản phát hành đến `/opt/cloudbox/s3-cutover.sh`, với kết thúc dòng LF. Chạy các lệnh dưới đây trong Bash trên EC2. Dùng cùng tài khoản triển khai có quyền Docker qua sudo.
3. Sau khi được phép, chuẩn bị một bucket S3 riêng trong cùng vùng với EC2, dành riêng cho CloudBox. Bật cả bốn tùy chọn Block Public Access, tắt ACL qua Bucket owner enforced, bật mã hóa mặc định SSE-S3; quyền EC2 chỉ áp dụng cho bucket và tiền tố `blobs/`. Dùng quy tắc dọn multipart chưa hoàn tất sau vài ngày. Tránh quy tắc tự hết hạn cho đối tượng CloudBox đang quản lý. Nếu dự định bật S3 Versioning, tính cả các phiên bản S3 ngoài những phiên bản CloudBox ghi nhận vào chi phí.
4. Trong `/opt/cloudbox/private/portal.env` khai báo `STORAGE_BACKEND=local`, `S3_BUCKET`, `AWS_REGION` và giữ mức trần hiện hành. Dùng quyền của máy EC2. Kiểm tra các thao tác đọc/ghi/xóa và multipart với đối tượng thử riêng sau phê duyệt. Quyền liệt kê bucket giúp S3 phân biệt khóa chưa tồn tại với trường hợp bị từ chối truy cập. Kiểm tra `/readyz` và chắc chắn chỉ có một Portal ghi vào kho và database, kể cả tiến trình bảo trì bên ngoài Docker.

Kiểm tra quyền từ **trong container Portal**. Vai trò tối thiểu cần `s3:ListBucket` cho bucket và `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:AbortMultipartUpload` cho tiền tố `blobs/`. Nếu Docker lấy quyền qua IMDSv2 và không nhận được thông tin xác thực của máy, kiểm tra cấu hình metadata và số bước mạng. AWS khuyến nghị giới hạn 2 bước cho container dùng IMDSv2. [Hướng dẫn metadata EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-IMDS-new-instances.html)

## Kiểm kê và đo thời gian

Trên EC2, các lệnh sau dùng cấu hình và volume thực tế của Portal. Lệnh kiểm kê chỉ đọc PostgreSQL. Lệnh `precopy` đọc mọi nội dung được tham chiếu, sao chép phần thiếu rồi đọc lại phía đích để kiểm SHA-256. Các lệnh không thay đổi metadata. Dùng tên manifest riêng mỗi lần.

```bash
cd /opt/cloudbox
compose=(sudo docker compose -f compose.aws.yml -f compose.tunnel.yml)
transfer=("${compose[@]}" run --rm --no-deps -T portal python -m app.features.storage.transfer_s3)
stamp=$(date -u +%Y%m%dT%H%M%SZ)
"${transfer[@]}" inventory --manifest "/data/cloudbox/inventory-$stamp.json"
```

Sau khi đã duyệt việc sao chép sang S3:

```bash
"${transfer[@]}" precopy --direction to-s3 --manifest "/data/cloudbox/precopy-$stamp.json"
```

So sánh `unique_objects`, `unique_bytes`, số tham chiếu tệp, phiên bản, thùng rác và nhóm với số đã kiểm hai phía. Một nội dung có thể được nhiều hàng tham chiếu. Phiên bản lưu lịch sử chỉ có metadata được thống kê riêng. Dữ liệu vật lý cũ thiếu tham chiếu PostgreSQL được giữ tại nguồn và không tính vào tập tệp phục vụ. Manifest chứa ID nội bộ và checksum, lưu trong volume riêng, không đưa lên Git.

Chạy precopy lần hai để đo thời gian đọc lại toàn bộ sau khi bản sao đã đủ. Thời gian ngừng phục vụ dự kiến gồm thời gian lần đo thứ hai, thời gian sao chép dữ liệu phát sinh từ đó, dừng Portal và mở lại website. Báo kết quả đo, số phiên tải dở, sai lệch và phần dự phòng trước khi chốt lịch. Bản precopy có thể gặp lỗi nếu người dùng thay đổi kho trong lúc chạy; luôn giải thích sai lệch và chạy lại. Dùng PostgreSQL hiện thời cho mỗi lần kiểm, kể cả lúc quay lui.

## Chuyển chính thức

Khi chủ dự án đồng ý thời điểm chuyển, chạy:

```bash
cd /opt/cloudbox
bash s3-cutover.sh to-s3
```

Script lấy cùng khóa triển khai với lệnh phát hành thường, đóng tunnel công khai, dừng Portal và kiểm rằng không còn container đang dùng volume này. PostgreSQL tiếp tục chạy. Lần kiểm cuối lấy khóa bảng `NOWAIT`, đọc lại thông tin tệp và đối chiếu toàn bộ dữ liệu ở hai kho. Tệp tạm của các phiên chưa hết hạn phải còn nguyên trong volume. Ngay cả phiên hoàn tất ghi blob nhưng chưa ghi nhận kết quả trong database cũng phải được kết thúc trên kho nguồn nếu tệp tạm đã mất. Chủ dự án có thể chờ người dùng hoàn tất, hủy qua luồng sẵn có hoặc chờ hết hạn. Không đổi trạng thái phiên bằng SQL.

Nếu kiểm tra thất bại trước lúc đổi cấu hình, script thử mở lại Portal cũ và chỉ mở tunnel sau khi Portal sẵn sàng. Nếu có lỗi trong hoặc sau bước đổi cấu hình, xem thông báo, kiểm tra `STORAGE_BACKEND`, trạng thái dịch vụ và `/readyz`. Giữ website trong bảo trì tới khi chắc chắn chế độ đúng. Khi bước cuối thành công, xác nhận đăng nhập tại tên miền thật, tải một tệp QA, tải lại và so SHA-256, xem trước tệp cá nhân và nhóm, thử một liên kết đã tồn tại. Giữ dữ liệu nguồn phục vụ phương án quay lại.

## Quay lại sau khi người dùng đã tải tệp mới lên S3

1. Khi hệ thống đang chạy ở chế độ S3, chạy `precopy --direction to-local` bằng lệnh chuyển ở trên với tên manifest mới. Công cụ tính chỗ trống cần cho nội dung thiếu, tệp tạm lớn nhất trong lượt quay lui, phần giữ chỗ của các lượt tải dở và vùng dự phòng. Nếu thiếu dung lượng, tiếp tục sử dụng S3 và chuẩn bị đủ chỗ trước khi đặt lịch quay lại.
2. Kiểm tra cả tệp mới tạo sau lần chuyển, phiên bản và thùng rác. Khi được duyệt, chạy `bash /opt/cloudbox/s3-cutover.sh to-local`. Script khóa lần ghi cuối và chỉ chuyển sau khi đối chiếu cả những tệp S3 mới nhất. Tệp đang không được tham chiếu vẫn được giữ tại nguồn.
3. Sau khi mở lại, đăng nhập và tải chính tệp mới ấy từ CloudBox, đối chiếu SHA-256. Kiểm tra tên, vị trí, chia sẻ và phiên bản. Sau đó mới xem xét quay về image cũ nếu ứng dụng cần. Trong thời gian theo dõi, giữ nguyên bucket, database, ổ EBS và volume.

Nếu việc bật backend đích gặp lỗi trong lúc tunnel còn đóng, xác nhận không có Portal nào nhận ghi và giữ khóa phát hành trước khi sửa cấu hình. Nếu đã có khả năng nhận dữ liệu mới, phải chạy đối chiếu cuối theo chiều ngược từ backend đã nhận ghi; thiếu dữ liệu hoặc hết ổ sẽ chặn mở lại. Khi cần phục hồi thủ công, chỉ khởi động Portal sau khi đối chiếu thành công và mở tunnel sau khi Portal sẵn sàng. Việc đổi image, tên bucket hoặc một dòng môi trường đơn lẻ không chuyển các tệp mới.
