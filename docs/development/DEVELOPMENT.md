# Phát triển và kiểm thử CloudBox

Source hiện hành: apps/portal/frontend (React), apps/portal/backend (FastAPI app.main:app). Đăng ký/OTP tại authentication; tài khoản tại accounts; kho tại storage; gói/giá tại billing; callback/chữ ký/giao dịch tại payments; quản trị tại administration. Không còn source/build/test gateway hoặc Mailpit/Nextcloud.

## Chạy thử trên Windows khi không có Docker

Sau khi cài môi trường Python bên dưới và build frontend, chạy `.\start-local.cmd --preview` từ gốc dự án. Mở địa chỉ hiển thị trong cửa sổ lệnh rồi đăng nhập bằng tài khoản mẫu in ngay bên dưới. Chỉ dùng dữ liệu thử. Mỗi lần mở tạo một kho riêng trên máy với SQLite và bản giao diện đã build gần nhất. Khi sửa giao diện, chạy `pnpm --dir apps/portal/frontend build` trước khi mở lại.

Nhấn Enter trong cửa sổ lệnh để dừng và xóa dữ liệu của phiên thử. Chế độ này không cần cấu hình AWS, SMTP hay OAuth. Lệnh `.\start-local.cmd` không có tham số vẫn dùng Docker như trước.

## Kiểm tra trước khi gửi bản mới

Từ gốc repo dùng PowerShell 7, uv, Python 3.12, Node.js 24 và pnpm 11.25.0. Thiết lập một lần trên máy mới. Không cấu hình hooksPath nếu đã có hook riêng, hãy tích hợp lệnh kiểm tra staged vào hook đang dùng.

```powershell
uv venv --python 3.12 .venv-harness
uv pip install --python .venv-harness/Scripts/python.exe -r scripts/development/qa.lock
.venv-harness/Scripts/python.exe scripts/development/install_skills.py --install
git config --local core.hooksPath .githooks
pwsh -File scripts/development/check.ps1 -Mode Quick -BaseRef main
```

Trên Linux thay Scripts/python.exe bằng bin/python. Nếu đã có môi trường QA tương đương, truyền -PythonExecutable. Nguồn phát hành của năm Skills nằm trong scripts/development/skills. Trình cài chỉ thêm file thiếu và dừng khi bản trên máy khác nội dung. Hook kiểm tra khoảng trắng, tên nhạy cảm và một số mẫu credential trong Git index. CI quét lại toàn bộ index. Không coi đây là bằng chứng repo chưa từng lộ bí mật.

| -Mode | Khi dùng |
|---|---|
| Docs | Markdown nội bộ, credential trong index và git diff --check |
| Quick | Xét file đã sửa và chưa theo dõi. Thêm -BaseRef main cho commit trong nhánh. Với code backend chạy smoke test, frontend dùng tsc và Node. Script chung mở rộng sang cả hai phía. Khi cây sạch không có base chỉ kiểm tra tài liệu, Ruff và quy tắc dự án |
| Backend | Ruff, kiến trúc, pytest trừ PostgreSQL |
| Infra | Kiểm tra shell với Bash, Python, JSON, HA và ASG cô lập |
| Frontend | Cài đúng lockfile, ESLint riêng, Node, resume và build kèm tsc |
| Local | Mặc định gồm Docs, Backend, Infra và Frontend |
| Integration | PostgreSQL dùng một lần, cần -DisposablePostgres |
| Browser | Build và thử image Docker. Dùng -LocalBrowser sau Frontend để kiểm tra bản build trên PC bằng Edge headless, không xác nhận image |
| Full | Local, Integration, Browser và diễn tập failover trong mạng Docker nội bộ. Cần DB tạm, Bash, Chromium của Playwright, Docker và image postgres:16-alpine trong cache |

Ruff kiểm tra các lỗi thực thi phổ biến. ESLint kiểm tra Hooks và logic TS/TSX. Test kiến trúc kiểm soát import giữa các feature, ngoại lệ core/shared và chu trình import Python trực tiếp ở cấp module. Khi phát sinh quan hệ mới, xem trách nhiệm nghiệp vụ trước khi nới quy tắc.

## Kiểm thử trên trình duyệt

```powershell
pwsh -File scripts/development/check.ps1 -Mode Frontend
pwsh -File scripts/development/check.ps1 -Mode Browser -LocalBrowser
```

Playwright kiểm tra đăng nhập, tìm kiếm, xem trước, chia sẻ, khôi phục, kho nhóm và thu hồi phiên. Chỉ chạy với tài khoản giả. Ảnh lỗi che input, textarea, code và pre. Để điều tra local có thể đặt CLOUDBOX_QA_TRACE=1 trong tiến trình QA. Trace có thể chứa phiên và dữ liệu mạng, không chia sẻ hoặc commit. Thư mục artifacts/harness bị Git bỏ qua. Khi chạy Browser với image, cài Chromium bằng Python QA và lệnh -m playwright install chromium.

## Thử thanh toán VNPay

Bộ kiểm thử backend dùng dữ liệu giả và mô phỏng phản hồi của VNPay. Khi kiểm tra thủ công, chỉ dùng [thẻ mẫu của VNPay](https://sandbox.vnpaytest.vn/apis/vnpay-demo/) trên cổng thử nghiệm. Có thể lưu riêng dữ liệu mẫu trong `private/vnpay-sandbox.env` trên máy. Không nhập thẻ thật, đưa tệp vào Git hoặc nạp tệp này vào môi trường chạy ứng dụng. Chỉ nhập thông tin thẻ mẫu trên trang thử nghiệm của VNPay.

Nếu gặp [lỗi 71 khi chọn gói](../architecture/FUNCTIONS.md#thanh-toán-và-chuyển-gói), kiểm tra thông báo và xác nhận lịch sử không có đơn mới. Giao dịch trên trang demo của VNPay dùng mã website riêng. Để xác minh tích hợp CloudBox, cần xuất phát từ CloudBox và kiểm tra kết quả IPN hoặc QueryDR của chính đơn đó.

Cổng mặc định dùng tên miền `sandbox.vnpaytest.vn`. Luôn lấy đúng bộ mã website, khóa ký và URL từ cùng tài khoản thử nghiệm. Đăng ký IPN tại `/billing/vnpay/ipn` trên tên miền công khai của CloudBox và kiểm tra `BASE_URL`. Khi chuyển từ cổng cũ, tạm ngừng tạo đơn rồi đối chiếu ID lớn nhất trong bảng đơn hàng. Chỉ khi có đơn cũ mới đặt đồng thời `VNPAY_PREVIOUS_TMN_CODE`, `VNPAY_PREVIOUS_HASH_SECRET` và `VNPAY_PREVIOUS_LAST_ORDER_ID`. Không chép giá trị của máy chủ sang máy phát triển.

### Kiểm tra đơn cần đối soát và biên nhận

1. Dùng SQLite tạm và phản hồi có chữ ký giả trong `tests/test_native_business.py`. Tái hiện việc tạo đơn Cơ bản, cấp Tiêu chuẩn trước IPN, rồi xác nhận thanh toán. Return chỉ hiển thị kết quả. Đơn `review` giữ thời điểm thanh toán và mã giao dịch, chặn mua trùng và chưa gửi biên nhận.
2. Trong **Quản trị → Đơn hàng**, so khớp mã đơn, giao dịch, khách hàng và số tiền với cổng trước khi chọn **Xử lý đơn**. Nhập lý do, xác nhận rồi kiểm tra **Nhật ký quản trị**. Nếu có sai lệch, giữ đơn để điều tra. Đơn `pending` dùng **Đối soát VNPay**, không dùng thao tác này.
3. Kiểm tra kỳ gói trên **Gói dịch vụ**. Giữ nguyên gói trả phí còn hạn và lên lịch sau kỳ đó. Cấp ngay nếu đang dùng miễn phí hoặc đã hết hạn. Không ghi đè lịch khác. Thử lại cùng IPN và thao tác quản trị phải giữ nguyên đơn, kỳ gói và số lần ghi nhật ký.
4. Chạy `tests/test_receipt.py` với thư giả. Thử lỗi gửi thư, tiến trình dừng trước khi gửi, khóa tài khoản và phục hồi thành công. Mỗi đơn đã chốt mới có một bản ghi `receipt_deliveries`. Lần đầu gửi nền, các lần sau do tác vụ bảo trì mỗi giờ xử lý khi đến hạn, tối đa ba lần tính cả lần đầu. Thư được máy chủ SMTP chấp nhận chưa chứng minh thư đến hộp thư. Nếu tiến trình dừng sau khi SMTP nhận thư nhưng trước khi lưu kết quả thì có thể có thư trùng. Gửi lại thư không chạy lại nghiệp vụ thanh toán.

**Trước khi đưa bản mới vào sử dụng** cần kiểm tra trên PostgreSQL tạm và tạo bảng mới một lần bằng tiến trình khởi động đã kiểm soát trước khi các máy cùng phục vụ. Không phát lại đơn cũ. Kiểm tra đơn đã thu tiền nhưng còn `review`, bản ghi chưa gửi mà hết lượt và các lỗi `Receipt delivery`. Khi cần quay lui, dừng nhận đơn mới và giữ dữ liệu. Bản dùng để quay lui phải đọc được nhật ký `order_review`, lịch kích hoạt và hàng đợi thư. Không hạ thẳng về bản chưa biết loại nhật ký này.

## Trình diễn thanh toán khi mất mạng

Sau khi đã cài môi trường kiểm thử và biên dịch giao diện bằng `pnpm --dir apps/portal/frontend build`, mở [demo-thanh-toan.cmd](../../demo-thanh-toan.cmd) trên Windows. Trên hệ khác, dùng Python trong môi trường kiểm thử để chạy `python -B -I scripts/development/payment_demo.py`. Giữ cửa sổ lệnh mở trong lúc trình diễn.

1. Bấm **Bắt đầu với 5 GB**, chọn gói **Cơ bản** một tháng, kiểm tra giá 39.000 đồng rồi chọn **Tiếp tục**.
2. Chọn **Chờ xác nhận từ cổng** và xem gói vẫn là 5 GB. Mở **Đơn đang chờ**, chọn **Thanh toán thành công** rồi xem gói tăng lên 100 GB và đơn được ghi nhận một lần.
3. Dùng **Bắt đầu lại** để thử tình huống hủy. Bấm **Kết thúc** để dừng máy chủ và dọn dữ liệu tạm.

Bản trình diễn hiển thị nhãn mô phỏng và chỉ nghe trên 127.0.0.1. Bản này dùng SQLite tạm và phản hồi ký bằng khóa tạo cho từng phiên. Không cần thẻ, Docker, tài khoản AWS hay kết nối VNPay. Các đường dẫn điều khiển chỉ tồn tại trong chương trình trình diễn. Kiểm tra độc lập bằng `python -B -I scripts/development/check_payment_demo.py`.

## Frontend

Từ root dự án:

```powershell
Set-Location apps/portal/frontend
pnpm install --frozen-lockfile --ignore-scripts
pnpm check
pnpm build
```

Giữ packageManager pnpm11.25.0 và pnpm-lock.yaml. Không pnpm update để chữa lỗi đường dẫn. node_modules là output cài đặt: nếu đã di chuyển checkout, kiểm junction/virtualStoreDir và cài lại đúng frozen lockfile tại vị trí mới, không sửa thủ công metadata để che lỗi. Trong môi trường kiểm thử không tương tác, đặt CI=true chỉ cho tiến trình cài đặt. Không vô hiệu hóa kiểm tra supply-chain; offline có thể thiếu metadata dù artifact đã cache. Không pin/nâng/hạ dependency trong đợt kiểm cấu trúc.

Vite dùng src/main.tsx, dist/.vite/manifest.json và /static/ui/. Frontend .gitignore giữ node_modules/dist/tsbuildinfo ngoài Git. Token/font ở packages/design-system; scripts/sync-design.py chuyển tới maintenance/sync-design.py và CHỈ sinh tài nguyên CloudBox, đây là tác vụ ghi source có chủ đích, không phải lệnh test.

## Backend

Dùng `pwsh -File scripts/development/check.ps1 -Mode Backend` cho SQLite và dịch vụ giả. Các marker unit, integration, storage, security là bộ lọc theo chủ đề, không bao phủ toàn bộ test. Marker postgres tự gắn khi dùng fixture pg.

**Integration và Full sẽ xóa và tạo lại bảng trên DB thử.** Chỉ đặt TEST_POSTGRES_URL cho DB cloudbox_qa trống, chuyên dùng một lần, tại 127.0.0.1 hoặc ::1, không kèm tùy chọn URL. Chạy `pwsh -File scripts/development/check.ps1 -Mode Integration -DisposablePostgres`. Nếu không có DB cô lập, dùng Backend. Không trỏ vào tunnel tới production. Khi thay đổi test, rà lại ngưỡng 11 ca và ca đồng thời S3 bắt buộc.

Docker cài requirements.txt với ràng buộc runtime.lock. QA dùng qa.lock. Khi chủ động đổi dependency, thực hiện từ root, xem diff phiên bản rồi kiểm tra lại các môi trường.

```powershell
uv pip compile --universal --python-version 3.12 --no-header --no-annotate apps/portal/backend/requirements.txt -o apps/portal/backend/runtime.lock
uv pip compile --universal --python-version 3.12 --no-header --no-annotate -c apps/portal/backend/runtime.lock scripts/development/qa.in -o scripts/development/qa.lock
```

## Git và CI

Tạo nhánh ngắn theo nhiệm vụ, commit riêng từng nhóm, dùng [mẫu PR](../../.github/pull_request_template.md). [CloudBox checks](../../.github/workflows/check.yml) chạy bước phân loại và kiểm tra tài liệu trước. Markdown thuần dừng tại đây. PR chỉ giao diện chạy Frontend và Browser. PR còn lại, push main có code và chạy thủ công dùng bộ đầy đủ. Khi không xác định được diff, chọn đầy đủ. CI giữ XML và ảnh lỗi ba ngày, không tải trace. Chỉ đóng gói image đã kiểm tra ngoài PR. Không có bước deploy.

Hai script release-aws.ps1 và release-aws-portal.sh dùng cho Compose một máy cũ. Xem [quy trình ASG](../../infrastructure/aws/OPERATIONS.vi.md) khi cần phát hành.

## Quy trình hiện hành

Sau thay đổi: chạy kiểm tra liên quan; typecheck/build nếu chạm frontend; QA riêng nếu chạm backend. Đối chiếu mount/dữ liệu và chỉ cập nhật Portal nếu runtime đổi. Build không đồng nghĩa đã deploy. Tài liệu khôi phục ba dịch vụ và verifier cũ là lịch sử, không chạy theo.

## Tự kiểm tra giao diện với dữ liệu QA

- Mở **Kho lưu trữ** từ menu tài khoản góc trên phải. Trong kho cá nhân, tải một ảnh PNG, một PDF và một TXT có dấu tiếng Việt. Bấm tên từng tệp để xem. Kiểm tra ô chọn nằm sát cột tên, menu **Xem trước** vẫn hoạt động và Escape trả tiêu điểm về nút đã mở hộp thoại. Thử cả chế độ màn hình nhỏ.
- Có thể xem TXT, Markdown, CSV, LOG và JSON dưới dạng văn bản, tối đa 256 KiB. Hỗ trợ UTF-8 và UTF-16 có BOM. Dùng **Tải xuống** khi tệp quá lớn, định dạng chưa hỗ trợ hoặc trình duyệt thiếu trình xem PDF.
- Chọn nhiều mục rồi **Di chuyển** hoặc **Chuyển vào thùng rác**. Thử di chuyển hai mục vào thư mục có tệp trùng tên với một mục. Kiểm tra mục thành công được bỏ chọn, mục thất bại vẫn được chọn và có lý do hiển thị. Dùng tìm kiếm để chọn cả thư mục lẫn tệp con, rồi xác nhận tệp con đi cùng thư mục.
- Tải một tệp lớn hơn 8 MiB. Tạm ngắt rồi nối lại mạng trong cùng lượt tải; đối chiếu nội dung tải về. Thử bấm dừng và kiểm tra phần dung lượng đang giữ chỗ. Lượt tải có thể thử lại tối đa ba lần cho mỗi bước. Nếu mất mạng lâu hơn, kiểm tra danh sách sau khi kết nối lại trước khi chọn tải lại.
- Dùng quản trị viên QA kiểm tra **Quản trị → Tổng quan** và **Nhật ký quản trị**. Thử khóa rồi mở khóa một tài khoản mẫu, cấp gói thử và đổi giá một gói mẫu. Kiểm tra các mục trước/sau, chuyển trang khi có hơn 25 mục và thử mở nhật ký bằng tài khoản thường.

Xem [vận hành](../operations/OPERATIONS.md), [cấu trúc](../architecture/PROJECT-STRUCTURE.md).

## Graphify

Công cụ riêng của PC, không thuộc dependency ứng dụng. Bản đã thử là graphifyy 0.9.130 trên Python 3.12, cài bằng `uv tool install --python 3.12 graphifyy==0.9.130`. Từ gốc repo, dùng PowerShell.

```powershell
$env:PYTHONUTF8 = '1'
uv run --offline --no-project --python 3.12 scripts/development/context_graph.py --check
graphify def direct_parts
```

Nếu thiếu graph hoặc digest đổi, dựng lại bằng `uv run --offline --no-project --python 3.12 scripts/development/context_graph.py`. Script lấy nội dung working tree của file Git theo dõi trong backend app và tests, frontend src và tests, cùng Python hạ tầng AWS. Chỉ phân tích AST trong thư mục tạm. Kiểm tra danh sách file trước khi thêm nguồn mới vì bộ lọc bí mật chỉ nhận một số mẫu. Giữ graphify-out/ ngoài Git.

Khi có nhiều định nghĩa, chọn đúng ID từ kết quả truy vấn rồi dùng `graphify query upload --seed apps_portal_backend_app_features_storage_uploads_start_upload --depth 1 --budget 500`. Kiểm tra cạnh bằng source, nhất là khi có alias, import động và wrapper. File mới chưa được Git theo dõi cần đọc trực tiếp.

## Kiểm tra liên kết

Chạy `uv run --offline --no-project --python 3.12 scripts/development/check_context.py`. Bước scope của CloudBox checks chạy cùng kiểm tra cho PR và push main liên quan sau khi đưa lên GitHub. Kiểm tra đích cục bộ của liên kết Markdown nội dòng, bỏ qua URL ngoài và anchor. Liên kết mất trong docs/history và FILE-INVENTORY cũ chỉ được thống kê.
