---
name: cloudbox-security
description: Dùng cho đánh giá bảo mật CloudBox về OTP, session, cookie, CSRF, Origin, quyền API hoặc IAM và S3.
---

# CloudBox Security

Với đăng nhập, bắt đầu ở `apps/portal/backend/app/shared/csrf.py`, `shared/sessions.py` hoặc `features/authentication/otp.py` dưới cùng thư mục app. Truy vết từ điểm nhận request tới kiểm tra server và thời điểm thu hồi.

- Đối chiếu `origin_allowed`, `token_matches` và middleware. Kiểm tra ca Origin sai định dạng, khác nguồn dù token hợp lệ, opaque origin và token thuộc phiên khác trong `apps/portal/backend/tests/test_origin_guard.py`. Kiểm tra OTP một lần, hạn dùng và giới hạn thử trong `test_otp.py`. Chỉ dùng dữ liệu giả khi tái hiện.
- Với quyền tệp, phân biệt user, team, link nhận và link chia sẻ. Với AWS, so sánh quyền cần thiết cho từng vai trò với chính sách thực tế, thời hạn URL và phạm vi object. Rà soát bằng dữ liệu đã che, không thử truy cập dữ liệu người khác hoặc tự đổi IAM.
- Ghi vị trí, ảnh hưởng, điều kiện xảy ra, cách khắc phục và test hồi quy. Không chép cookie, OTP, chữ ký, URL reset hay khóa vào báo cáo.
