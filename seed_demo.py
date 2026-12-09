# -*- coding: utf-8 -*-
"""
生成课堂演示用的示例数据（可选）。
运行：python seed_demo.py
作用：创建若干示例用户与商品，并生成带文字的渐变占位图，便于展示首页列表效果。
"""

import os
import sqlite3
from werkzeug.security import generate_password_hash
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB = os.path.join(BASE_DIR, 'market.db')
UPLOAD = os.path.join(BASE_DIR, 'uploads')
FONT = '/usr/share/fonts/opentype/noto-cjk-otf/NotoSansCJKsc-Bold.otf'

# 商品名 -> 渐变配色 (顶部色, 底部色)
DEMO_ITEMS = [
    ('高等数学（第七版）上册 · 九成新', 1, 22.0, '刚上完高数课，笔记清晰，几乎全新', '4f6ef2', '6d5df2'),
    ('《数据结构（C语言版）》教材', 1, 18.5, '计算机专业核心教材，无划痕', '2f9e74', '1c7ed6'),
    ('罗技无线鼠标 M330', 2, 45.0, '静音微动，用了不到半年，包装齐全', 'f08c00', 'ffd43b'),
    ('蓝牙耳机（半入耳式）', 2, 68.0, '续航给力，音质不错，送充电盒', 'e5484d', 'ff8787'),
    ('护眼台灯（三档调光）', 3, 35.0, '宿舍必备，护眼无频闪', 'f0a020', 'ffc078'),
    ('宿舍小风扇（USB充电）', 3, 19.9, '夏天神器，两档风速，可夹可立', '12b886', '63e6be'),
    ('尤尼克斯羽毛球拍', 4, 120.0, '碳素拍，送拍套和手胶', '7950f2', 'a78bfa'),
    ('加厚瑜伽垫（防滑）', 4, 30.0, '紫色加厚款，附背带', 'e64980', 'faa2c1'),
    ('秋冬加绒卫衣（L码）', 5, 59.0, '全新未拆吊牌，尺码不合转让', '4263eb', '74c0fc'),
    ('考研英语历年真题（全套）', 6, 25.0, '2024 版全套，附解析', '0ca678', '38d9a9'),
]

USERS = [
    ('zhangsan', '张同学'),
    ('lisi', '李同学'),
    ('wangwu', '王同学'),
]


def make_placeholder(title, c1, c2, filename):
    w, h = 600, 400
    img = Image.new('RGB', (w, h))
    # 垂直渐变
    for y in range(h):
        t = y / h
        r = int(int(c1[0:2], 16) * (1 - t) + int(c2[0:2], 16) * t)
        g = int(int(c1[2:4], 16) * (1 - t) + int(c2[2:4], 16) * t)
        b = int(int(c1[4:6], 16) * (1 - t) + int(c2[4:6], 16) * t)
        ImageDraw.Draw(img).line([(0, y), (w, y)], fill=(r, g, b))

    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, 34)
    # 文字换行
    lines = []
    cur = ''
    for ch in title:
        if font.getlength(cur + ch) > w - 80:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    lines.append(cur)
    total_h = len(lines) * 48
    y = (h - total_h) / 2
    for line in lines:
        lw = font.getlength(line)
        draw.text(((w - lw) / 2, y), line, font=font, fill='white')
        y += 48
    img.save(os.path.join(UPLOAD, filename), 'PNG')


def main():
    os.makedirs(UPLOAD, exist_ok=True)
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # 示例用户
    user_ids = {}
    for username, nickname in USERS:
        cur.execute("SELECT id FROM users WHERE username=?", (username,))
        row = cur.fetchone()
        if row:
            user_ids[username] = row[0]
        else:
            cur.execute(
                "INSERT INTO users (username, nickname, password_hash, role) "
                "VALUES (?, ?, ?, 'user')",
                (username, nickname, generate_password_hash('123456')),
            )
            user_ids[username] = cur.lastrowid

    sellers = list(user_ids.values())

    # 示例商品
    for idx, (title, cat, price, desc, c1, c2) in enumerate(DEMO_ITEMS):
        filename = f'demo_{idx + 1}.png'
        make_placeholder(title, c1, c2, filename)
        cur.execute(
            "INSERT INTO items (title, description, price, category_id, image, "
            "status, seller_id) VALUES (?, ?, ?, ?, ?, 'on_sale', ?)",
            (title, desc, price, cat, filename, sellers[idx % len(sellers)]),
        )

    conn.commit()
    conn.close()
    print('示例数据生成完成，示例用户密码均为 123456')


if __name__ == '__main__':
    main()
