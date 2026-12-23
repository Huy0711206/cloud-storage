# CloudBox Origin 22/12/2026

Máy cloudbox-app-01 dùng /opt/cloudbox/monitor/boot_retry.py. Bản gốc boot_retry.py.before-fast có SHA256 ae6f6326ea0819a8131a9a75eb44e679fe18098c3e2a41758ff26465d67e8377.

Đã đổi điều kiện ở dòng 25 từ `if not 60 <= uptime <= 1800:` thành `if not 20 <= uptime <= 1800:`. Giữ nguyên tuổi tối thiểu 60 giây của hoạt động ASG thất bại, tối đa hai yêu cầu và 180 giây giữa hai yêu cầu. Drop-in /etc/systemd/system/cloudbox-boot-check.service.d/60-fast.conf chứa [Service] và RestartSec=15s. Giới hạn 40 lượt giữ nguyên nên khi lỗi kéo dài dịch vụ sẽ hết số lượt sớm hơn.

## Hoàn tác trên Origin nếu chưa có thay đổi tiếp theo

```sh
cd /opt/cloudbox/monitor || exit 1
sudo diff -u boot_retry.py.before-fast boot_retry.py
# Chỉ tiếp tục nếu khác đúng một dòng như trên
sudo cp -p boot_retry.py.before-fast boot_retry.py
sudo mv /etc/systemd/system/cloudbox-boot-check.service.d/60-fast.conf /etc/systemd/system/cloudbox-boot-check.service.d/60-fast.conf.off
sudo systemctl daemon-reload
sudo systemctl show cloudbox-boot-check -p RestartUSec
sudo python3 lab_capacity.py verify
```
