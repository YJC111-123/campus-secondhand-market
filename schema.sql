-- 校园二手交易平台 数据库初始化脚本
-- 使用 SQLite 存储

PRAGMA foreign_keys = ON;

-- 用户表
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,          -- 用户名（登录账号）
    nickname      TEXT    NOT NULL,                 -- 昵称
    password_hash TEXT    NOT NULL,                 -- 密码哈希（werkzeug 加密）
    role          TEXT    NOT NULL DEFAULT 'user',  -- 角色：user / admin
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 商品分类表
CREATE TABLE IF NOT EXISTS categories (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- 商品表
CREATE TABLE IF NOT EXISTS items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,                    -- 标题
    description TEXT    NOT NULL DEFAULT '',         -- 详细描述
    price       REAL    NOT NULL DEFAULT 0,          -- 价格（元）
    category_id INTEGER NOT NULL,                    -- 所属分类
    image       TEXT    NOT NULL DEFAULT '',         -- 图片文件名
    status      TEXT    NOT NULL DEFAULT 'on_sale',  -- 状态：on_sale / sold / off_shelf
    seller_id   INTEGER NOT NULL,                    -- 发布者
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (category_id) REFERENCES categories(id),
    FOREIGN KEY (seller_id)   REFERENCES users(id)
);

-- 收藏表
CREATE TABLE IF NOT EXISTS favorites (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    item_id    INTEGER NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (user_id, item_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (item_id) REFERENCES items(id)
);

-- 初始分类
INSERT OR IGNORE INTO categories (name) VALUES
    ('教材图书'), ('数码电子'), ('生活用品'), ('运动户外'), ('服饰鞋包'), ('其他');

-- 初始管理员账号（用户名 admin / 密码 admin123）由 app.py 中的 init_db() 使用
-- werkzeug.generate_password_hash 动态生成密码哈希后插入。
