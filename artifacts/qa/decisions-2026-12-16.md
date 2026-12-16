# Quyết định kỹ thuật trước nâng cấp CloudBox

Ngày 16/12/2026. Các thay đổi hạ tầng bên dưới là đề xuất. Xác nhận lại cấu hình AWS trước khi áp dụng. Tham khảo [sơ đồ và quy trình vận hành](../../infrastructure/aws/OPERATIONS.vi.md), [kết quả đo ALB trước đây](cloudbox-sessions-2026-12-16.md) và [diễn tập mới](readiness-2026-12-16.md).

## Đặt ba thành viên etcd ở ba vùng

```mermaid
flowchart LR
  subgraph B["Vùng B"]
    DB1["PostgreSQL 1"] --- E1["etcd 1"]
  end
  subgraph C["Vùng C"]
    DB2["PostgreSQL 2"] --- E2["etcd 2"]
  end
  subgraph D["Vùng thứ ba dự kiến"]
    O["Origin, sao lưu, giám sát"] --- E3["etcd 3"]
  end
  DB1 <-->|đồng bộ| DB2
  E1 --- E2
  E2 --- E3
  E3 --- E1
```

Một thành viên mỗi vùng cho phép hai thành viên còn lại biểu quyết khi mất một vùng. Hai máy dữ liệu vẫn cần nhau để xác nhận ghi đồng bộ. Giữ nguyên chế độ đồng bộ nghiêm ngặt. Thời gian lên chính và thời gian khôi phục ghi phải đo riêng.

1. Đối chiếu vùng, subnet, route, chính sách Lab và chi phí EC2, EBS, IPv4, lưu lượng liên vùng. Không triển khai nếu dự toán tăng thêm chạm 4 USD trong hạn mức 5 USD. Xác nhận backup phục hồi được, lưu snapshot etcd và cấu hình cũ bảo mật.
2. Dựng Origin thay thế trong subnet thứ ba. Dùng danh tính mới, cấp chứng chỉ đúng tên và IP. Chỉ mở luồng nội bộ giữa các thành viên cần thiết. Không khởi động đồng thời hai lịch backup, hai bộ điều khiển ASG hoặc bản sao thư mục dữ liệu etcd.
3. Khi đủ ba phiếu khỏe, thêm thành viên mới ở vai trò learner. Kiểm tra tiến độ sao chép, kết nối hai chiều, độ trễ và trạng thái đồng bộ. Nâng learner thành voter khi đã bắt kịp, xác nhận cả bốn khỏe trước khi bỏ voter cũ. Cập nhật danh sách endpoint của Patroni và công cụ vận hành. Dừng nếu có lỗi quorum.
4. Kiểm tra tunnel mới qua ALB, phiên đăng nhập, upload, tải lại và SHA-256. Chuyển tác vụ giám sát, sao lưu và khôi phục Lab từng bước. Xác minh chỉ một lịch chạy và cập nhật tài liệu địa chỉ mới. Giữ máy cũ tắt trong thời hạn quay lui đã tính chi phí.
5. Nếu lỗi trước khi loại voter cũ, giữ Origin cũ và loại thành viên thử khi còn quorum. Nếu đã loại, phải đăng ký lại thành viên bằng thư mục dữ liệu mới, đồng bộ và kiểm tra rồi mới bỏ thành viên thay thế. Không khởi động lại dữ liệu etcd đã bị loại. Khi thiếu quorum, ưu tiên khôi phục các thành viên gốc. Không ép chuyển chính.

## Cân bằng tải và mở rộng

- Giữ Round Robin. Bài cũ giảm p95 chỉ 2,68% với Least Outstanding Requests. Lặp lại trên hai target khỏe, cùng phiên bản, cùng tải hỗn hợp và thời gian làm nóng. Đổi thứ tự thử trong lượt thứ hai. Chỉ chuyển nếu p95 giảm ít nhất 10% mà thông lượng và tỷ lệ lỗi không xấu đi.
- Khi cần phát hành canary, dùng trọng số giữa hai target group cho hai phiên bản. Khởi đầu 95/5 sau khi bản mới qua readiness, kiểm tra dữ liệu và tương thích schema. Có lỗi đăng nhập, sai nội dung hoặc mất target mới thì đặt nhóm mới về 0 và xác minh lưu lượng quay về nhóm cũ. Không tạo thêm nhóm ở đợt này.
- Giữ ASG 1–2 máy, CPU mục tiêu 60% trong khi chờ số liệu thực. Ghi riêng thời gian từ cảnh báo tới InService, tới target healthy và tới khi nhận lưu lượng. Đối chiếu CPUCreditBalance, p95, số yêu cầu mỗi target và kết nối DB trước khi đổi ngưỡng. Dừng tải khi lỗi vượt 1% trong một phút, p95 vượt 2 giây hai phút liên tiếp, CPU DB trên 85% ba phút, HA suy giảm hoặc có ảnh hưởng người dùng.
- SQLAlchemy dùng pool_pre_ping. Tính trần kết nối bằng số máy tối đa kể cả lúc thay phiên bản nhân số worker và tổng pool_size + max_overflow từng worker. Cộng kết nối của backup, quản trị, giám sát và chừa dự phòng dưới max_connections. Chỉ thêm PgBouncer khi thấy chờ pool hoặc gần hết kết nối, sau kiểm tra tương thích giao dịch.

## Phiên, S3 và phát hành

- Web giữ phiên lưu trong PostgreSQL, cookie bảo mật, CSRF và thu hồi từng thiết bị. Chỉ cân nhắc JWT ngắn hạn khi có ứng dụng di động hoặc API độc lập. Khi đó kiểm tra issuer, audience, thời hạn, khóa ký và xoay refresh token có khả năng thu hồi. Không đưa JWT vào URL.
- Chưa thêm Redis. Đo truy vấn lặp, thời gian chờ và tỷ lệ có thể dùng cache trước. Không dùng cache làm nguồn duy nhất cho phân quyền, quota hoặc trạng thái thu hồi phiên.
- Giữ S3 Multipart. Kiểm tra phạm vi khóa, thời hạn URL, kích thước, SHA-256, CORS, Block Public Access, vòng đời multipart và quyền IAM. So sánh với DB đang hoạt động và lịch sử phiên bản trước khi kết luận đối tượng thừa. Không tự xóa dựa vào một bản dump cũ.
- Chỉ triển khai image có CI thành công và digest đã đối chiếu. Ghi commit, digest, phiên bản Launch Template, schema và bản sao lưu. Khi lỗi, dừng thay máy, trả về template đã xác minh tương thích với schema, thay từng target và kiểm tra phiên, đọc ghi, checksum. Không phục hồi đè DB đang chạy để quay lui ứng dụng.
