# CloudBox

CloudBox là website lưu trữ tệp, quản lý tài khoản và gói dịch vụ tại **https://cloudbox.rachiba.top**. Website hiện chạy trên **AWS Academy EC2**, không còn phục vụ từ laptop.

## Chạy thử và xem dữ liệu

1. [Chạy CloudBox từng bước trên Windows](docs/CHAY-CLOUDBOX.md) · Để chấm bài, chọn phần A. Có sẵn tài khoản mẫu, không cần AWS. Chọn phần B nếu cần lưu dữ liệu lâu dài bằng Docker.
2. [Mở database và đối chiếu tệp](docs/XEM-DATABASE.md) · Chọn SQLite, Docker hoặc AWS. Có lệnh sao chép để xem tài khoản, gói, tệp và đơn hàng, cùng bài thực hành tìm tệp trên S3.

## Mở CloudBox

1. Nếu phiên đang hoạt động, mở [CloudBox](https://cloudbox.rachiba.top). Không cần bật Docker Desktop trên PC.
2. Nếu Lab đã dừng, vào [AWS Academy](https://awsacademy.instructure.com/login/canvas), chọn **AWS Academy Lab Project – Cloud Web Application Builder** → **Modules** → **Lab Instructions: Building a Highly Available, Scalable Web Application** → **Start Lab**.
3. Khi AWS báo Ready, làm theo mục **Kinh nghiệm vận hành LT 12** trong [hướng dẫn AWS](infrastructure/aws/OPERATIONS.vi.md). Kiểm tra Origin, hai máy DB và tình trạng ứng dụng qua ASG. Không tự bật máy ứng dụng thuộc ASG.

Khi muốn dừng phiên, làm theo quy trình End Lab trong cùng hướng dẫn. Đóng tab không dừng Lab. Không bấm Reset. Các bài tập dùng chung ngân sách, ổ đĩa có thể tiếp tục tính phí khi máy dừng.

## Kiến trúc và triển khai

Ứng dụng chạy trong Auto Scaling Group phía sau ALB. PostgreSQL quản lý metadata, quyền và giao dịch. Nội dung file và phiên bản trên AWS nằm trong S3 riêng tư. Compose ở gốc dành cho local.

Xem [sơ đồ, xử lý sự cố và phát hành](infrastructure/aws/OPERATIONS.vi.md) hoặc [bản đồ dữ liệu và quyết định kỹ thuật](docs/architecture/PROJECT-STRUCTURE.md).


## Chức năng chính

- Đăng ký bằng Gmail thật, xác minh mã 6 số, đăng nhập và khôi phục mật khẩu trong cùng CloudBox.
- Tệp/thư mục, tải lên/tải xuống, chia sẻ, thùng rác, phiên bản và không gian nhóm theo gói.
- Trong kho cá nhân, bấm ngôi sao để thêm tệp hoặc thư mục vào **Đã đánh dấu**. Lọc kết quả theo loại, ngày sửa và kích thước. Bấm đường dẫn dưới tên để mở thư mục chứa tệp.
- Trong kho nhóm, bấm tên tệp để xem ảnh, PDF hoặc văn bản được hỗ trợ. **Hoạt động nhóm** ghi lại các thay đổi tệp từ lúc tính năng được cài.
- Biểu tượng chuông báo lời mời nhóm, tệp mới gửi qua liên kết nhận tệp và gói trả phí còn tối đa 7 ngày.
- Gói dịch vụ, đơn hàng và thanh toán qua VNPay Sandbox. Có thể [trình diễn nâng cấp gói khi mất mạng](docs/development/DEVELOPMENT.md#trình-diễn-thanh-toán-khi-mất-mạng) bằng dữ liệu mẫu trên máy cá nhân.

| Gói | Quota tài khoản | Giá tháng |
|---|---:|---:|
| Miễn phí | 5 GiB | 0đ |
| Cơ bản | 100 GiB | 39.000đ |
| Tiêu chuẩn | 500 GiB | 89.000đ |
| Cao cấp | 2048 GiB | 199.000đ |

Kỳ 12 tháng thanh toán 10 tháng. Các giá trị hiển thị GB/TB dùng hệ số 1024 như hiện tại. **Toàn hệ thống vẫn dùng chung pool thử nghiệm 20 GiB**; quota 2 TB không có nghĩa máy chủ có sẵn ổ 2 TB. Giá/quota thực tế do database quản lý.

### Đơn đã thanh toán cần đối soát

Khi đã nhận xác nhận thành công từ VNPay nhưng gói đang dùng đã thay đổi, CloudBox giữ đơn ở trạng thái **Cần đối soát** và tạm chặn mua thêm. Người mua mở **Đơn hàng** để theo dõi, không thanh toán lại. Quản trị viên đối chiếu mã đơn, giao dịch và số tiền, sau đó chọn **Đơn hàng → Xử lý đơn** và ghi lý do. Nếu còn gói trả phí, kỳ đã mua sẽ bắt đầu khi kỳ hiện tại kết thúc. Nếu có lịch khác, phải chờ lịch đó được kích hoạt trước khi xử lý tiếp. Xem [quy trình kiểm tra](docs/development/DEVELOPMENT.md#kiểm-tra-đơn-cần-đối-soát-và-biên-nhận).

## Mã nguồn, kiểm thử và tài liệu

- `apps/portal/frontend`: React/TypeScript; entry `src/main.tsx`.
- `apps/portal/backend`: FastAPI; entry `app.main:app`.
- `packages/design-system`: token và font dùng chung.
- `infrastructure/aws`: bản source của Compose AWS, không chứa secrets.
- Root Compose và `start-local`: công cụ local, không phải lệnh production AWS.

[Phát triển/kiểm thử](docs/development/DEVELOPMENT.md) · [Vận hành AWS](infrastructure/aws/OPERATIONS.vi.md) · [Cấu trúc dự án](docs/architecture/PROJECT-STRUCTURE.md) · [Thuật ngữ](GLOSSARY.md) · [Thiết kế kho tệp](docs/architecture/STORAGE-MODULE.md)

[Báo cáo kiểm chứng AWS ngày 17/12/2026](artifacts/qa/cloudbox-aws-2026-12-17.md).

<details>
<summary>Chi tiết xác minh, kho tệp và quyền lợi gói — dành cho phát triển/bảo trì</summary>

Đăng ký mới chỉ nhận `@gmail.com`, không tự gộp dấu chấm hoặc dấu cộng. Tài khoản cũ tiếp tục đăng nhập, kể cả email khác Gmail; tài khoản đã xác minh không phải xác minh lại.

Mã gồm 6 số, một lần, hết hạn 10 phút, tối đa 5 lần nhập. Gửi lại chờ 60 giây, tối đa 5 lần/giờ mỗi email và có giới hạn theo nguồn yêu cầu. OTP lưu HMAC, không trả về API hoặc ghi log. Mã mới thay mã cũ. Đăng ký chưa xác minh chưa tạo tài khoản người dùng/kho dư. Quay lại đăng ký để nhập lại nếu nhầm email.

Gửi lại nằm trong màn xác minh. Thành công gửi SMTP chỉ có nghĩa máy chủ nhận yêu cầu gửi, không bảo đảm thư đã vào inbox. Kiểm tra cả spam khi chờ thư. Khôi phục mật khẩu dùng liên kết một lần trong 30 phút, cùng miền CloudBox.

## Tệp và hạn mức

- Tất cả thao tác tệp dùng phiên CloudBox; người dùng mở `/dashboard#storage`, quản trị mở `/files#storage`.
- Thư mục, tìm kiếm/sắp xếp, đổi tên/di chuyển, tải tệp/thư mục lên, tải tệp xuống, thông tin và các phiên bản đã chuyển.
- Tải lên chia thành khối 8 MiB, có tiến trình/hủy, kiểm tra offset và giữ chỗ dung lượng. Dọn phiên tải chưa hoàn tất khi hết hạn 24 giờ.
- Liên kết `/s/...` chỉ xem/tải xuống, có thể thu hồi. Không hỗ trợ cộng tác sửa trực tiếp qua liên kết trong phiên bản này. Người bị khóa không tiếp tục công khai tệp qua liên kết cũ.
- Thùng rác hỗ trợ khôi phục; trùng tên khi khôi phục báo lỗi để tránh ghi đè. Nếu thư mục cha đã mất, khôi phục về gốc.
- **Thùng rác và nội dung phiên bản được lưu vẫn tính vào dung lượng.** Xóa vĩnh viễn có xác nhận và xóa cả phiên bản liên quan. Dọn blob sau khi commit metadata, có hàng đợi thử lại nếu ổ đĩa tạm lỗi. Dữ liệu Nextcloud nguồn không bị thao tác này xóa.
- Quota lấy từ gói đang hoạt động trong DB; khóa theo người dùng trên PostgreSQL bảo vệ các yêu cầu đồng thời. Hạ gói dưới dung lượng đã dùng giữ tệp, chặn tải thêm cho đến khi đủ chỗ.

Cloudflare hiện giới hạn kích thước mỗi request theo gói; cơ chế khối 8 MiB tránh gửi nguyên tệp lớn trong một request. Xem [giới hạn Cloudflare](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-413/). Việc tải tệp lớn qua public vẫn cần kiểm thử theo môi trường thực tế.

Giá và quota hiện hành lấy từ bảng `plans`, không từ ảnh cũ. Kỳ 12 tháng thanh toán 10 tháng. Giữ nguyên các giao dịch và hạn gói; callback có chữ ký và kích hoạt gói được commit cùng trạng thái đơn, tránh ghi nhận paid nhưng chưa cấp gói khi gián đoạn.

## Quyền lợi gói thử nghiệm — cập nhật 09/11/2026

Theo yêu cầu mới nhất của chủ dự án ngày 09/11/2026, khôi phục hạn mức cho cả tài khoản cũ: Miễn phí **5 GB**, Cơ bản **100 GB**, Tiêu chuẩn **500 GB**, Cao cấp **2 TB**. Đây là hạn mức mô phỏng; toàn hệ thống vẫn có hạn mức dùng chung 20 GiB để kiểm soát dung lượng và chi phí. Giữ giá tháng 0 / 39.000 / 89.000 / 199.000đ và kỳ 12 tháng thanh toán 10 tháng. Số GB hiển thị dùng hệ số 1024 như trước.

Compose đặt `STORAGE_POOL_LIMIT_BYTES=21474836480` (20 GiB cho toàn hệ thống). Ngân sách chung tính tệp, thùng rác, nội dung phiên bản và kích thước đang giữ chỗ. Đây không phải dung lượng riêng cho từng tài khoản. Hết ngân sách hoặc gần đầy filesystem sẽ chặn dữ liệu mới, không xóa dữ liệu cũ. Quản trị viên xem số liệu trong **Tổng quan quản trị → Dung lượng toàn hệ thống**.


| Gói | Quyền lợi bổ sung |
|---|---|
| Miễn phí | Quản lý tệp, chia sẻ/thu hồi liên kết, thùng rác, truy cập trình duyệt |
| Cơ bản | Cập nhật tệp có lưu phiên bản 30 ngày; liên kết có hạn dùng |
| Tiêu chuẩn | Phiên bản 90 ngày; mật khẩu liên kết; yêu cầu nhận tệp |
| Cao cấp | Phiên bản 180 ngày; nhóm tối đa 5 người tính cả chủ; thống kê chia sẻ |

Quyền lợi được kiểm tra tại API theo gói và hạn dùng thực tế, không chờ tác vụ bảo trì. Giá các kỳ được tạo từ hàm tính tiền backend và dùng lại ở thẻ gói/checkout.

### Thao tác

- Trong Kho lưu trữ, mở menu tệp → **Cập nhật nội dung** để thay thế có chủ đích. Bản hiện tại được lưu vào lịch sử. Không tự ghi đè khi tải trùng tên.
- **Thông tin/Phiên bản**: tải bản cũ hoặc khôi phục; khôi phục giữ bản hiện tại và bản được chọn, cần đủ dung lượng. Thời hạn chụp tại lúc lưu phiên bản, không tự kéo dài sau đổi gói. Hết hạn truy cập không tự xóa blob; vẫn tính quota. Lịch sử nhập từ Nextcloud không bị chính sách mới tự xóa hoặc khóa.
- **Chia sẻ**: đặt hạn dùng với Cơ bản trở lên, đặt mật khẩu với Tiêu chuẩn trở lên. Mật khẩu băm scrypt; nhập sai bị giới hạn; cả trang xem và download đều kiểm tra quyền. Phiên mở khóa tồn tại một giờ cho đúng liên kết.
- **Yêu cầu nhận tệp**: chọn thư mục, hạn 1–30 ngày, tối đa 2 GiB/tệp, 10 GiB/yêu cầu, 20 lượt khởi tạo/giờ và 200 lượt/yêu cầu. Đây là trần kỹ thuật; quota tài khoản và ngân sách chung vẫn ưu tiên. Người gửi không có API liệt kê/đọc dữ liệu kho. Tên trùng báo lỗi, không ghi đè. Chỉ xem được liên kết lúc tạo, hãy sao chép trước khi rời trang.
- **Không gian nhóm**: mỗi chủ gói Cao cấp có một kho nhóm riêng. Mời tài khoản CloudBox đã xác minh; người được mời phải chấp nhận. Vai trò chủ/được chỉnh sửa/chỉ xem. Tối đa 5 người bao gồm chủ và lời mời còn hiệu lực; lời mời hết hạn sau 7 ngày. Chủ xóa thành viên để chấm dứt quyền truy cập; tệp họ đã gửi được giữ trong nhóm. Không chuyển quyền sở hữu tự động. Thư mục nhóm bị ẩn khỏi các API kho cá nhân.
- **Thùng rác nhóm** vẫn tính vào dung lượng. Chủ nhóm còn quyền Cao cấp có thể chọn **Xóa vĩnh viễn** và xác nhận đúng mục. Hành động này xóa cả phiên bản và nội dung thuộc mục đó. Tệp đã được chuyển vào thùng rác riêng trước thư mục cha vẫn có thể khôi phục riêng. Nếu cần giải phóng dung lượng, hãy dọn trước khi hạ gói.
- Tổng 2 TB của chủ gói dùng chung cho kho cá nhân, kho nhóm, phiên bản và thùng rác; không tạo thêm 2 TB hay nhân theo thành viên. Thành viên chỉ dùng API nhóm, không vào kho cá nhân chủ gói.
- Thống kê là lượt mở trang và yêu cầu tải đã được chấp nhận trong thời gian chủ liên kết có quyền lợi Cao cấp; không phải số người riêng biệt hay xác nhận tải xong. Không lưu IP/danh tính người xem trong bảng thống kê.

### Hết hạn và hạ gói

Giữ tệp, lịch sử và nhóm; quá quota chặn tải thêm. Không tạo phiên bản mới khi hết quyền lợi; phiên bản cũ còn trong thời hạn vẫn tải được, lịch sử nhập cũ vẫn đọc được. Liên kết đã tạo giữ mật khẩu/hạn dùng, không tự bỏ lớp bảo vệ khi hạ gói. Yêu cầu nhận tệp ngừng nhận nếu chủ hết quyền lợi. Kho nhóm chuyển chỉ đọc; chủ vẫn quản lý/thu hồi quyền thành viên. Các phiên tải của thành viên đã bị thu hồi không thể hoàn tất, giữ chỗ sẽ được giải phóng khi phiên bị hủy hoặc hết hạn.

</details>

<details>
<summary>Công cụ chuyển Nextcloud — lịch sử/bảo trì, không dùng để mở web</summary>

## Công cụ chuyển dữ liệu Nextcloud — chỉ dành cho bảo trì

Công cụ: `python -m app.features.storage.migrate`. Chỉ dùng trong container có source volume mount **read-only** tại `/legacy`, volume CloudBox tại `/data/cloudbox` và kết nối đúng hai database cũ. Chạy `--dry-run` trước; dùng `--admin-owner ID` để ánh xạ tài khoản quản trị đã được chấp thuận.

Đợt chuyển chính đã hoàn tất ngày09/11/2026. Quy trình dừng ghi nguồn → kiểm kê/copy/checksum → đối chiếu tài khoản/gói/đơn → mở CloudBox là lịch sử chuyển đổi, không phải bước khởi động hiện hành. Source dịch vụ cũ đã xóa; không khởi động lại chúng. Chỉ dùng importer trong môi trường bảo trì được chuẩn bị riêng và có nguồn mount read-only; không chạy lại trên kho đang vận hành để thử.

Importer chặn đường dẫn không an toàn, symlink, thiếu tệp, kho không có chủ đã duyệt, thay đổi đích, nội dung mã hóa, external mount hoặc quyền chia sẻ chưa có phương án chuyển. Không tự bỏ qua chúng. Các metadata phiên bản nguồn được giữ riêng; không khẳng định metadata nào cũng còn nội dung nếu Nextcloud trước đó đã dọn blob.

`--verify` kiểm tra lại kích thước/SHA-256 của tệp và phiên bản đích. Startup từ chối phục vụ tài khoản cũ nếu chưa có manifest chuyển dữ liệu, tránh mở nhầm một kho rỗng. Không tự chạy lại importer sau khi người dùng bắt đầu chỉnh sửa kho mới.

</details>

<details>
<summary>Lỗi Docker Desktop trên Windows ngày 09/11 — lịch sử, không phải cách sửa máy chủ AWS</summary>

### Docker lỗi engine.sock

Ngày 09/11 gặp lỗi `initializing Secrets Engine` do socket Windows cũ không truy cập/đổi tên được. Đã dừng Docker đang khởi động lỗi và đổi tên riêng hai thư mục runtime chỉ chứa socket 0 byte (`docker-secrets-engine` và `Docker/run`) sang tên `.blocked-...`, tạo lại thư mục trống và mở Docker. Không reset, không sửa VHDX hay volume; số tài khoản/đơn/tệp giữ nguyên. Các thư mục bị kẹt không chứa bản sao dữ liệu người dùng. Không chạy reset/prune/đăng ký lại WSL để xử lý lỗi này.

</details>
