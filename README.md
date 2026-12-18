# HỘI THI TIẾNG ANH 2026 — VÒNG CHUNG KẾT

**Dành cho thanh niên Thành phố lần II · Tự hào tuổi trẻ Thành phố mang tên Bác**

Bộ mã nguồn tự vận hành. Ngày thi: 27/12/2026, Hội trường Beethoven, Trường Đại học Quốc tế Hồng Bàng.

## 1. Triển khai Netlify + máy chủ thời gian thực (khuyến nghị nếu cần link Internet)

### Cấu trúc gói

- `NETLIFY_UPLOAD/`: **chỉ frontend**. Đây là thư mục kéo thả lên Netlify. Cấu hình API ban đầu để trống nhằm tránh gửi mật khẩu đến nhầm server.
- `server.py`, `engine.py`, `Dockerfile`, `public/`, `requirements.txt`: backend Python + WebSocket + SQLite. Không upload toàn bộ ZIP vào Netlify Drop.
- `prepare_netlify.py`: tạo lại thư mục NETLIFY_UPLOAD với địa chỉ backend HTTPS; tự cập nhật cấu hình kết nối và CSP.

Phương án sử dụng Netlify CDN cho giao diện và Railway (hoặc VPS tương đương) cho kết nối WebSocket lâu dài. Tất cả thiết bị dùng chung **một server và một mã phòng**; không dùng Netlify Functions để chuyển đáp án. Gói này chưa được triển khai lên tài khoản hosting thực của BTC. Chi phí Railway tùy gói và sử dụng; kiểm tra quota trước ngày thi.

### Bước A — Tạo tên miền Netlify

1. Giải nén ZIP. Vào https://app.netlify.com/drop và kéo thư mục `NETLIFY_UPLOAD` lên để tạo site. Đổi tên site nếu muốn.
2. Ghi lại origin chính xác, ví dụ `https://hoi-thi-2026.netlify.app`. Lần đầu mới chỉ xem giao diện, chưa đăng nhập thi được.
3. Không tạo nhiều bản sao site khác nhau trong ngày thi. Nếu đổi domain, phải cập nhật ALLOWED_ORIGINS.

### Bước B — Khởi tạo backend Railway

1. Tạo GitHub repository **private** từ toàn bộ mã nguồn đã giải nén (không cần file ZIP). Tạo Railway project, deploy service từ repository. Railway sẽ dùng Dockerfile ở thư mục gốc. Hoặc triển khai Dockerfile trên VPS HTTPS riêng.
2. Chọn khu vực Singapore (nếu có), một instance/replica. **Tắt Serverless/sleep**, giữ service chạy liên tục. Dùng một volume gắn đường dẫn `/app/data` để bảo toàn phòng, điểm và phiên qua restart. Không scale nhiều replica cùng DB.
3. Thêm biến môi trường:
   - `ADMIN_PASSWORD`: mật khẩu mạnh riêng của BTC, tối thiểu 12 ký tự. Không ghi vào GitHub, frontend hay chia sẻ thí sinh.
   - `ALLOWED_ORIGINS`: origin Netlify từ bước A, không có dấu / cuối hay đường dẫn. Có thể liệt kê các origin chính xác, phân cách bằng dấu phẩy nếu có domain phụ.
   - `CONTEST_DATA`: `/app/data`.
   - PORT: dùng cổng do Railway cấp tự động (backend đọc biến PORT); healthcheck path `/health`.
4. Trong Networking, tạo public HTTPS domain. Mở `https://<domain-backend>/health` để kiểm tra server trả OK. Đảm bảo server đã nhận đủ biến môi trường và volume.
5. Xem tài liệu chính thức: https://docs.railway.com/ và https://docs.netlify.com/ . Tên mục giao diện có thể thay đổi theo thời điểm. Giữ dịch vụ chạy và còn hạn mức, không redeploy khi thi.

### Bước C — Kết nối Netlify tới backend

Cài Python rồi chạy ở thư mục giải nén (thay bằng domain backend thật):
```bash
python prepare_netlify.py https://your-service.up.railway.app
```
Kéo lại thư mục `NETLIFY_UPLOAD` vào phần Deploys trên **site Netlify đã tạo**, không tạo site mới. Script cập nhật cả `static/config.js` và `_headers` để cho phép HTTPS API và WSS trực tiếp. Nếu dùng Git deployment, `netlify.toml` đã chọn sẵn thư mục publish; commit NETLIFY_UPLOAD sau khi thiết lập. Không đưa mật khẩu vào config.js.

### Bước D — Đăng nhập và tổng duyệt

- BTC: `https://<domain-Netlify>/organizer` — mật khẩu ADMIN_PASSWORD; tạo phòng diễn tập, rồi phòng chính thức.
- Thí sinh: `https://<domain-Netlify>/contestant?room=MA_PHONG` — mã ghế 01–12 và PIN riêng.
- LED: `https://<domain-Netlify>/stage?room=MA_PHONG` — **không mật khẩu, không PIN**. Link đọc công khai theo mã phòng; chỉ mở cho người cần xem. BTC chọn màn LED từ tab LED.
- Tab **Mạng** kiểm tra kết nối/RTT của 12 ghế. Khi ghế offline hoặc RTT cao, BTC được cảnh báo trước khi mở câu. Phải tổng duyệt trên mạng Wi-Fi thực trước ngày thi. Không nhầm độ trễ ACK trên localhost với độ trễ Internet.

## 2. Chạy nội bộ khi cần diễn tập/phương án dự phòng LAN

1. Cài Python 3.11 trở lên. Chạy `start.bat` (Windows) hoặc `chmod +x start.sh && ./start.sh` (Mac/Linux). Lần đầu cần Internet cài aiohttp. Nếu đã cài phụ thuộc, chạy `python server.py`.
2. BTC mở `http://localhost:8080/organizer`. Mật khẩu được tạo ngẫu nhiên lần đầu và lưu ở data/admin-password.txt (hoặc biến ADMIN_PASSWORD). Máy server phải luôn mở.
3. Thí sinh và LED cùng mạng riêng với server; truy cập IP LAN thật, ví dụ `http://192.168.1.20:8080/contestant?room=MA_PHONG` và `/stage?room=MA_PHONG`. Cho phép firewall trong mạng Private tin cậy, kiểm tra AP isolation và subnet. LAN HTTP không mã hóa nên không dùng trên mạng công cộng.
4. Không chuyển tự động giữa cloud và LAN: hai database khác nhau có thể dẫn tới điểm lệch. Nếu cần chuyển, BTC dừng thi, ghi nhận sự cố, khôi phục từ backup nhất quán hoặc dựng lại phòng với xác minh kết quả; hủy câu bị ảnh hưởng nếu cần. Không chạy đồng thời hai nơi chấm cùng phòng.
5. VPS tùy chọn: `docker compose up -d --build`, dùng HTTPS/WSS reverse proxy (Caddyfile.example); volume data riêng, một replica. Chỉ mở cổng HTTP/HTTPS cần thiết, giữ backend riêng sau proxy.

## 3. Quy trình BTC theo thể lệ

### Trắc nghiệm
- Trong **Ngân hàng đề**, tạo khung 20+3 hoặc nhập CSV/JSON mẫu trong `docs/`. Các câu hỏi diễn tập chỉ minh họa, không phải đề thật; phòng chính thức ban đầu rỗng.
- Mã nhóm: english (3), culture (4), city (3), international (3), law (3), youth (4). 20 câu chính + 3 dự phòng. Mỗi câu tiếng Anh, 4 lựa chọn, A/B/C/D là đáp án đúng. Nhà tổ chức chịu trách nhiệm nội dung, độ chính xác, xen kẽ nhóm và mức độ tăng dần. Trình tự được BTC chọn khi công bố. Sửa đề và danh sách trước câu đầu; sau đó khóa.
- Điều khiển: chọn câu → công bố nhóm nội dung (chỉ nhóm + số câu) → thí sinh đặt sao → mở câu (câu hỏi + lựa chọn hiện đồng thời) → tự đóng 20 giây → BTC công bố/chấm điểm. Thí sinh chỉ được chọn một lần; không sửa.
- Điểm tính tại server: 0–5s = 10, trên 5–10s = 8, trên 10–15s = 6, trên 15 đến hết thời gian = 4. Sao đúng x2; sao sai -5; không trả lời 0. Tổng lý thuyết tối đa 210. Thời điểm nhận tại server là căn cứ, không dùng timestamp client. Tại thời điểm deadline, cửa sổ đóng.
- Hủy câu: nhập lý do, xác nhận. Kết quả tất cả thí sinh bị hủy kể cả khi đã chấm, sao được hoàn lại, chọn câu dự phòng thay thế đúng thứ tự. Hệ thống lưu bản ghi hủy; không cho hủy khi hết câu dự phòng. BTC phải xử lý ngoài hệ thống nếu đã dùng hết 3 câu dự phòng.
- Sau 20 câu hợp lệ, qua Xếp hạng & câu phụ. Nếu đồng điểm ở ngưỡng Top 4, BTC mở giành quyền trả lời, server chỉ nhận người bấm đầu tiên trong nhóm đủ điều kiện; BGK chấm đúng/sai. Nếu sai, có thể mở lượt mới cho người còn lại. Chỉ những người đồng điểm ở ngưỡng mới được chọn; giữ người đã thắng. Quyết định đặc biệt BGK cần lý do.
- Xem LED quy trình, xếp hạng hoặc mở màn hình chờ. LED không nhận đáp án đúng trước công bố.

### Tranh biện
- Chốt Top 4; nhập tối thiểu 2 chủ đề và tên từng giám khảo. Bốc thăm một lần ngẫu nhiên 2 trận, phe Đồng thuận/Phản đối, chủ đề không lặp.
- BTC bấm đồng hồ lượt chuẩn bị 180s, lượt 1 Đồng thuận/Phản đối 180s mỗi phe, lượt 2 180s mỗi phe, lượt 3 120s mỗi phe. Kết thúc từng lượt, chọn lượt tiếp; kết thúc sớm không cộng dồn. Tạm dừng chỉ dùng khi BTC xử lý sự cố, tiếp tục giữ đúng số giây còn lại.
- BGK được hỏi thêm sau lượt 3, tối đa 2 câu/thí sinh, 120s/câu; chọn người hỏi và bắt đầu đồng hồ. Sau đó chuyển trận.
- Nhập điểm từng BGK/từng thí sinh: lập luận 35, phản biện 25, tiếng Anh 25, phong thái 15. Tất cả số nguyên; hệ thống kiểm tra phạm vi và đủ phiếu. Điểm trung bình cộng, đồng điểm xét trắc nghiệm; nếu vẫn đồng điểm, BTC nhập thứ tự BGK và lý do (chỉ thay đổi giữa người bằng cả hai điểm).
- Kết quả chung cuộc chỉ dựa trên điểm tranh biện, không cộng điểm trắc nghiệm. Kết thúc / xuất CSV, lưu toàn bộ hồ sơ JSON.

## 4. Các giả định phải xác nhận trước tổng duyệt

- Bảng lượt 3 trong Word ghi “02 phút” cho phe Đồng thuận nhưng ô Phản đối ghi “hút” (lỗi trình bày). Áp dụng 02 phút cho **cả hai phe**, phù hợp cách luân phiên.
- Thể lệ nêu sao sai -5, không trả lời thông thường không trừ; chưa nói rõ sao đã đặt nhưng không trả lời. Hệ thống tính **0 điểm nếu không trả lời**, và sao vẫn được sử dụng (trừ khi hủy câu). BTC xác nhận.
- Thể lệ chưa quy định thời gian bấm chuông phụ. Hệ thống đặt cửa sổ **30 giây**, BTC có thể hủy lượt/mở lại.
- Chỉ có bản thông báo danh sách trống, không có đề chính thức, tên thí sinh hoặc chủ đề chính thức. BTC nhập những dữ liệu thật, kiểm duyệt trước ngày thi.

## 5. Kiến trúc tốc độ & an toàn

- Python aiohttp + WebSocket hai chiều kết nối lâu dài: không polling REST để gửi đáp án; mọi câu hỏi được đẩy từ server. Mã room và mã phiên câu hỏi UUID tách biệt mỗi lượt.
- Single-process authoritative server: ghi thời điểm nhận theo đồng hồ monotonic, kiểm tra pha và deadline tại server, chỉ chấp nhận lựa chọn đầu tiên cho mỗi mã thí sinh/câu. Gói đến muộn hoặc từ câu cũ bị từ chối; retry giữ lựa chọn đã ghi nhận. Không dựa vào giờ client.
- ACK sau khi SQLite commit thành công, WAL + synchronous FULL, không công bố kết quả từ dữ liệu chưa ghi. Duplicate ACK fast path bỏ qua ghi đĩa. Rate limit 15 tin/giây/connection; spam kéo dài sẽ đóng kết nối. Bounded outbound queue (32); coalesce snapshot 16ms theo burst. Không đợi thiết bị chậm gửi xong mới nhận lời giải từ thiết bị khác.
- WebSocket heartbeat và đo RTT; bản vá trạng thái có số thứ tự, mất gói/khác phiên tự xin snapshot đầy đủ. Tự kết nối lại, retry có kiểm soát và giữ nguyên lựa chọn đầu. Khi refresh, session giữ trong sessionStorage; lựa chọn server đã nhận được khôi phục. Nếu gói tin chưa tới server khi mạng đứt rồi quá giờ, không có cách hợp lệ để ghi nhận. Thí sinh thấy trạng thái mất kết nối. Nếu sự cố chung, BTC hủy câu.
- Token ngẫu nhiên, kiểm tra role/room/seat, mỗi ghế một phiên hoạt động, đổi PIN thu hồi phiên cũ. Mật khẩu và PIN không nằm ở mã nguồn frontend. Chỉ BTC được đọc bộ đề/đáp án/PIN/hồ sơ. Participant chỉ nhận câu hiện tại khi mở, không nhận đáp án trước công bố. LED công khai chỉ đọc, không cần khóa riêng; BTC và contestant tách route. Dữ liệu LED được lọc theo màn hình được phép công bố.
- **Giới hạn:** không thể đảm bảo latency Internet bằng LAN test; không dùng timestamp client để bù trễ vì có thể gian lận. Môi trường thực cần wifi/băng thông/thiết bị đồng nhất, không tắt máy chủ hay cho máy ngủ. Không chạy đa tiến trình/multi-replica nếu chưa chuyển sang cơ chế đồng bộ trạng thái phân tán.

## 6. Backup và khôi phục

Chạy `python backup.py` (hoặc `.venv\Scripts\python.exe backup.py` trên Windows) để tạo SQLite backup nhất quán, kể cả trong lúc server hoạt động. Giữ thư mục `data/` riêng tư, sao lưu trước và sau buổi thi. File backup chứa đề, PIN, điểm và session hash. Để khôi phục: tắt server, sao lưu thư mục hiện tại, thay `data/contest.sqlite` bằng bản backup (không trộn WAL/SHM cũ), rồi khởi động lại. Không chép file SQLite đang chạy bằng thao tác copy thông thường. Câu đang mở có thể hết giờ khi server ngừng; BTC cân nhắc hủy câu theo thể lệ.

## 7. Kiểm thử

```bash
python tests/test_engine.py
python tests/test_live.py
node --check public/app.js
node tests/test_render.js
```

Bài test browser tùy chọn: cài `playwright`, `playwright install chromium`, chạy `python tests/test_browser.py`. Test dùng DB tạm, không sửa dữ liệu phòng thật. Báo cáo kiểm thử xem `docs/KIEM_THU.md`.

## 8. Nguồn nhận diện và kế thừa

Các nền, title plate, logo Thành Đoàn và đơn vị phối hợp trích từ artboard **2026, trang 8 và 10** của `vong ban ket.ai`; đã loại bỏ tiêu đề và ngày Lễ phát động, thay bằng nội dung Vòng chung kết. Audio từ các tệp đã có trong ZIP Olympic V19 mà người dùng gửi. Tận dụng kinh nghiệm V19 về phân quyền ghế, phiên câu hỏi, chấm điểm, LED, lịch sử và diễn tập; thay backend Supabase REST cũ bằng WebSocket + SQLite phù hợp 12 thí sinh cùng phòng và thể lệ mới.

## 9. Điều khiển LED — 34 chế độ

BTC chọn tab **LED**, sao chép link phòng không cần đăng nhập. Mở trên máy chiếu riêng; chọn toàn màn hình (F11 hoặc nút toàn màn hình) và bật âm thanh một lần nếu cần. Tab có chế độ tự chuyển theo tiến trình hoặc giữ màn hình thủ công. Lệnh đổi màn không thay đổi điểm hoặc đồng hồ thi. Bảng điểm câu chỉ mở sau reveal; podium/kết quả chỉ mở sau finish.

| Nhóm | Các màn hình |
|---|---|
| Khai mạc | Chào mừng, chương trình, danh sách 12 thí sinh, bảng A, bảng B, bảng C |
| Trắc nghiệm | Thể lệ, cách chấm, ngôi sao, màn thi tự động, giới thiệu phần thi, chờ, đáp án, điểm từng câu |
| Xếp hạng | Tổng sắp, điểm bảng A/B/C, Top 4, thể lệ câu phụ, bấm chuông câu phụ |
| Tranh biện | Thể lệ, thang điểm BGK, bốc thăm, giới thiệu trận, đồng hồ tranh biện, chờ BGK |
| Kết thúc | Kết quả, bục trao giải, cảm ơn |
| Điều phối | Nghỉ giữa giờ có đếm ngược, thông báo tự nhập, sự cố kỹ thuật, màn đen |

Màn xếp hạng là hành động công bố rõ ràng của BTC; không chiếu giữa lúc đang mở câu nếu không cần. Chuẩn bị màn chờ/sự cố/đen để chuyển nhanh khi chương trình tạm dừng. Xác minh nội dung và kích thước màn LED thực tế trong buổi tổng duyệt.

## 10. Chống trễ Wi-Fi

Không công nghệ web nào có thể bảo đảm tuyệt đối 0 ms hoặc không mất gói trên Wi-Fi/Internet. Bản này ưu tiên tối thiểu hóa công việc trên đường nhận đáp án, WebSocket trực tiếp, server giữ trạng thái, không chờ broadcast mới ACK, SQLite commit trước ACK, không ghi lại nếu spam cùng câu, hạn mức gói tin riêng từng client, màn hình chậm không chặn phòng. Client phản hồi lựa chọn ngay tại giao diện, nhưng chỉ hiển thị đã ghi nhận khi server xác nhận, không suy diễn từ đồng hồ phía client.

- Dùng AP/SSID riêng cho 12 thí sinh; BTC và LED ưu tiên Ethernet; hạn chế livestream/tải file lớn trên mạng thi.
- Kiểm tra băng thông và ping thực tại từng ghế, tắt chế độ tiết kiệm pin trên thiết bị nếu gây mất kết nối; không đổi Wi-Fi giữa câu.
- Nếu RTT trên 250 ms hoặc ghế offline, xử lý trước khi mở. Đây là ngưỡng cảnh báo vận hành, không phải cam kết độ trễ hay cơ chế tự bù điểm.
- Có phương án Internet dự phòng và máy BTC dự phòng. Đổi đường truyền có thể mất kết nối tạm thời; hệ thống tự reconnect, nhưng không thể ghi câu trả lời chưa đến server trước deadline.
- Lưu backup trước thi, sau trắc nghiệm và khi kết thúc; ghi lại thời điểm sự cố và dùng quy trình hủy câu dự phòng nếu cần.
