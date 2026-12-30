# -*- coding: utf-8 -*-
"""AI 智能助手 —— 让大模型能查询平台真实商品数据（第 ② 档）。

工作方式：
    用户消息 -> DeepSeek（带工具定义）-> 若模型请求调用函数 -> 本地查数据库 ->
    把查询结果回灌给模型 -> 模型生成最终答复。

安全要点：
- API Key 只在服务器端读取（来自 ai_config），绝不下发浏览器。
- 所有数据库查询均使用参数化 SQL，杜绝 SQL 注入。
- 工具只提供“读”能力，不暴露任何写操作（发布/删除/改价）。
- 用 MAX_TOOL_ROUNDS 限制工具调用轮数，避免失控循环。
"""

import json
import os
import sqlite3
import urllib.request
import urllib.error

from ai_config import (
    DEEPSEEK_API_KEY, DEEPSEEK_API_URL, DEEPSEEK_MODEL,
    MAX_TOOL_ROUNDS, REQUEST_TIMEOUT,
)

DB_PATH = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'market.db')
PLACEHOLDER = '/static/img/placeholder.svg'

# ---------------------------------------------------------------------------
# 系统提示词
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    '你是校园二手交易平台的智能导购助手“小二”，服务对象是本校学生。'
    '你的职责：帮用户找闲置商品、按预算推荐、介绍平台分类、回答使用问题。\n'
    '规则：\n'
    '1. 涉及商品检索、价格、分类、库存时，必须调用工具查询真实数据，'
    '严禁凭空编造商品名称、价格或数量。\n'
    '2. 用户说“我的发布/我卖的”时调用 get_my_listings；说“有哪些分类”时调用 get_categories；'
    '其他找货需求调用 search_products。\n'
    '3. 工具返回的商品会通过卡片展示给用户，你只需在文字里概括数量与价格区间，'
    '不要逐条罗列完整商品清单。\n'
    '4. 若工具没找到商品，如实说明并建议换个关键词或放宽预算。\n'
    '5. 只做导购与答疑，不替用户执行发布、删除、改价、下单等写操作；'
    '遇到此类请求，说明需要用户自己在页面上操作。\n'
    '6. 回答用简体中文，亲切简洁，控制在 150 字以内；'
    '与平台无关的话题礼貌拒绝并引导回商品问题。\n'
)

# ---------------------------------------------------------------------------
# 工具定义（OpenAI / DeepSeek function-calling 格式）
# ---------------------------------------------------------------------------
TOOLS = [
    {
        'type': 'function',
        'function': {
            'name': 'search_products',
            'description': '搜索平台上正在出售的二手商品。当用户想找某类商品、按预算推荐、按分类浏览、比价时应调用。',
            'parameters': {
                'type': 'object',
                'properties': {
                    'keyword': {'type': 'string', 'description': '商品标题或描述中的关键词，如「鼠标」「教材」「耳机」'},
                    'category': {'type': 'string', 'description': '分类名称，如「数码电子」「教材图书」；不指定则留空'},
                    'min_price': {'type': 'number', 'description': '最低价格（元），不指定则留空'},
                    'max_price': {'type': 'number', 'description': '最高价格（元），不指定则留空'},
                    'sort': {'type': 'string', 'enum': ['newest', 'price_asc', 'price_desc'],
                             'description': '排序：newest 最新、price_asc 价格从低到高、price_desc 价格从高到低'},
                    'limit': {'type': 'integer', 'description': '返回条数，最多 8 条'},
                },
                'required': [],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'get_categories',
            'description': '获取平台所有商品分类及各分类的在售商品数量。当用户问「有哪些分类」「一共有几种商品」时调用。',
            'parameters': {'type': 'object', 'properties': {}, 'required': []},
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'get_my_listings',
            'description': '查看当前登录用户自己发布的商品列表。仅当用户明确说「我发布的」「我的商品」且已登录时调用。',
            'parameters': {'type': 'object', 'properties': {}, 'required': []},
        },
    },
]

# ---------------------------------------------------------------------------
# 工具实现（全部只读，参数化查询）
# ---------------------------------------------------------------------------
def _image_url(filename):
    return '/uploads/' + filename if filename else PLACEHOLDER


def _search_products(args, collected):
    keyword = str(args.get('keyword') or '').strip()[:60]
    category = str(args.get('category') or '').strip()[:30]
    min_price = args.get('min_price')
    max_price = args.get('max_price')
    sort = args.get('sort') or 'newest'
    try:
        limit = max(1, min(8, int(args.get('limit') or 6)))
    except (ValueError, TypeError):
        limit = 6

    where = ["i.status = 'on_sale'"]
    params = []
    if keyword:
        where.append('(i.title LIKE ? OR i.description LIKE ?)')
        like = '%' + keyword + '%'
        params += [like, like]
    if category:
        where.append('c.name = ?')
        params.append(category)
    try:
        if min_price is not None:
            where.append('i.price >= ?')
            params.append(float(min_price))
        if max_price is not None:
            where.append('i.price <= ?')
            params.append(float(max_price))
    except (ValueError, TypeError):
        pass

    order_by = {
        'price_asc': 'i.price ASC',
        'price_desc': 'i.price DESC',
        'newest': 'i.created_at DESC',
    }.get(sort, 'i.created_at DESC')

    sql = (
        'SELECT i.id, i.title, i.price, i.image, c.name AS category_name, '
        'u.nickname AS seller_name '
        'FROM items i JOIN categories c ON i.category_id = c.id '
        'JOIN users u ON i.seller_id = u.id '
        'WHERE ' + ' AND '.join(where) + ' ORDER BY ' + order_by + ' LIMIT ?'
    )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, params + [limit]).fetchall()
    finally:
        conn.close()

    products = [{
        'id': r['id'], 'title': r['title'], 'price': r['price'],
        'category': r['category_name'], 'seller': r['seller_name'],
        'image': r['image'], 'image_url': _image_url(r['image']),
    } for r in rows]
    collected.extend(products)
    return {'ok': True, 'count': len(products), 'products': products,
            'message': '找到 %d 件符合条件的在售商品' % len(products)}


def _get_categories(collected):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            'SELECT c.name, COUNT(i.id) AS n FROM categories c '
            "LEFT JOIN items i ON i.category_id = c.id AND i.status = 'on_sale' "
            'GROUP BY c.id ORDER BY c.id'
        ).fetchall()
    finally:
        conn.close()
    categories = [{'name': r['name'], 'count': r['n']} for r in rows]
    return {'ok': True, 'categories': categories,
            'message': '平台共 %d 个分类' % len(categories)}


def _get_my_listings(user_id, collected):
    if not user_id:
        return {'ok': False, 'message': '用户尚未登录，无法查看“我的发布”'}
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            'SELECT i.id, i.title, i.price, i.image, i.status, c.name AS category_name '
            'FROM items i JOIN categories c ON i.category_id = c.id '
            'WHERE i.seller_id = ? ORDER BY i.created_at DESC LIMIT 8',
            (user_id,),
        ).fetchall()
    finally:
        conn.close()
    products = [{
        'id': r['id'], 'title': r['title'], 'price': r['price'],
        'category': r['category_name'], 'seller': '我',
        'image': r['image'], 'image_url': _image_url(r['image']),
        'status': r['status'],
    } for r in rows]
    collected.extend(products)
    return {'ok': True, 'count': len(products), 'products': products,
            'message': '你共发布了 %d 件商品' % len(products)}


TOOL_DISPATCH = {
    'search_products': lambda args, uid, col: _search_products(args, col),
    'get_categories': lambda args, uid, col: _get_categories(col),
    'get_my_listings': lambda args, uid, col: _get_my_listings(uid, col),
}

# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def _call_api(messages):
    payload = {
        'model': DEEPSEEK_MODEL,
        'messages': messages,
        'tools': TOOLS,
        'tool_choice': 'auto',
        'max_tokens': 600,
        'temperature': 0.7,
    }
    req = urllib.request.Request(
        DEEPSEEK_API_URL,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + DEEPSEEK_API_KEY,
        },
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _dedupe(products, seen_ids):
    out = []
    for p in products:
        if p['id'] in seen_ids:
            continue
        seen_ids.add(p['id'])
        out.append(p)
    return out[:8]


def chat(user_message, user_id=None):
    """与 AI 对话。返回 {'reply': str, 'products': list, 'error': str|None}。"""
    messages = [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user', 'content': user_message},
    ]
    collected = []
    seen_ids = set()

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            data = _call_api(messages)
        except urllib.error.HTTPError as e:
            detail = e.read().decode('utf-8', 'ignore')
            return {'reply': '', 'products': [],
                    'error': 'AI 服务暂时不可用（%d），请稍后重试。%s'
                             % (e.code, detail[:120])}
        except Exception as e:
            return {'reply': '', 'products': [],
                    'error': '连接 AI 服务失败：%s，请检查网络后重试。' % type(e).__name__}

        choice = (data.get('choices') or [{}])[0]
        msg = choice.get('message') or {}
        messages.append(msg)

        tool_calls = msg.get('tool_calls') or []
        if not tool_calls:
            reply = (msg.get('content') or '').strip()
            if not reply:
                reply = '抱歉，我暂时无法回答，请换个说法试试。'
            return {'reply': reply, 'products': _dedupe(collected, seen_ids), 'error': None}

        for tool_call in tool_calls:
            func = tool_call.get('function') or {}
            name = func.get('name')
            try:
                args = json.loads(func.get('arguments') or '{}')
            except (ValueError, TypeError):
                args = {}
            handler = TOOL_DISPATCH.get(name)
            if handler:
                try:
                    result = handler(args, user_id, collected)
                except Exception as e:
                    result = {'ok': False, 'message': '查询出错：%s' % type(e).__name__}
            else:
                result = {'ok': False, 'message': '未知工具'}
            messages.append({
                'role': 'tool',
                'tool_call_id': tool_call.get('id'),
                'content': json.dumps(result, ensure_ascii=False),
            })

    return {
        'reply': '抱歉，这次查询耗时较长，请简化问题再试一次。',
        'products': _dedupe(collected, seen_ids),
        'error': None,
    }
