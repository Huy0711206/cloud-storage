> **Tài liệu lịch sử trước chuyển đổi native và xóa source ngày10/11/2026.** Các lệnh/đường dẫn ba dịch vụ bên dưới ghi nhận trạng thái cũ, không chạy trên dự án hiện hành. Xem [README](../../README.md) và [cây hiện hành](../architecture/PROJECT-STRUCTURE.md). Nội dung lịch sử được giữ nguyên bên dưới.

> Đường dẫn đã tổ chức lại ngày01/11/2026. Hướng dẫn hiện hành: README.md tại root; kết quả JSON và ảnh nằm artifacts/. Nội dung mô tả thời điểm QA trước đây vẫn là bằng chứng lịch sử, không mở lại các cổng cũ.

# Kiểm kê bảo toàn chức năng trước khi thay UI
Chuẩn chức năng là bản chính, không phải bản preview. Source/runtime đã khảo sát; cột kiểm thử là kế hoạch, kết quả thực nằm trong UNIFIED-QA.md. Không xem giữ source là bằng chứng đã thử tất cả luồng thực tế.

| Chức năng hiện tại | Nơi xử lý | UI hiện tại | Cách giữ trong bản mới | Kiểm thử |
|---|---|---|---|---|
| Public, bảng giá, gói | auth.py / GET / | React 8000/8001 | renderer preview + tokens mới; dữ liệu gói thật | public, responsive, theme, links |
| Đăng ký/xác thực/gửi lại | auth.py/register,verify,resend | native React forms | giữ form action/field/CSRF/session | Python auth tests, QA account riêng |
| Đăng nhập/logout/hết phiên | auth.py/login,logout / dependencies | React | giữ backend cookie theo BASE_URL | tests, browser QA public HTTPS |
| Dashboard/quota/storage | dashboard.py + Nextcloud API | React | preview overview, native sections | tests, QA quota, links public/local |
| Mật khẩu/tài khoản | auth.py/account/password | React forms | route/validation/quota logic không đổi | tests; không đổi mật khẩu thật |
| Đơn hàng và VNPay | features/billing, features/payments | React + redirects | Return chỉ hiển thị, IPN và QueryDR xác nhận | Kiểm thử chữ ký, số tiền, cập nhật đồng thời và lịch chuyển gói |
| Admin users/grant/lock/sync/plans/maintenance | admin.py | React admin | giữ toàn bộ actions/dialogs | tests + QA isolated data; không sửa user thật |
| Background expiry/sync/email | app/main.py/services | server | không đổi backend | Python tests |
| Duyệt/list/grid/upload/download/search/favorite | Nextcloud files/dav/search | 8080 native, 8081 subset | chính Nextcloud native + app theme | QA WebDAV/OCS + browser list/grid/search |
| Share/quyền/public/federated/email | files_sharing,sharing,sharebymail,federation | native dialogs/apps | giữ server + native UI, không gateway thay thế | QA own share + forbidden user; không email ngoài |
| Trash/restore/versions/locking/reminders | files_trashbin,files_versions,files_lock,files_reminders | native menu/sidebar/apps | giữ tất cả app enabled | QA trash/restore/version; source/app manifest compare |
| Preview PDF/photos/video/text/office | viewer,files_pdfviewer,photos,text,office | native viewer/apps | không đổi endpoints/renderers | QA text/image/PDF; office integration limitations report |
| Settings/profile/security/2FA/appmenu/activity/notifications/comments/tags/workflow | Nextcloud enabled app list | native | app theme không route/script replacement | compare enabled app list, browser settings, theme/a11y |
| API/WebDAV/OCS/Login Flow v2/quota/auth | Nextcloud server | native / remote clients | không proxy đổi hoặc DB mới | real QA API, unauth/forbidden, logout |
| Inbox/unread/search/filter/pagination/selection/tags | Mailpit /api/v1 | native Vue | source v1.32.0 native nguyên chức năng | QA SMTP local + list/search/tag/read/delete exact QA IDs |
| HTML/text/source/raw/headers/attachments/CID/calendar | Mailpit MessageItem + native API | Vue reader | giữ component/sanitization/iframe safety | QA multipart/CID/attachment/raw download |
| HTML check/link check/spam/screenshot/responsive preview | Mailpit native components/APIs | Vue tools | giữ source/options, không bật external service mới | local QA/check markup; không gọi link/email ngoài |
| Import/export/delete/read/manage/serverinfo/API docs | Mailpit native server/UI | Vue menus/modals | giữ nguyên; persist DB trước recreate | upstream tests + QA export/settings, no real deletions |
| WebSocket live/notifications/SMTP/relay/chaos settings | Mailpit server/config | native | same server/version/service; no relay enabled | live local QA, config flag compare; không gửi thật |
| Themes/settings/accessibility | mỗi app | native/pn en | radio thật portal/Mail, native NC controls | light/dark, keyboard, viewports, reduced motion/fallback evidence |

Nextcloud bật 51 app trước thay đổi; danh sách chính xác lưu trong backup runtime. Không coi đăng nhập riêng giữa portal và Nextcloud là kho riêng, không tự thêm SSO. Mailpit tính năng phụ thuộc cấu hình vốn có: relay/spam kiểm tra không được tự bật để làm demo.

## Thanh toán và chuyển gói

CloudBox lấy giá từ DB. Gia hạn nối tiếp hạn cũ. Nâng gói ngay tính đủ giá và kết thúc thời gian còn lại khi thanh toán thành công. Có thể trả trước để chuyển lúc hết hạn hoặc xác nhận lại để kích hoạt sớm một lần, không thu thêm. Hạ gói trả phí được hẹn khi hết hạn. Hết hạn mà không có lịch chuyển thì về miễn phí. Tác vụ bảo trì chạy lúc khởi động và mỗi giờ, gửi nhắc hạn ở các mốc 7, 3 và 1 ngày khi có cấu hình email.

Đăng ký đường dẫn HTTPS `/billing/vnpay/ipn` với VNPay. `/billing/vnpay/return` chỉ hiển thị kết quả. Cả hai đường dẫn đều từ chối trường `vnp_*` bị lặp hoặc chữ ký sai. Quản trị viên có thể dùng QueryDR trên Sandbox để đối soát đơn chờ. Khi kiểm tra chữ ký, giữ nguyên số tiền khuyến mãi bằng 0. Chỉ xác nhận thanh toán khi mã website, đơn, số tiền, mã giao dịch và trạng thái đều hợp lệ. Đơn có xung đột gói chuyển sang `review`. Khi quản trị viên đã đối chiếu, `POST /admin/orders/{order_id}/resolve` khóa đơn và tài khoản trong cùng giao dịch, kiểm tra bằng chứng đã lưu, ghi nhật ký xử lý và kích hoạt hoặc xếp lịch. Trình duyệt không được chỉ định giá, gói hoặc kết quả thanh toán. Mỗi lần chốt đơn thành công ghi một yêu cầu gửi biên nhận trong cùng giao dịch. Xem [cách kiểm tra và quay lui](../development/DEVELOPMENT.md#kiểm-tra-đơn-cần-đối-soát-và-biên-nhận).

Trước khi tạo đơn, CloudBox kiểm tra kết nối đến đúng cổng thử nghiệm bằng HEAD có chữ ký, mã tham chiếu riêng và dữ liệu mẫu. Mỗi tiến trình dùng lại kết quả trong cùng khoảng 60 giây. Nếu chữ ký bị từ chối (70), website chưa được duyệt (71), hết thời gian kết nối hoặc cổng trả lỗi, CloudBox giải thích nguyên nhân và không tạo đơn mới. Kiểm tra kết nối không xác nhận giao dịch.

Liên kết thanh toán có hiệu lực 15 phút kể từ khi tạo đơn. Trong thời gian này, thử lại sẽ hiển thị hạn cũ theo giờ Việt Nam. Khi liên kết hết hạn, người dùng có thể đặt lại nếu chưa thanh toán. Đơn cũ được giữ để đối soát và vẫn có thể nhận IPN hợp lệ. Nếu cổng đã báo thành công, hãy kiểm tra lịch sử và đối soát đơn đó trước khi thanh toán lại.

Khi đổi mã website thử nghiệm, lưu ID đơn cuối cùng trước khi chuyển. CloudBox dùng mã và khóa cũ cho các đơn đến hết ID đó, mã và khóa mới cho đơn tiếp theo. Cả Return, IPN và QueryDR đều đối chiếu mã website với đơn trong cơ sở dữ liệu. Thời gian do trình duyệt gửi không quyết định cấu hình được dùng.

Nếu kết quả bất thường, kiểm tra mã lỗi và lịch sử đơn trước khi thử lại. Để quay lui, dừng nhận đơn mới, đối chiếu các đơn chờ rồi khôi phục phiên bản ứng dụng tương thích trước thay đổi. Giữ nguyên dữ liệu đơn và cấu hình của website.

## Dung lượng và khôi phục

`CLOUDBOX_QUOTA_POLICY` mặc định là `off`. Dùng `notify` để theo dõi, gửi email và khôi phục nếu đủ chỗ. Chỉ `enforce` mới tự chuyển hoặc xóa tệp. Cả hai chế độ hoạt động đều tính thời gian từ lần đầu ghi nhận vượt hạn mức. Trước khi đổi chế độ cần kiểm tra các mốc đã tích lũy, email, bản sao lưu và kết quả phục hồi thử.

Khi người dùng vừa dùng hết 100% dung lượng, CloudBox gửi một email trong lần kiểm tra định kỳ, tối đa một lần cho mỗi đợt đầy kho được ghi nhận. Dung lượng giữ chỗ cho tệp đang tải lên không làm phát sinh cảnh báo này. Nếu gửi lỗi, hệ thống thử lại ở kỳ sau. Đầy đúng hạn mức không bắt đầu tính 30 ngày. Khi vượt hạn mức, các mốc gửi thư là ngày 0, 7, 15, 23 và 29 nếu vẫn còn vượt.

Sau ít nhất 30 ngày vượt hạn mức và có thông báo cuối, hệ thống chọn các tệp cá nhân sửa lâu nhất trước, bỏ qua kho nhóm. Mỗi tệp được giữ thêm 30 ngày và có cảnh báo tối thiểu 7 ngày trước khi xóa. Nếu đủ chỗ, hệ thống khôi phục toàn bộ tệp còn hạn do hệ thống chuyển. Nếu thiếu chỗ, người dùng tự chọn trong thùng rác. Tệp tự xóa và các phiên bản vẫn tính dung lượng.

Khi có lỗi, tắt chính sách trên mọi máy ứng dụng, dừng nhận thanh toán mới và đối chiếu đơn đang chờ trước khi đổi phiên bản. Giữ bốn bảng bổ sung `plan_changes`, `billing_notices`, `storage_quota_windows`, `storage_quota_trash`. Bản cũ không xử lý lịch trả trước hoặc tệp được giữ. Chỉ quay lui sau khi bảo toàn các nghĩa vụ đó và xác minh tương thích theo [quy trình AWS](../../infrastructure/aws/OPERATIONS.vi.md). Quay lui mã không khôi phục tệp đã xóa.
