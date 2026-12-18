"""Browser workflow smoke test. Optional: pip install playwright; playwright install chromium."""
import asyncio, os, tempfile, sys, shutil
from pathlib import Path
from aiohttp import web
from playwright.async_api import async_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
temp=tempfile.TemporaryDirectory();os.environ["CONTEST_DATA"]=temp.name;os.environ["ADMIN_PASSWORD"]="browser-test-2026"
import server
async def main():
    runner=web.AppRunner(server.app_factory());await runner.setup()
    site=web.TCPSite(runner,"127.0.0.1",0);await site.start();port=site._server.sockets[0].getsockname()[1];url=f"http://127.0.0.1:{port}"
    async with async_playwright() as p:
        kwargs={"headless":True,"args":["--no-sandbox","--disable-dev-shm-usage"]}
        executable=shutil.which("chromium")
        if executable:kwargs["executable_path"]=executable
        browser=await p.chromium.launch(**kwargs)
        c=await browser.new_context(viewport={"width":1440,"height":960});admin=await c.new_page();errs=[]
        admin.on("pageerror",lambda e:errs.append(str(e)))
        await admin.goto(url);await admin.get_by_text("Vào trung tâm điều hành").wait_for()
        screenshot_dir=Path(os.environ.get("SCREENSHOTS",temp.name));screenshot_dir.mkdir(parents=True,exist_ok=True)
        await admin.screenshot(path=str(screenshot_dir/"01-home.png"),full_page=True)
        await admin.get_by_text("Vào trung tâm điều hành").click()
        await admin.locator("#password").fill("browser-test-2026");await admin.get_by_role("button",name="Đăng nhập").click()
        await admin.get_by_text("Tạo phòng diễn tập",exact=True).click()
        await admin.get_by_text("Điều khiển phần thi",exact=True).wait_for()
        await admin.screenshot(path=str(screenshot_dir/"02-admin.png"),full_page=True)
        code=next(iter(server.rooms));pin=server.creds[code]["pins"]["01"]
        player_ctx=await browser.new_context(viewport={"width":390,"height":844},is_mobile=True,has_touch=True);player=await player_ctx.new_page();player.on("pageerror",lambda e:errs.append(str(e)))
        await player.goto(url+"/contestant?room="+code);await player.locator("#pin").fill(pin);await player.get_by_role("button",name="Đăng nhập").click()
        await player.get_by_text("Bạn đã vào phòng thi").wait_for()
        led_ctx=await browser.new_context(viewport={"width":1920,"height":1080});led=await led_ctx.new_page();led.on("pageerror",lambda e:errs.append(str(e)))
        await led.goto(url+"/stage?room="+code)
        await led.get_by_text("Vòng chung kết",exact=True).first.wait_for()
        await admin.get_by_role("button",name="Công bố nhóm nội dung · Mở đặt sao").click()
        await player.get_by_role("button",name="★ Đặt Ngôi sao hy vọng").wait_for()
        await player.get_by_role("button",name="★ Đặt Ngôi sao hy vọng").click()
        await player.get_by_text("Đã đặt sao cho câu này").wait_for()
        admin.once("dialog",lambda dialog:dialog.accept())
        await admin.get_by_role("button",name="Mở câu hỏi & bắt đầu 20 giây").click()
        await player.get_by_text("Choose the correct past tense").wait_for()
        await player.screenshot(path=str(screenshot_dir/"03-player.png"),full_page=True)
        await led.get_by_text("Choose the correct past tense").wait_for()
        await led.screenshot(path=str(screenshot_dir/"04-led.png"),full_page=True)
        await player.locator('[data-act="answer:A"]').click()
        await player.get_by_text("Đã ghi nhận đáp án A").wait_for()
        assert await player.locator('[data-act="answer:B"]').is_disabled()
        await player.reload();await player.get_by_text("Đã ghi nhận đáp án A").wait_for()
        await admin.get_by_text("Đã trả lời câu hiện tại").wait_for()
        assert not errs,errs
        print("PASS: desktop home and organizer, mobile contestant, 1920×1080 LED, PIN login, star, first choice, disabled alternatives, refresh recovery, no JS errors.")
        print("Screenshots:",screenshot_dir)
        await browser.close()
    await runner.cleanup()
asyncio.run(main())
