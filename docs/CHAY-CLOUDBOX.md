# Mở CloudBox trên máy của bạn

Bạn muốn chấm bài, thử tải một tệp lên rồi tải xuống? Hãy làm **phần A**. Chỉ cần máy Windows 10/11 64-bit và Internet để tải mã, cài thư viện lần đầu. Không cần tài khoản AWS, thẻ thanh toán, Docker hay mật khẩu của tác giả.

| Bạn muốn làm gì? | Chọn cách nào? | Sau khi dừng |
|---|---|---|
| Thử ngay bằng tài khoản mẫu | A · Python + Node.js + SQLite | Xóa cả tệp và tài khoản của lần thử |
| Giữ dữ liệu qua nhiều lần mở | B · Docker Desktop + PostgreSQL | Giữ dữ liệu trong hai volume trên máy |
| Xem hệ thống đã triển khai | C · AWS Academy của chủ dự án | Phụ thuộc thời hạn và ngân sách Lab |

Cả hai bản local đều độc lập với AWS. Sau khi Lab hết hạn, bạn vẫn có thể chạy lại mã nguồn. Muốn giữ cả dữ liệu thật, hãy xem mục lưu trữ cuối bài **trước khi mất quyền vào Lab**.

## A. Chạy thử trên Windows

### 1. Cài ba phần mềm

Hướng dẫn dùng máy Intel/AMD 64-bit. Nếu đã cài, hãy kiểm tra phiên bản ở bước 2 trước khi cài lại.

1. Mở [Git for Windows](https://git-scm.com/install/windows), chọn bộ cài x64. Mở tệp .exe, giữ các lựa chọn mặc định, bấm **Next → Install → Finish**. Git giúp lấy đúng mã nguồn và danh sách tệp của dự án.
2. Mở [Python 3.12.10](https://www.python.org/downloads/release/python-31210/), kéo xuống **Files**, chọn **Windows installer (64-bit)**. Tích **Add python.exe to PATH**, giữ trình khởi chạy Python Launcher, bấm **Install Now**. Dự án dùng Python 3.12, không cần gỡ Python phiên bản khác.
3. Mở [Node.js 24](https://nodejs.org/en/download/archive/v24.24.0), chọn bộ cài Windows x64 đuôi **.msi**. Mở tệp, bấm **Next**, đọc và chấp nhận điều khoản nếu đồng ý, giữ npm và PATH, chọn **Install → Finish**.
4. Đóng cửa sổ dòng lệnh đã mở trước khi cài. Bấm phím Windows, gõ **PowerShell**, mở **Windows PowerShell** bình thường. Mỗi dòng lệnh dưới đây chạy riêng bằng phím Enter. Nếu thấy lỗi đỏ, dừng tại dòng đó và xem bảng xử lý lỗi cuối bài.

### 2. Kiểm tra và cài pnpm

```powershell
git --version
py -3.12 --version
node --version
npm.cmd --version
npm.cmd install --global pnpm@11.25.0
pnpm.cmd --version
```

Bạn cần thấy phiên bản Git, Python 3.12.x, Node v24.x, npm và cuối cùng là 11.25.0. Nếu đã có đúng phiên bản [pnpm](https://pnpm.io/installation), có thể bỏ qua dòng cài đặt. Dùng đuôi .cmd để PowerShell không phải chạy tập lệnh .ps1 của npm.

### 3. Lấy mã nguồn

Nếu đã có thư mục dự án từ Git, mở thư mục chứa **start-local.cmd** bằng File Explorer. Bấm thanh địa chỉ, gõ `powershell`, nhấn Enter rồi chuyển tới lệnh kiểm tra bên dưới.

Nếu bắt đầu trên máy mới, chạy ba dòng sau. Thư mục đích sẽ nằm trong thư mục người dùng Windows của bạn.

```powershell
Set-Location $HOME
git clone --branch main https://github.com/Huy0711206/cloud-storage.git CloudBox
Set-Location .\CloudBox
```

Bản thử dùng Git để lấy danh sách mã backend. **Download ZIP** không kèm thư mục .git nên hãy dùng lệnh clone. Nếu đã có thư mục CloudBox, giữ nguyên thư mục cũ và chọn tên khác ở cả hai dòng cuối.

```powershell
git rev-parse --show-toplevel
Test-Path .\start-local.cmd
```

Đường dẫn đầu tiên phải đúng thư mục đang mở và dòng cuối phải in **True**.

### 4. Chuẩn bị ứng dụng lần đầu

Tạo môi trường Python riêng, cài thư viện rồi dựng giao diện. Máy đã có môi trường .venv-harness hoạt động có thể bỏ qua dòng đầu. Không cần chạy Activate.

```powershell
py -3.12 -m venv .venv-harness
.\.venv-harness\Scripts\python.exe -m pip install -r scripts/development/qa.lock
pnpm.cmd --dir apps/portal/frontend install --frozen-lockfile
pnpm.cmd --dir apps/portal/frontend build
Test-Path .\apps\portal\frontend\dist\.vite\manifest.json
```

Chờ từng lệnh kết thúc. Dòng cuối phải trả về **True**. Lần sau chỉ cần bước 5 nếu chưa sửa mã hoặc thay thư viện.

### 5. Mở web và đăng nhập

```powershell
.\start-local.cmd --preview
```

1. Đợi dòng **Local demo only**. Bôi đen địa chỉ từ http đến hết /login, nhấn Ctrl+C khi đang chọn chữ. Dán vào Chrome hoặc Edge. Cổng thay đổi sau mỗi lần mở.
2. Ngay dưới địa chỉ có **Email** và **Password**. Dùng đúng hai giá trị vừa in. Đây là tài khoản mẫu đã xác thực, không cần kiểm tra Gmail.
3. Giữ cửa sổ PowerShell này mở. **Đừng nhấn Enter ở đây khi đang thử** vì Enter sẽ dừng ứng dụng và xóa dữ liệu mẫu.
4. Muốn thử tài khoản thứ hai, mở cửa sổ ẩn danh bằng Ctrl+Shift+N, dán cùng địa chỉ. Dùng `browser-member@gmail.com` với cùng mật khẩu mẫu. Tài khoản thứ ba là `browser-billing@gmail.com`. Các địa chỉ mẫu chỉ dùng đăng nhập local, không gửi thư tới chúng.

### 6. Thử như một người dùng thật

1. Mở Notepad, gõ “Xin chào CloudBox”, nhấn Ctrl+Shift+S, lưu trên Desktop với tên **Demo-CloudBox.txt**.
2. Vào kho cá nhân, chọn tải tệp lên, chọn tệp vừa tạo và bấm **Open**. Chờ tên tệp hiện trong danh sách.
3. Gõ **Demo-CloudBox** vào ô tìm kiếm. Mở menu của tệp, chọn tải xuống rồi so nội dung với bản trên Desktop.
4. Giữ web đang chạy và mở [hướng dẫn xem SQLite](XEM-DATABASE.md) trong cửa sổ thứ hai. Bạn có thể đối chiếu tên, dung lượng và chủ tệp ngay lúc này.
5. Thử đưa tệp vào thùng rác rồi khôi phục. Đọc lại danh sách trong database sau mỗi thao tác.
6. Khi xong, quay về PowerShell đầu tiên, nhấn Enter một lần. Muốn chạy lại, mở PowerShell tại thư mục dự án và lặp bước 5.

Bản thử ưu tiên kho tệp và tài khoản mẫu. Google OAuth, thư OTP và thanh toán VNPay cần cấu hình riêng. Không dùng tài khoản thật hay nhập thông tin thanh toán vào bản thử.

## B. Chạy lâu dài với Docker Desktop và PostgreSQL

Dùng trên máy mới hoặc thư mục cài mới. Chỉ cần Git và Docker Desktop, Docker sẽ dựng cả giao diện và backend. Đọc bước A3 để lấy mã nguồn. Nếu từng chạy CloudBox trên máy này, hãy kiểm tra volume cũ trước khi tạo môi trường mới.

### 1. Cài Docker Desktop

1. Mở [hướng dẫn Docker Desktop cho Windows](https://docs.docker.com/desktop/setup/install/windows-install/), kiểm tra điều kiện Windows và WSL 2. Mở Task Manager → Performance → CPU, kiểm tra **Virtualization** đang Enabled.
2. Nếu chưa có WSL, mở PowerShell bằng **Run as administrator**, chạy `wsl --install`, khởi động lại khi được yêu cầu và hoàn tất thiết lập. Chạy `wsl --update` rồi `wsl --status`.
3. Tải Docker Desktop for Windows đúng kiến trúc, mở bộ cài, chọn WSL 2 nếu có lựa chọn, hoàn tất rồi mở Docker Desktop. Chờ Engine chạy và dùng Linux containers.
4. Mở PowerShell thường tại thư mục dự án, chạy lần lượt.

```powershell
docker version
docker compose version
docker volume ls
docker compose ls -a
```

Cần thấy cả **Client** và **Server**. Nếu có dự án cũ, volume **cloud-storage_cloudbox_data** hoặc tệp .env cũ, đừng tạo lại tùy tiện. Volume tệp có tên cố định nên hai bản clone vẫn có thể dùng chung dữ liệu. Mở lại đúng thư mục và cấu hình ban đầu. Nếu chỉ muốn thử, dùng phần A.

### 2. Tạo cấu hình riêng trên máy mới

```powershell
if (Test-Path .env) { Write-Warning 'Đã có .env, giữ nguyên bản cũ' } else { Copy-Item .env.example .env }
notepad.exe .env
```

Chỉ sửa **bản mới**. Mỗi dòng có tên biến, dấu bằng và giá trị. Giữ nguyên tên biến. Không đưa .env lên GitHub hoặc gửi cho người chấm.

- Đặt `BASE_URL=http://localhost:8000` và giữ `POSTGRES_USER=cloud`.
- Đặt `ADMIN_EMAIL` thành email quản trị bạn quản lý. Đặt `ADMIN_PASSWORD` thành mật khẩu riêng mạnh. Lưu trong trình quản lý mật khẩu.
- Tạo hai giá trị ngẫu nhiên khác nhau cho `POSTGRES_PASSWORD` và `SECRET_KEY`. Có thể chạy dòng sau **hai lần** trong PowerShell riêng tư, mỗi lần lấy một kết quả 64 ký tự. Không chiếu màn hình ở bước này.

```powershell
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [BitConverter]::ToString($b).Replace('-','')
```

- Nếu chưa dùng email, để trống sau dấu bằng ở SMTP_HOST, SMTP_USER, SMTP_PASSWORD và MAIL_FROM. Giữ SMTP_PORT là 587. Để trống các khóa Google và VNPay. Nhấn Ctrl+S rồi đóng Notepad.
- Quản trị viên được tạo khi khởi tạo ứng dụng nếu email chưa tồn tại. Sửa ADMIN_PASSWORD về sau không đặt lại mật khẩu của tài khoản đã có. Để thử kho cá nhân ngay khi chưa có SMTP, dùng phần A.

### 3. Khởi động và kiểm tra

Chỉ dùng tệp Compose gốc cho localhost. Chạy `start-local.cmd` thiếu `--preview` sẽ dùng thêm cấu hình tên miền công khai nếu có tệp named và mở website công khai.

```powershell
docker compose -f docker-compose.yml config --quiet
docker volume create cloud-storage_cloudbox_data
docker compose -f docker-compose.yml up -d --build --wait db portal
docker compose -f docker-compose.yml ps
Invoke-RestMethod http://localhost:8000/healthz
```

Chờ db và portal báo healthy, kết quả kiểm tra có status **ok**. Mở [trang đăng nhập local](http://localhost:8000/login), nhập ADMIN_EMAIL và ADMIN_PASSWORD vừa đặt. Chọn **Quản lý người dùng** hoặc mở [danh sách trên máy](http://localhost:8000/admin/users). Xem [cách mở PostgreSQL](XEM-DATABASE.md).

### 4. Dừng và mở lại

Dừng ứng dụng khi học xong, giữ nguyên dữ liệu.

```powershell
docker compose -f docker-compose.yml stop
```

Lần sau mở Docker Desktop, quay về đúng thư mục và chạy lại.

```powershell
docker compose -f docker-compose.yml up -d --wait db portal
```

Khi sửa mã, thêm `--build` như bước 3. Không dùng `down -v`, xóa volume hoặc Reset Docker Desktop. PostgreSQL lưu thông tin trong db_data, còn nội dung tệp ở cloud-storage_cloudbox_data. Sao lưu cả hai cùng mốc trước khi chuyển máy.

## C. Mở môi trường AWS đã triển khai

1. Chủ Lab đăng nhập [AWS Academy](https://awsacademy.instructure.com/login/canvas), vào khóa học → **Modules → Lab Instructions: Building a Highly Available, Scalable Web Application**. Kiểm tra ngân sách và thời gian còn lại. Chỉ bấm **Start Lab** khi được phép sử dụng ngân sách và Lab đang dừng.
2. Khi đèn xanh, bấm **AWS**, cho phép tab mới của trang Lab nếu trình duyệt chặn. Chọn **N. Virginia (us-east-1)** → **EC2 → Instances**. Kiểm tra cloudbox-app-01, cloudbox-db-primary và cloudbox-db-standby. Đợi các kiểm tra EC2 hoàn tất. Không tự bật máy thuộc Auto Scaling Group.
3. Mở [kiểm tra sẵn sàng](https://cloudbox.rachiba.top/readyz) rồi [đăng nhập](https://cloudbox.rachiba.top/login). Lab xanh có thể sớm hơn ứng dụng. Nếu gặp lỗi 502/503 lúc mới mở, đợi và thử lại. Nếu kéo dài, xem [vận hành AWS](../infrastructure/aws/OPERATIONS.vi.md), mục Phiên Lab, LT12 và cập nhật LT19.
4. Để đối chiếu dữ liệu, xem [mở PostgreSQL qua Session Manager](XEM-DATABASE.md). Khi kết thúc, đóng phiên quản trị và thực hiện quy trình **End Lab** trong tài liệu vận hành khi không còn người dùng. Đóng trình duyệt không dừng Lab. Tránh **Reset**.

Các bước này dùng hạ tầng đã có. Một tài khoản AWS mới cần dựng lại mạng, quyền, PostgreSQL HA, S3, ứng dụng, ALB, tên miền và bí mật riêng theo [tài liệu hạ tầng](../infrastructure/aws/OPERATIONS.vi.md). Không cần triển khai AWS để chấm bài local.

## Khi có lỗi

| Bạn nhìn thấy | Thao tác tiếp theo |
|---|---|
| Không nhận git, py, node hoặc pnpm | Mở PowerShell mới. Thử `where.exe git`, `py -0p`, `where.exe node`, `where.exe pnpm`. Cài lại đúng thành phần còn thiếu. |
| not a git repository | Kiểm tra thư mục bằng `Get-Location`. Nếu dùng ZIP hãy clone lại như A3. |
| Thiếu Python hoặc playwright | Kiểm tra `Test-Path .\.venv-harness\Scripts\python.exe` và chạy lại A4. Dùng Python trong .venv-harness. |
| Build the frontend before --local | Chạy lại hai dòng pnpm ở A4 và kiểm tra manifest. |
| Không vào được trang preview | Dùng URL vừa in ở lần chạy này. Kiểm tra cửa sổ PowerShell còn mở và chưa nhấn Enter. |
| Docker báo lỗi engine hoặc pipe | Mở Docker Desktop, đợi Server xuất hiện trong docker version. |
| Cổng 8000 bận | Chạy `Get-NetTCPConnection -LocalPort 8000`, đối chiếu OwningProcess trong Task Manager. Không tắt tiến trình chưa rõ. Bản A tự chọn cổng khác. |
| Portal chưa healthy | Xem `docker compose -f docker-compose.yml logs --tail 40 portal db` trên máy riêng, che dữ liệu nhạy cảm trước khi chia sẻ. Đừng xóa volume để thử lại. |

## Giữ dự án cho lần sau

Lưu lại kết quả `git rev-parse HEAD` cùng phiên bản Python, Node, pnpm. Giữ mã nguồn, tệp khóa thư viện và tài liệu. Khi bàn giao, gửi đường dẫn Git hoặc bản sao Git sạch, tránh gửi nguyên thư mục đang chứa cấu hình riêng. Xem [hướng dẫn phát triển](development/DEVELOPMENT.md) khi muốn chạy kiểm thử.

Trước khi AWS hết hạn, kiểm tra bản sao PostgreSQL và dữ liệu S3, kể cả phiên bản tệp, có thể phục hồi ở nơi bạn còn quyền truy cập. Giữ cấu hình bí mật riêng và thử phục hồi trên môi trường cô lập. Git không chứa tài khoản hoặc tệp thật. Sao chép riêng database sẽ thiếu nội dung tệp. Chuyển dữ liệu từ S3 sang kho đĩa local cần kế hoạch di chuyển và kiểm tra tính toàn vẹn riêng.
