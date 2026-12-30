# -*- coding: utf-8 -*-
"""
校园二手交易平台 —— B/S 体系软件设计课程实验（实验三：Web 综合实验）
技术栈：Flask + SQLite + Jinja2 + 原生 HTML/CSS/JS

运行方式：
    python app.py
默认访问 http://127.0.0.1:5000
"""

import os
import sqlite3
from functools import wraps
from datetime import datetime

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, g, send_from_directory, abort, jsonify)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, 'market.db')
UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 上传图片限制 5MB

app = Flask(__name__)
app.config['SECRET_KEY'] = 'su-da-bs-course-experiment-3'
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH
app.config['UPLOAD_FOLDER'] = UPLOAD_DIR
os.makedirs(UPLOAD_DIR, exist_ok=True)


# --------------------------------------------------------------------------
# 数据库连接
# --------------------------------------------------------------------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    """初始化数据库：执行 schema.sql 并创建默认管理员账号。"""
    with sqlite3.connect(DATABASE) as conn:
        with open(os.path.join(BASE_DIR, 'schema.sql'), encoding='utf-8') as f:
            conn.executescript(f.read())
        # 创建默认管理员（若不存在）
        cur = conn.execute("SELECT id FROM users WHERE username = 'admin'")
        if cur.fetchone() is None:
            conn.execute(
                "INSERT INTO users (username, nickname, password_hash, role) "
                "VALUES (?, ?, ?, 'admin')",
                ('admin', '管理员', generate_password_hash('admin123')),
            )
        conn.commit()


def query_db(query, args=(), one=False):
    cur = get_db().execute(query, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute_db(query, args=()):
    db = get_db()
    cur = db.execute(query, args)
    db.commit()
    cur.close()


# --------------------------------------------------------------------------
# 鉴权辅助
# --------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login', next=request.path))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login', next=request.path))
        if session.get('role') != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_globals():
    """向所有模板注入当前用户和分类列表。"""
    categories = query_db('SELECT * FROM categories ORDER BY id')
    user = None
    if 'user_id' in session:
        user = query_db('SELECT * FROM users WHERE id = ?',
                        [session['user_id']], one=True)
    return dict(categories=categories, current_user=user)


# --------------------------------------------------------------------------
# 认证
# --------------------------------------------------------------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        nickname = request.form.get('nickname', '').strip()
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')

        if not username or not nickname or not password:
            flash('请完整填写注册信息', 'warning')
        elif password != password2:
            flash('两次输入的密码不一致', 'warning')
        elif len(username) < 3 or len(password) < 6:
            flash('用户名至少 3 位，密码至少 6 位', 'warning')
        elif query_db('SELECT id FROM users WHERE username = ?',
                      [username], one=True):
            flash('该用户名已被注册', 'warning')
        else:
            execute_db(
                'INSERT INTO users (username, nickname, password_hash, role) '
                'VALUES (?, ?, ?, ?)',
                (username, nickname, generate_password_hash(password), 'user'),
            )
            flash('注册成功，请登录', 'success')
            return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = query_db('SELECT * FROM users WHERE username = ?',
                        [username], one=True)
        if user and check_password_hash(user['password_hash'], password):
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('登录成功', 'success')
            nxt = request.form.get('next') or url_for('index')
            return redirect(nxt)
        flash('用户名或密码错误', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('已退出登录', 'info')
    return redirect(url_for('index'))


# --------------------------------------------------------------------------
# 首页 / 商品浏览 / 搜索 / 分类
# --------------------------------------------------------------------------
@app.route('/')
def index():
    page = request.args.get('page', 1, type=int)
    keyword = request.args.get('q', '').strip()
    category_id = request.args.get('category', 0, type=int)
    per_page = 12

    where, args = ["status = 'on_sale'"], []
    if keyword:
        where.append('(title LIKE ? OR description LIKE ?)')
        args += [f'%{keyword}%', f'%{keyword}%']
    if category_id:
        where.append('category_id = ?')
        args.append(category_id)

    where_sql = ' AND '.join(where)
    total = query_db(f'SELECT COUNT(*) AS c FROM items WHERE {where_sql}',
                     args, one=True)['c']
    items = query_db(
        f'''SELECT i.*, u.nickname AS seller_name, c.name AS category_name
            FROM items i
            JOIN users u ON i.seller_id = u.id
            JOIN categories c ON i.category_id = c.id
            WHERE {where_sql}
            ORDER BY i.created_at DESC
            LIMIT ? OFFSET ?''',
        args + [per_page, (page - 1) * per_page],
    )
    total_pages = max(1, (total + per_page - 1) // per_page)
    return render_template('index.html', items=items, page=page,
                           total_pages=total_pages, total=total,
                           keyword=keyword, category_id=category_id)


# --------------------------------------------------------------------------
# 商品详情 / 发布 / 编辑 / 下架
# --------------------------------------------------------------------------
@app.route('/item/<int:item_id>')
def item_detail(item_id):
    item = query_db(
        '''SELECT i.*, u.nickname AS seller_name, u.id AS seller_id,
                  c.name AS category_name
           FROM items i
           JOIN users u ON i.seller_id = u.id
           JOIN categories c ON i.category_id = c.id
           WHERE i.id = ?''', [item_id], one=True)
    if item is None:
        abort(404)
    favorited = False
    if 'user_id' in session:
        fav = query_db('SELECT id FROM favorites WHERE user_id = ? AND item_id = ?',
                       [session['user_id'], item_id], one=True)
        favorited = fav is not None
    return render_template('detail.html', item=item, favorited=favorited)


def save_image(file):
    if not file or file.filename == '':
        return ''
    ext = file.filename.rsplit('.', 1)[-1].lower()
    if ext not in ALLOWED_EXT:
        flash('图片格式不支持，请上传 png/jpg/jpeg/gif/webp', 'warning')
        return None
    filename = f"{int(datetime.now().timestamp()*1000)}_{secure_filename(file.filename)}"
    file.save(os.path.join(UPLOAD_DIR, filename))
    return filename


@app.route('/publish', methods=['GET', 'POST'])
@login_required
def publish():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        price = request.form.get('price', type=float)
        category_id = request.form.get('category_id', type=int)

        if not title or price is None or price < 0 or not category_id:
            flash('请完整填写商品信息（标题、价格、分类）', 'warning')
        else:
            image = save_image(request.files.get('image'))
            if image is None:
                return render_template('publish.html')
            execute_db(
                'INSERT INTO items (title, description, price, category_id, '
                'image, status, seller_id) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (title, description, price, category_id, image,
                 'on_sale', session['user_id']),
            )
            flash('发布成功', 'success')
            return redirect(url_for('my_items'))
    return render_template('publish.html')


@app.route('/item/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_item(item_id):
    item = query_db('SELECT * FROM items WHERE id = ?', [item_id], one=True)
    if item is None:
        abort(404)
    if item['seller_id'] != session['user_id'] and session.get('role') != 'admin':
        abort(403)

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        price = request.form.get('price', type=float)
        category_id = request.form.get('category_id', type=int)
        if not title or price is None or price < 0 or not category_id:
            flash('请完整填写商品信息', 'warning')
        else:
            image = item['image']
            new_image = save_image(request.files.get('image'))
            if new_image is None:
                return render_template('publish.html', item=item)
            if new_image:
                image = new_image
            execute_db(
                'UPDATE items SET title=?, description=?, price=?, '
                'category_id=?, image=? WHERE id=?',
                (title, description, price, category_id, image, item_id),
            )
            flash('修改成功', 'success')
            return redirect(url_for('item_detail', item_id=item_id))
    return render_template('publish.html', item=item)


@app.route('/item/<int:item_id>/status/<status>', methods=['POST'])
@login_required
def change_status(item_id, status):
    if status not in ('on_sale', 'sold', 'off_shelf'):
        abort(400)
    item = query_db('SELECT * FROM items WHERE id = ?', [item_id], one=True)
    if item is None:
        abort(404)
    if item['seller_id'] != session['user_id'] and session.get('role') != 'admin':
        abort(403)
    execute_db('UPDATE items SET status=? WHERE id=?', (status, item_id))
    flash('状态已更新', 'success')
    return redirect(request.referrer or url_for('index'))


@app.route('/item/<int:item_id>/delete', methods=['POST'])
@login_required
def delete_item(item_id):
    item = query_db('SELECT * FROM items WHERE id = ?', [item_id], one=True)
    if item is None:
        abort(404)
    if item['seller_id'] != session['user_id'] and session.get('role') != 'admin':
        abort(403)
    execute_db('DELETE FROM favorites WHERE item_id = ?', (item_id,))
    execute_db('DELETE FROM items WHERE id = ?', (item_id,))
    flash('商品已删除', 'success')
    return redirect(url_for('my_items'))


# --------------------------------------------------------------------------
# 收藏
# --------------------------------------------------------------------------
@app.route('/item/<int:item_id>/favorite', methods=['POST'])
@login_required
def toggle_favorite(item_id):
    exists = query_db('SELECT id FROM favorites WHERE user_id=? AND item_id=?',
                      [session['user_id'], item_id], one=True)
    if exists:
        execute_db('DELETE FROM favorites WHERE user_id=? AND item_id=?',
                   (session['user_id'], item_id))
        flash('已取消收藏', 'info')
    else:
        execute_db('INSERT INTO favorites (user_id, item_id) VALUES (?, ?)',
                   (session['user_id'], item_id))
        flash('收藏成功', 'success')
    return redirect(request.referrer or url_for('index'))


@app.route('/my/favorites')
@login_required
def my_favorites():
    items = query_db(
        '''SELECT i.*, u.nickname AS seller_name, c.name AS category_name
           FROM favorites f
           JOIN items i ON f.item_id = i.id
           JOIN users u ON i.seller_id = u.id
           JOIN categories c ON i.category_id = c.id
           WHERE f.user_id = ? ORDER BY f.created_at DESC''',
        [session['user_id']],
    )
    return render_template('favorites.html', items=items)


# --------------------------------------------------------------------------
# 我的发布
# --------------------------------------------------------------------------
@app.route('/my/items')
@login_required
def my_items():
    items = query_db(
        '''SELECT i.*, c.name AS category_name
           FROM items i JOIN categories c ON i.category_id = c.id
           WHERE i.seller_id = ? ORDER BY i.created_at DESC''',
        [session['user_id']],
    )
    return render_template('my_items.html', items=items)


# --------------------------------------------------------------------------
# 管理员后台
# --------------------------------------------------------------------------
@app.route('/admin')
@admin_required
def admin_index():
    stats = {
        'users': query_db('SELECT COUNT(*) c FROM users', one=True)['c'],
        'items': query_db('SELECT COUNT(*) c FROM items', one=True)['c'],
        'on_sale': query_db("SELECT COUNT(*) c FROM items WHERE status='on_sale'", one=True)['c'],
        'favorites': query_db('SELECT COUNT(*) c FROM favorites', one=True)['c'],
    }
    users = query_db('SELECT * FROM users ORDER BY id')
    items = query_db(
        '''SELECT i.*, u.nickname AS seller_name, c.name AS category_name
           FROM items i JOIN users u ON i.seller_id = u.id
           JOIN categories c ON i.category_id = c.id
           ORDER BY i.created_at DESC''')
    return render_template('admin.html', stats=stats, users=users, items=items)


@app.route('/admin/user/<int:user_id>/delete', methods=['POST'])
@admin_required
def admin_delete_user(user_id):
    if user_id == session['user_id']:
        flash('不能删除当前登录的管理员账号', 'warning')
        return redirect(url_for('admin_index'))
    execute_db('DELETE FROM favorites WHERE user_id = ?', (user_id,))
    execute_db('DELETE FROM items WHERE seller_id = ?', (user_id,))
    execute_db('DELETE FROM users WHERE id = ?', (user_id,))
    flash('用户及其数据已删除', 'success')
    return redirect(url_for('admin_index'))


# --------------------------------------------------------------------------
# 图片访问
# --------------------------------------------------------------------------
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


# --------------------------------------------------------------------------
# AI 智能导购助手（第 ② 档：能查询平台真实商品数据）
# --------------------------------------------------------------------------
@app.route('/api/chat', methods=['POST'])
def api_chat():
    """AJAX 聊天接口：接收用户消息，返回 AI 答复与命中的商品卡片。"""
    data = request.get_json(silent=True) or {}
    message = (data.get('message') or '').strip()[:500]
    if not message:
        return jsonify({'reply': '请输入你的问题～', 'products': [], 'error': None}), 400

    try:
        from ai_assistant import chat as ai_chat
        result = ai_chat(message, user_id=session.get('user_id'))
    except Exception as e:
        return jsonify({'reply': '', 'products': [],
                        'error': '助手初始化失败：%s' % type(e).__name__}), 500
    return jsonify(result)


@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403, msg='没有权限访问该页面'), 403


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, msg='页面不存在'), 404


if __name__ == '__main__':
    if not os.path.exists(DATABASE):
        init_db()
        print('数据库已初始化，默认管理员账号：admin / admin123')
    app.run(debug=True, host='0.0.0.0', port=5000)
