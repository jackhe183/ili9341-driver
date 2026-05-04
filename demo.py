#!/usr/bin/env python3
"""
终极仪表盘 —— 稳定 75fps，无残影，字符测试完整
"""

import time, random
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
from driver import ILI9341

W, H = 240, 320
BG_COLOR = 0x18E3
WHITE = 0xFFFF
YELLOW = 0xFFE0
RED = 0xF800

BALL_COLORS = [0xF800,0x07E0,0x001F,0xFFE0,0xF81F,0x07FF,0xFFFF,0xFD20]

def rgb565_to_tuple(c):
    return ((c>>11&0x1F)<<3, (c>>5&0x3F)<<2, (c&0x1F)<<3)

def image_to_rgb565_bytes(img):
    px = img.load()
    w, h = img.size
    out = bytearray()
    for y in range(h):
        for x in range(w):
            r,g,b = px[x,y]
            c = ((r>>3)<<11) | ((g>>2)<<5) | (b>>3)
            out.append((c>>8)&0xFF)
            out.append(c&0xFF)
    return bytes(out)

def render_text(text, font, bg=BG_COLOR, fg=WHITE):
    img = Image.new('RGB', (W*2, 20), rgb565_to_tuple(bg))
    d = ImageDraw.Draw(img)
    d.text((0,0), text, font=font, fill=rgb565_to_tuple(fg))
    bbox = img.getbbox()
    if not bbox: return b"",0
    crop = img.crop((0,0,bbox[2],20))
    return image_to_rgb565_bytes(crop), bbox[2]

def main():
    lcd = ILI9341()
    lcd.init()
    lcd.fill_screen(BG_COLOR)

    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",16)
    except:
        font = ImageFont.load_default()

    # ---- 滚动文字 ----
    scroll_text = "你好，世界！ Hello, World! 2026"
    raw, text_w = render_text(scroll_text, font)
    double_raw = raw + raw
    scroll_y = 40
    offset = 0

    # ---- 时钟 ----
    clock_chars = {}
    for ch in "0123456789:":
        d, w = render_text(ch, font, fg=YELLOW)
        if d: clock_chars[ch] = (d, w)
    clock_y = H - 55
    last_clock = ""

    # ---- 字符测试 (正确限制宽度) ----
    test_str = "0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz !@#$%^&*()"
    test_data, test_w = render_text(test_str, font, fg=YELLOW)
    # 只画在屏幕宽度内
    lcd.set_window(0, H-20, W-1, H-1)
    lcd._data(test_data[:W*2])  # 截断
    lcd.fill_rect(0, H-22, W-1, H-22, RED)  # 装饰线

    # ---- 弹跳球 ----
    bs = 20
    bx = random.randint(0, W-bs)
    by = random.randint(scroll_y+30, H-60)
    dx, dy = 2, 2
    bcol = random.choice(BALL_COLORS)
    obx, oby = bx, by

    # ---- 性能 ----
    phase = {'scroll':[],'ball':[],'clock':[]}
    start = time.time()
    next_print = start + 2.0
    frames = 0

    print("终极仪表盘 75fps 启动…")
    try:
        while True:
            t0 = time.time()

            # 滚动 (全行覆盖)
            t1 = time.time()
            lcd.fill_rect(0, scroll_y, W-1, scroll_y+19, BG_COLOR)
            byte_off = (offset % text_w) * 2
            chunk = double_raw[byte_off : byte_off + W*2]
            if len(chunk) < W*2:
                chunk += double_raw[:W*2 - len(chunk)]
            lcd.set_window(0, scroll_y, W-1, scroll_y+19)
            lcd._data(chunk)
            offset += 2
            phase['scroll'].append((time.time()-t1)*1000)

            # 球 (增量)
            t2 = time.time()
            if (bx, by) != (obx, oby):
                lcd.fill_rect(obx, oby, obx+bs-1, oby+bs-1, BG_COLOR)
                lcd.fill_rect(bx, by, bx+bs-1, by+bs-1, bcol)
                obx, oby = bx, by
            bx += dx
            by += dy
            if bx <= 0 or bx+bs >= W:
                dx = -dx
                bcol = random.choice(BALL_COLORS)
            if by <= scroll_y+30 or by+bs >= clock_y-5:
                dy = -dy
                bcol = random.choice(BALL_COLORS)
            phase['ball'].append((time.time()-t2)*1000)

            # 时钟
            t3 = time.time()
            now = datetime.now().strftime("%H:%M:%S")
            if now != last_clock:
                last_clock = now
                lcd.fill_rect(40, clock_y, 140, clock_y+20, BG_COLOR)
                cx = 40
                for ch in now:
                    if ch in clock_chars:
                        d, cw = clock_chars[ch]
                        lcd.set_window(cx, clock_y, cx+cw-1, clock_y+19)
                        lcd._data(d)
                        cx += cw + 2
            phase['clock'].append((time.time()-t3)*1000)

            # 帧率控制 75fps
            elapsed = time.time() - t0
            target = 0.0133
            if elapsed < target:
                time.sleep(target - elapsed)

            frames += 1
            if time.time() >= next_print:
                fps = frames / (time.time() - start)
                avg = lambda lst: sum(lst)/len(lst) if lst else 0
                print(f"FPS:{fps:.1f} | scroll:{avg(phase['scroll']):.1f}ms ball:{avg(phase['ball']):.1f}ms clock:{avg(phase['clock']):.1f}ms")
                start = time.time()
                frames = 0
                phase = {k:[] for k in phase}
                next_print = start + 2.0

    except KeyboardInterrupt:
        lcd.fill_screen(0x0000)
        lcd.close()
        print("\n退出。")

if __name__ == "__main__":
    main()
