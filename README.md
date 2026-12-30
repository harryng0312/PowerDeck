# PowerDeck EX

Plugin [Decky Loader](https://decky.xyz) để chỉnh công suất, CPU, GPU, quạt và khung hình cho máy chơi game cầm tay chạy Linux. Đây là bản fork của [fewtarius/PowerDeck](https://github.com/fewtarius/PowerDeck).

**Đã test trên GPD Win 5.** Các máy khác trong bảng tương thích chưa được test.

## Tính năng

- **TDP** theo watt, kèm `Custom PPT` (fPPT/sPPT) và giới hạn dải thanh trượt.
- **Giới hạn công suất theo máy**: không profile nào đặt được quá mức trong bảng bên dưới.
- **Profile theo từng game**, riêng cho lúc cắm sạc và lúc dùng pin. Chưa đặt TDP cho pin thì plugin lấy 2/3 mức cắm sạc.
- **Game chưa chỉnh TDP** lấy TDP của profile `Default`. `Default` cũng chưa chỉnh thì tính từ mức BIOS: đến 54W lấy 2/3, phần vượt cộng thêm 1/4 (BIOS 45W → 30W cắm sạc, 20W dùng pin).
- **Chuyển `Plugged in` / `Battery` bằng tay** để chỉnh và dùng thử profile kia mà không cần cắm, rút sạc. Plugin tự quay về nguồn thật khi bạn cắm/rút sạc, đổi game hoặc khởi động lại.
- **CPU**: số nhân, SMT, boost, governor, EPP. BIOS đã tắt Core Performance Boost thì nút CPU Boost bị khoá và plugin không ghi gì về boost.
- **GPU**: chế độ và xung nhịp.
- **Frame Limit, Refresh Rate, VRR** lưu theo từng profile (chỉ trong Gaming Mode).
- **Quạt** (máy GPD có driver `gpd-fan`): các mức có sẵn và **custom fan curve** 2–10 điểm, chỉnh từng 1% và 1°C, chỉ áp khi bấm `Save`.
- **Giới hạn sạc pin** trên máy hỗ trợ.
- **App Desktop Mode** ([PowerDeck Desktop](https://github.com/harryng0312/PowerDeckDesktop)) dùng chuột hoặc cảm ứng.

## Ảnh màn hình

Chụp từ app Desktop Mode với dữ liệu mẫu của GPD Win 5. Panel trong Gaming Mode có cùng bố cục, theo giao diện của Steam.

| TDP | Đang dùng profile pin khi cắm sạc | Fan curve |
|:---:|:---:|:---:|
| <img src="images/screenshots/tdp.png" width="260" alt="Tab TDP"> | <img src="images/screenshots/battery-profile.png" width="260" alt="Đang dùng profile Battery"> | <img src="images/screenshots/fan.png" width="260" alt="Custom fan curve"> |

| CPU | Khi Secure Boot còn bật |
|:---:|:---:|
| <img src="images/screenshots/cpu.png" width="260" alt="Tab CPU"> | <img src="images/screenshots/secure-boot.png" width="260" alt="Màn khoá Secure Boot"> |

## Máy tương thích

Giới hạn công suất tính bằng watt: duy trì / chậm (sPPT) / nhanh (fPPT).

| Máy | Giới hạn | Quạt | Đã test |
|---|---|---|---|
| **GPD Win 5** | 80 / 85 / 85 | Có | ✅ |
| ASUS ROG Ally X | 30 / 35 / 35 | Không | Chưa |
| Lenovo Legion Go | 30 / 32 / 41 | Không | Chưa |
| Lenovo Legion Go 2 | 35 / 37 / 45 | Không | Chưa |
| OneXPlayer chip AMD (F1, 2, X1, G1 A) | 30 / 32 / 41 | Không | Chưa |
| MSI Claw A8 (AMD) | 35 / 40 / 48 | Không | Chưa |

- Nếu plugin không đọc được mức TDP của BIOS, máy dùng chip Z1 Extreme, Z2 Extreme, HX 370/375, 7840U hoặc 8840U sẽ mặc định 25W khi cắm sạc (17W khi dùng pin), cho tới khi bạn tự đặt. Win 5 không áp dụng.
- Số liệu của Win 5 lấy từ BIOS. Các máy còn lại lấy từ công cụ cộng đồng ([hhd](https://github.com/hhd-dev/hhd)), không phải thông số của hãng.
- Máy AMD không có trong bảng vẫn chạy, nhưng chỉ bị giới hạn theo chip, có thể cao hơn mức máy chịu được.
- **Chip Intel chưa được hỗ trợ**: plugin chỉ hiện thông báo và không thay đổi gì.

## Yêu cầu

- SteamOS, Bazzite hoặc Linux tương tự, đã cài Decky Loader.
- Chip AMD.
- **Secure Boot đã tắt** trong BIOS. Nếu còn bật, plugin khoá toàn bộ chức năng và hiện hướng dẫn. Máy cài song song Windows thì lưu khoá khôi phục BitLocker trước khi tắt.
- Nếu đang chạy Handheld Daemon thì tắt phần chỉnh TDP của nó, tránh hai bên ghi đè nhau.

## Cài đặt plugin

1. Trong Decky: mở cài đặt, bật **Developer Mode**.
2. Mở [trang Releases](https://github.com/harryng0312/PowerDeck/releases/latest) và tìm file `PowerDeck_<version>_EX.zip`.
3. Vào **Developer → Install Plugin from URL** rồi dán link của file đó, hoặc tải file về và chọn **Install Plugin from ZIP File**.
4. Mở menu Quick Access, chọn PowerDeck và kiểm tra tên máy, mức TDP tối đa đúng như bảng trên.

**Đang dùng PowerDeck gốc của fewtarius?** Làm theo [MIGRATE.md](MIGRATE.md) để sao lưu và chuyển sang. Đừng dùng `install.sh`: script đó tải bản gốc, không phải bản này.

**Kiểm tra máy trước khi cài** (chỉ đọc, không thay đổi gì): tải `check.sh` và file zip từ Releases vào cùng một thư mục, rồi chạy trong Konsole:

```bash
sudo bash check.sh PowerDeck_*_EX.zip
```

Trên Bazzite, nếu `ryzenadj` báo lỗi truy cập bộ nhớ:

```bash
sudo rpm-ostree kargs --append-if-missing=iomem=relaxed
sudo reboot
```

## App Desktop Mode (không bắt buộc, không cần cài)

App desktop **không bắt buộc**: mọi chức năng đã có trong plugin. Nếu muốn dùng chuột hoặc cảm ứng trong Desktop Mode, bạn **không cần cài**, chỉ giải nén rồi chạy.

Cài plugin trước. Sau đó tải file `PowerDeck_desktop_<version>_EX.tar.gz` từ [trang Releases](https://github.com/harryng0312/PowerDeck/releases/latest) và chạy:

```bash
tar -xzf PowerDeck_desktop_*_EX.tar.gz
./PowerDeckDesktop/app/powerdeck-desktop
```

Nếu muốn có biểu tượng ngoài Desktop và trong menu ứng dụng thì chạy thêm (không cần `sudo`):

```bash
bash PowerDeckDesktop/install.sh
```

## Cập nhật và gỡ

- **Cập nhật plugin:** tab **More → Check for Updates**, hoặc cài lại file mới nhất từ Releases. App desktop cũng nên tải bản mới theo plugin.
- **Gỡ plugin:** gỡ trong cài đặt của Decky.
- **Gỡ app desktop:** xoá thư mục đã giải nén. Nếu đã chạy `install.sh` thì chạy thêm `bash PowerDeckDesktop/install.sh --uninstall`.

## Build từ mã nguồn

Cần git, python3 và Podman hoặc Docker.

```bash
git clone -b develop https://github.com/harryng0312/PowerDeck.git
cd PowerDeck
./package.sh   # ra out/PowerDeck_<version>_EX.zip
```

## Giấy phép

GPL-3.0, xem [LICENSE](LICENSE). Dựa trên PowerDeck của fewtarius; `ryzenadj` từ [FlyGoat/RyzenAdj](https://github.com/FlyGoat/RyzenAdj).
