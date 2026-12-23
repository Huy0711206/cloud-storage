# CloudBox — hướng dẫn làm việc

Đọc một dòng phù hợp bên dưới, mở đúng mục và kiểm tra mã hoặc cấu hình liên quan. Chỉ mở rộng khi có phụ thuộc hay mâu thuẫn. Không nạp cả README, PROGRESS, lịch sử hoặc thư mục QA theo mặc định.

| Nhiệm vụ | Điểm bắt đầu |
|---|---|
| Tiếp tục công việc | Mục mới nhất liên quan trong [PROGRESS](PROGRESS.md), rồi git status và diff |
| Kiến trúc, dữ liệu, quyết định | [Bản đồ dự án](docs/architecture/PROJECT-STRUCTURE.md), chọn đúng tiêu đề |
| Sửa frontend hoặc backend | [Phát triển](docs/development/DEVELOPMENT.md), mục tương ứng và test gần tính năng |
| Kho, quota, quyền nhóm | [Kho tệp](docs/architecture/STORAGE-MODULE.md) và ADR liên kết. Giá và quyền lợi ở [README](README.md) |
| Giao diện | [Thiết kế](docs/design/DESIGN-SYSTEM.md) và packages/design-system |
| AWS, HA, backup, phát hành | [Vận hành AWS](infrastructure/aws/OPERATIONS.vi.md), đọc mục LT 12 trước các bước cũ |

## Giới hạn an toàn

- Production tại cloudbox.rachiba.top dùng ASG, PostgreSQL HA và S3. Xác minh trạng thái thật trước thao tác. Không triển khai, mua dịch vụ, đổi DNS, bật tự khởi động hay tạo thêm bản sao dữ liệu ngoài phạm vi được giao.
- Giữ nguyên project, network, volume Compose, dữ liệu, định danh, hash, giá, lịch sử đơn và thanh toán. Không down -v, reset Lab, tạo lại DB hoặc xóa mã chưa rõ vai trò. Giữ nguồn laptop và Nextcloud chỉ đọc, không khởi động lại. Chuyển nguồn cần đối chiếu checksum, quyền và giao dịch, kể cả các ghi mới trên AWS.
- Không đưa private/, .env, .online, .runtime, .unified-backup, CSV riêng, khóa, OTP, cookie hoặc mã reset vào Git, log, báo cáo hay chỉ mục. Không ghi đè cấu hình người dùng bằng ví dụ.
- Test mặc định dùng SQLite tạm, mail và thanh toán giả. Test đồng thời chỉ trên PostgreSQL cloudbox_qa dùng một lần. Không chạy scripts/operations/one-off để QA. Giữ test di trú, diễn tập và dữ liệu nguồn.
- API tệp kiểm tra quyền và Origin phía server. Kho cá nhân từ chối namespace nhóm. Chủ tài trợ chịu quota cá nhân và nhóm. Khi hạ gói giữ dữ liệu, chặn tăng vượt hạn mức, không tự hết hạn lịch sử nhập. Không suy dung lượng thực từ df trong Docker.
- Billing quản lý giá và hạn dùng. Payments kiểm chữ ký, chống xử lý lặp và kích hoạt nguyên tử. Storage kiểm gói hiện hành. Giữ giá hiển thị khớp DB. Không đổi dependency chỉ để tắt cảnh báo.

## Tiêu chí hoàn thành

Từ gốc repo dùng [check.ps1](scripts/development/check.ps1) với -Mode Docs cho Markdown, Quick -BaseRef main khi đang sửa, Backend hoặc Frontend theo phạm vi, Infra cho script AWS. Xem [điều kiện DB và Docker](docs/development/DEVELOPMENT.md) trước Integration, Browser hoặc Full. Không dùng DB thật. Với quyền hoặc dữ liệu, kiểm tra cả ca từ chối và tính toàn vẹn. Khi thay đổi runtime, ghi rõ cách phát hiện lỗi và quay lui. Trước bàn giao, xem Git diff, ghi lệnh và số test đạt, lỗi, bỏ qua, tách local khỏi CI và triển khai. Không báo đạt cho bước chưa chạy.

## Công cụ và bàn giao

Chọn một Skill theo vấn đề chính nếu đã cài trong ~/.codex/skills. AWS và ASG dùng $cloudbox-aws, schema và HA dùng $cloudbox-database, tệp và quota dùng $cloudbox-storage, xác thực và quyền dùng $cloudbox-security, QA và CI dùng $cloudbox-testing. Khi phiên chưa nhận diện Skill, chỉ đọc SKILL.md tương ứng nếu có. Trên máy mới dùng scripts/development/install_skills.py --install theo hướng dẫn phát triển hoặc tra bảng đầu trang.

Tra cứu symbol bằng graphify def sau khi [kiểm tra chỉ mục](docs/development/DEVELOPMENT.md#graphify). Đối chiếu kết quả với source. Nếu thiếu hoặc cũ, dùng git grep theo đường dẫn hẹp. Không chạy extract trên toàn repo, gửi source hoặc cài công cụ ngoài yêu cầu.

Thay đổi đáng kể thì cập nhật đúng tài liệu gốc và ghi mốc ngắn vào PROGRESS. Đặt bằng chứng thử ở artifacts/qa khi cần. Phân biệt mô phỏng, AWS thực, SMTP chấp nhận và người nhận xác nhận. Báo cáo rõ phần chưa kiểm chứng.

## Quy tắc nhánh GitHub cho CloudBox

Mọi thay đổi mã nguồn CloudBox được đẩy trực tiếp lên nhánh `main` của repo hiện có `Huy0711206/cloud-storage`. Không tạo repo hoặc nhánh mới cho công việc CloudBox. Trước khi đẩy, kiểm tra diff, chạy các kiểm thử liên quan và xác nhận `main` trên remote.
