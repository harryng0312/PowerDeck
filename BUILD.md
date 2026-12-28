# Build `PowerDeck_ppt.zip`

Một lệnh duy nhất, `./package.sh`, chạy được trên Mac lẫn Bazzite. Kết quả là
`out/PowerDeck_ppt.zip`.

## Trên Bazzite

Bazzite có sẵn `git`, `python3` và Podman, nên không phải cài thêm gì. Nếu máy
không có Node.js, script tự build giao diện trong container.

Mở Konsole trong Desktop Mode:

```bash
cd ~
git clone --branch my-powerdeck --recurse-submodules \
    https://github.com/harryng0312/PowerDeck.git
cd PowerDeck
./package.sh
```

**Không dùng `sudo`** cho `package.sh`. Lần đầu chạy lâu hơn vì phải tải image.
Khi xong, dòng cuối là `OK: out/PowerDeck_ppt.zip`.

Sau đó cài ngay tại chỗ:

```bash
sudo bash check.sh out/PowerDeck_ppt.zip
sudo bash migrate.sh out/PowerDeck_ppt.zip --reset-tdp
sudo reboot
```

Nếu máy đã cài bản `_ppt` rồi, bỏ `--reset-tdp` để giữ thiết lập.

### Cập nhật lần sau

```bash
cd ~/PowerDeck
git pull
./package.sh
sudo bash migrate.sh out/PowerDeck_ppt.zip
sudo reboot
```

## Trên Mac (Apple Silicon)

Cần Docker Desktop đang chạy. Chip M là ARM còn máy chơi game là x86_64, nên
script ép container chạy x86_64 (`--platform linux/amd64`) và Docker giả lập.

```bash
./package.sh
file out/ryzenadj-build/ryzenadj    # phải thấy "x86-64"
```

Chép sang máy chơi game:

```bash
scp out/PowerDeck_ppt.zip migrate.sh check.sh USER@IP:~/Downloads/
```

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
| --- | --- |
| `Podman or Docker is required` | Cài một trong hai. Trên Mac, mở Docker Desktop. |
| `Cannot connect to the Docker daemon` | Docker Desktop chưa chạy. |
| `exec format error` | Máy không chạy được container x86_64. Trên Mac, cập nhật Docker Desktop. |
| `RyzenAdj` trống hoặc lỗi `cmake` | `git submodule update --init --force RyzenAdj` rồi chạy lại. |
| Muốn build lại từ đầu | `rm -rf out dist node_modules` rồi `./package.sh`. |

Để hướng dẫn chuyển từ bản gốc sang, xem [MIGRATE.md](MIGRATE.md).
