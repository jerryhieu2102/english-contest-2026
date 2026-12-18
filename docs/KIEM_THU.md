# Báo cáo kiểm thử V2 — Netlify + WebSocket + LED công khai

## Kết quả kiểm thử trong môi trường phát triển

| Kiểm thử | Kết quả |
|---|---|
| 6 nhóm unit test engine, mốc điểm, sao, hủy câu, câu phụ, tranh biện, chấm điểm | PASS |
| HTTP auth, CORS allowlist, WebSocket cùng phòng, 12 tài khoản + BTC + LED | PASS |
| 12 lượt trả lời đồng thời + 480 gói lặp | PASS: chỉ lưu 12 lựa chọn đầu, không ghi đè |
| Timer 20 giây thực, tự đóng; từ chối phiên câu cũ | PASS |
| Tự kết nối lại, giữ đáp án/PIN; DB khôi phục sau khởi động server mới | PASS |
| LED không mật khẩu, chỉ đọc; từ chối lệnh điều khiển; dữ liệu chỉ công bố đúng chế độ | PASS |
| State/patch có số thứ tự, đồng bộ BTC và LED | PASS |
| JavaScript syntax và smoke test 1.299 lượt kết xuất, bao gồm tất cả 34 chế độ LED | PASS |
| Tạo bundle frontend có HTTPS/WSS backend origin, routes và header | PASS |
| Chrome tự động toàn bộ luồng trên V2 | CHƯA chạy do thiếu Chromium executable; có tests/test_browser.py để chạy với Playwright/Chromium |
| Hosting Netlify/Railway thật và Wi-Fi hội trường | CHƯA triển khai/tổng duyệt |

## Độ trễ thử nghiệm (không phải tốc độ Internet/Wi-Fi)

Hai lượt kiểm thử WS V2 trên cùng máy (12 client đồng thời, sau đó mỗi client gửi 40 gói spam):
- Lần 1: trung vị ACK 9,06 ms; lớn nhất 10,33 ms.
- Lần 2: trung vị ACK 11,57 ms; lớn nhất 12,84 ms.

ACK là xác nhận nhận được sau khi server ghi đáp án vào DB. Đây không phải phép đo độ trễ WAN, không đại diện cho Wi-Fi hội trường, không bảo đảm 0 ms. Render smoke test không thay thế kiểm thử layout và tương tác trên trình duyệt thật.

## Tổng duyệt trước thi

- [ ] Backend luôn chạy, có volume bền vững, một replica, HTTPS/WSS hoạt động, region gần Việt Nam; Netlify đúng backend và CORS.
- [ ] Wi-Fi/AP riêng, Internet ổn định; BTC và LED ưu tiên Ethernet; có nguồn và Internet dự phòng.
- [ ] Tạo phòng DIỄN TẬP, đăng nhập đủ 12 ghế; xem tab Mạng và RTT từng ghế ít nhất 30 giây.
- [ ] Mở câu, 12 máy chọn một lượt cùng lúc, bấm nhiều lần. Mỗi ghế chỉ có một lựa chọn.
- [ ] Kiểm tra điểm tại ranh 5/10/15/20 giây, công bố đáp án và điểm từng câu trên LED.
- [ ] Rút mạng một máy sau ACK; reconnect giữ lựa chọn. Thử mất mạng trước khi gửi và hết hạn, sau đó hủy câu nếu cần.
- [ ] Hủy câu, kiểm điểm/sao hoàn lại; đề dự phòng và câu phụ.
- [ ] Test tất cả LED: giới thiệu, roster, 3 bảng, luật, điểm, xếp hạng, Top 4, câu phụ, tranh biện, BGK, trao giải, thông báo, nghỉ, sự cố, màn đen. Kiểm tra font, tỷ lệ và âm thanh trên màn thật.
- [ ] Test hai trận tranh biện, timer, BGK, điểm cuối và xuất file.
- [ ] Backup/restore thử ở phòng diễn tập, xác nhận volume vẫn bảo toàn phòng sau restart.
- [ ] Chốt các giả định về thể lệ trong README; nhập ngân hàng đề thật, tên thật, chủ đề, BGK, PIN chính thức. Không dùng phòng diễn tập làm kết quả thật.
- [ ] Trong lúc thi không deploy lại, không mở tải nặng trên cùng AP, không chuyển backend tùy tiện.
