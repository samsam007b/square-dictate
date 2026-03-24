"""Generate menubar icons (22x22 template PNGs) + app icon (256x256)."""

import struct
import zlib
import os
import math


def create_png(width, height, pixels):
    def chunk(chunk_type, data):
        c = chunk_type + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    raw = b""
    for y in range(height):
        raw += b"\x00"
        for x in range(width):
            raw += bytes(pixels[y * width + x])

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _d(x1, y1, x2, y2):
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def aa_circle(px, S, cx, cy, r, color):
    for y in range(S):
        for x in range(S):
            d = _d(x + 0.5, y + 0.5, cx, cy)
            if d <= r - 0.7:
                px[y * S + x] = color
            elif d <= r + 0.7:
                a = int(color[3] * max(0, min(1, (r + 0.7 - d) / 1.4)))
                px[y * S + x] = (color[0], color[1], color[2], a)


S = 22
T = (0, 0, 0, 0)
B = (0, 0, 0, 255)
RED = (255, 59, 48, 255)

base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
os.makedirs(base, exist_ok=True)

# --- idle.png: microphone ---
px = [T] * S * S
for y in range(2, 14):
    for x in range(S):
        d = abs(_d(x + 0.5, y + 0.5, 11, 8) - 4)
        if d < 1.2 and 2 <= y <= 13:
            a = int(255 * max(0, min(1, (1.2 - d) / 1.2)))
            if a > px[y * S + x][3]:
                px[y * S + x] = (0, 0, 0, a)
for ang in range(0, 181, 2):
    a = math.radians(ang)
    ax = 11 + 5.5 * math.cos(math.pi - a)
    ay = 13 + 5.5 * math.sin(math.pi - a)
    ix, iy = int(ax), int(ay)
    if 0 <= ix < S and 0 <= iy < S:
        px[iy * S + ix] = B
for y in range(18, 20):
    px[y * S + 11] = B
for x in range(9, 14):
    px[20 * S + x] = B
with open(os.path.join(base, "idle.png"), "wb") as f:
    f.write(create_png(S, S, px))

# --- recording.png ---
px = [T] * S * S
aa_circle(px, S, 11, 11, 8, RED)
with open(os.path.join(base, "recording.png"), "wb") as f:
    f.write(create_png(S, S, px))

# --- transcribing.png ---
px = [T] * S * S
for i, dcx in enumerate([5, 11, 17]):
    aa_circle(px, S, dcx, 11, 2.5, (0, 0, 0, [160, 255, 160][i]))
with open(os.path.join(base, "transcribing.png"), "wb") as f:
    f.write(create_png(S, S, px))

# --- error.png ---
px = [T] * S * S
aa_circle(px, S, 11, 11, 8, RED)
W = (255, 255, 255, 255)
for y in range(6, 13):
    px[y * S + 10] = W; px[y * S + 11] = W
for y in [14, 15]:
    px[y * S + 10] = W; px[y * S + 11] = W
with open(os.path.join(base, "error.png"), "wb") as f:
    f.write(create_png(S, S, px))

# ============ App icon (256x256) ============
A = 256
px = [T] * A * A
bg = (25, 25, 30, 255)
cR = 48
for y in range(A):
    for x in range(A):
        ok = True
        for ccx, ccy in [(cR, cR), (A-1-cR, cR), (cR, A-1-cR), (A-1-cR, A-1-cR)]:
            if (x < cR or x > A-1-cR) and (y < cR or y > A-1-cR):
                if _d(x, y, ccx, ccy) > cR:
                    ok = False; break
        if ok:
            px[y * A + x] = bg

# Accent line
for x in range(A):
    if px[4 * A + x][3] > 0:
        t = x / A
        for dy in range(3):
            if px[(4+dy) * A + x][3] > 0:
                px[(4+dy) * A + x] = (int(80+175*t), int(120*(1-t)+40*t), int(220*(1-t)+80*t), 255)

# Mic capsule
mc, mt, mb, mr = 128, 55, 150, 35
for y in range(A):
    for x in range(A):
        if (_d(x,y,mc,mt+mr)<=mr or _d(x,y,mc,mb-mr)<=mr or
            (mc-mr<=x<=mc+mr and mt+mr<=y<=mb-mr)):
            t = max(0, min(1, (y-mt)/(mb-mt)))
            px[y*A+x] = (int(240-20*t), int(240-20*t), int(255-10*t), 255)

# Grille
for lt in [0.3, 0.5, 0.7]:
    ly = int(mt + (mb-mt)*lt)
    for x in range(mc-mr+8, mc+mr-7):
        if px[ly*A+x][3] > 0:
            c = px[ly*A+x]
            px[ly*A+x] = (max(0,c[0]-50), max(0,c[1]-50), max(0,c[2]-30), 255)

# Arc
ac, ar = mb+5, 48
for y in range(A):
    for x in range(A):
        d = _d(x, y, mc, ac)
        if abs(d-ar) < 3 and y > ac:
            a = int(210 * max(0, 1-abs(d-ar)/3))
            if a > 30:
                px[y*A+x] = (180, 180, 195, a)

# Stand + base
stp = ac + ar
for y in range(stp, min(stp+20, A)):
    for dx in range(-3, 4):
        if 0 <= mc+dx < A:
            px[y*A+mc+dx] = (180, 180, 195, 210)
for x in range(mc-22, mc+23):
    for dy in range(4):
        if stp+20+dy < A:
            px[(stp+20+dy)*A+x] = (180, 180, 195, 210)

with open(os.path.join(base, "app_icon.png"), "wb") as f:
    f.write(create_png(A, A, px))

# 512 upscale
A2 = 512
px2 = [T] * A2 * A2
for y in range(A2):
    for x in range(A2):
        px2[y*A2+x] = px[(y//2)*A+(x//2)]
with open(os.path.join(base, "app_icon_512.png"), "wb") as f:
    f.write(create_png(A2, A2, px2))

print("All icons created in", base)
