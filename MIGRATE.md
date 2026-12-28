# Chuyển từ PowerDeck bản gốc sang bản `_ppt`

Áp dụng cho máy đang cài PowerDeck của `fewtarius` qua Decky Loader.

## Chuẩn bị

- Ba file `PowerDeck_ppt.zip`, `migrate.sh` và `check.sh`, lấy từ trang
  [Releases](https://github.com/harryng0312/PowerDeck/releases). Nếu tự build,
  chạy `./package.sh` trên máy tính có Docker, file zip nằm ở `out/`.
- Đặt cả ba file vào cùng một thư mục trên máy chơi game, ví dụ `~/Downloads`.
- Máy đã đặt mật khẩu sudo (chạy `passwd` nếu chưa đặt).

## Các bước

1. Chuyển sang **Desktop Mode** và mở Konsole.
2. Kiểm tra máy có điều khiển được TDP không (script chỉ đọc, không sửa gì):

   ```bash
   cd ~/Downloads
   sudo bash check.sh PowerDeck_ppt.zip
   ```

   Sửa hết các dòng `FAIL` trước khi đi tiếp. Xem [Điều kiện máy](#điều-kiện-máy).
3. Chạy script cài đặt:

   ```bash
   sudo bash migrate.sh PowerDeck_ppt.zip --reset-tdp
   ```

4. **Khởi động lại máy** (`sudo reboot`). Bước này bắt buộc.
5. Vào Gaming Mode, mở PowerDeck trong menu Decky và kiểm tra như ở mục
   [Kiểm tra](#kiểm-tra).

### Có dùng `--reset-tdp` không?

Bản cũ lưu sẵn một mức TDP vào profile, kể cả khi bạn chưa từng kéo thanh trượt.
Bản `_ppt` coi mức đã lưu là do bạn chọn.

| Cách chạy | Kết quả |
| --- | --- |
| Có `--reset-tdp` | Xoá TDP trong mọi profile. Cắm sạc dùng mức BIOS, dùng pin bằng 2/3 mức đó. |
| Không có | Giữ nguyên TDP cũ. Profile nào đã có TDP thì không áp dụng quy tắc 2/3. |

Các thiết lập khác trong profile (EPP, governor, quạt, GPU) được giữ nguyên ở cả
hai cách.

## Điều kiện máy

| `check.sh` kiểm tra | Nếu không đạt |
| --- | --- |
| Secure Boot đang tắt | Tắt trong BIOS. Plugin không dùng `ryzenadj` khi Secure Boot bật. |
| `ryzenadj` đọc được chip | Trên Bazzite: `sudo rpm-ostree kargs --append-if-missing=iomem=relaxed` rồi `sudo reboot`. |
| Handheld Daemon không chạy | Chỉ là cảnh báo. Tắt phần TDP của nó để hai bên không ghi đè nhau. |

## Script làm gì

1. Kiểm tra file zip. Nếu zip thiếu file thì dừng, không đụng vào máy.
2. Dừng Decky (`plugin_loader`).
3. Sao lưu plugin và thiết lập cũ vào `~/powerdeck-backup-<ngày-giờ>/`.
4. Thay thư mục `~/homebrew/plugins/PowerDeck`.
5. Nếu có `--reset-tdp`: đặt TDP trong các profile về tự động.

Decky được để ở trạng thái dừng cho đến khi bạn khởi động lại. Lý do: chip vẫn
đang giữ công suất do bản cũ ghi, và bản mới sẽ nhầm đó là mức BIOS.

## Kiểm tra

- Thanh TDP ghi `(auto)` hoặc `(firmware)` nếu bạn đã dùng `--reset-tdp`.
- Trong phần TDP có công tắc **Custom PPT** và **Custom TDP Range**.
- Công tắc profile theo game đang đúng ý bạn. Bản rất cũ lưu công tắc này ở chỗ
  khác nên bạn có thể phải bật/tắt lại.
- Rút sạc rồi cắm lại, mức TDP phải tự đổi theo.

Xem công suất thực tế trên chip:

```bash
sudo ~/homebrew/plugins/PowerDeck/RyzenAdj/build/ryzenadj -i
```

## Quay lại bản cũ

Đường dẫn thư mục sao lưu được in ra khi chạy script.

```bash
sudo bash migrate.sh --restore ~/powerdeck-backup-<ngày-giờ>
sudo reboot
```

Lệnh này khôi phục cả plugin lẫn thiết lập. Những thay đổi bạn làm sau khi
chuyển sang bản `_ppt` sẽ mất.

## Lưu ý

- **Cập nhật:** nút cập nhật trong plugin lấy bản từ
  `harryng0312/PowerDeck`, không lấy bản gốc.
- **Không chạy `install.sh`:** script đó tải bản gốc và ghi đè bản `_ppt`.
- **Cài không cần script:** bật Developer Mode trong Decky, chọn
  *Developer → Install Plugin from ZIP File*, rồi khởi động lại máy. Cách này
  không sao lưu và không xoá TDP cũ.

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
| --- | --- |
| `Decky Loader not found` | Chạy bằng `sudo` từ tài khoản đã cài Decky, hoặc đặt đường dẫn: `sudo HOMEBREW=/home/deck/homebrew bash migrate.sh ...` |
| Script dừng giữa chừng, Decky không hiện | `sudo systemctl start plugin_loader` |
| Không thấy thanh TDP | Xem log: `sudo journalctl -u plugin_loader \| grep PowerDeck`. Secure Boot bật sẽ chặn `ryzenadj`. |
