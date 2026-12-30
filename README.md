# 校园二手交易平台

面向校内学生的闲置物品买卖平台，B/S 架构，Flask + SQLite + 原生前端。

## 启动方式

```powershell
cd "C:\Users\lenovo\Desktop\secondhand-market (1)\secondhand-market"
py -3 app.py
```

浏览器打开 <http://127.0.0.1:5000>。管理员账号 `admin` / `admin123`。

> 说明：本机 `python` 命令指向微软商店空壳，请使用 `py -3`。

## 功能模块

- 用户注册 / 登录，普通用户与管理员两种角色
- 商品发布、编辑、下架、删除，支持图片上传
- 首页商品列表、关键词搜索、分类筛选、详情查看
- 收藏、留言咨询（现有数据库结构）
- 我的发布 / 我的收藏 / 交易状态管理
- 管理后台：用户管理、商品管理、数据概览
- **AI 智能导购助手**：右下角悬浮入口，可对话找货、按预算推荐、查分类

## AI 助手说明（第 ② 档：查询真实商品数据）

### 工作原理

```
用户消息
   ↓
/api/chat (app.py)
   ↓
ai_assistant.chat()
   ↓
DeepSeek API + 工具定义（function calling）
   ↓  模型决定调用工具
本地查 SQLite（仅只读）
   ↓  结果回灌模型
模型生成中文答复 + 命中的商品列表
   ↓
前端渲染文字气泡 + 可点击的商品卡片
```

### 可用的工具

| 工具 | 作用 |
|------|------|
| `search_products` | 按关键词、分类、价格区间、排序搜索在售商品 |
| `get_categories` | 列出所有分类及各分类在售数量 |
| `get_my_listings` | 登录后查看自己发布的商品 |

### 关键文件

| 文件 | 作用 |
|------|------|
| `ai_config.py` | API Key、模型名、超时与轮数上限（**仅后端读取**，已加入 `.gitignore` 不入库） |
| `ai_config.example.py` | 配置模板：复制为 `ai_config.py` 并填入自己的 Key，或设置环境变量 `DEEPSEEK_API_KEY` |
| `ai_assistant.py` | 工具定义、参数化查库、函数调用循环、错误处理 |
| `app.py` | `/api/chat` 路由（POST JSON `{message}`） |
| `templates/base.html` | 悬浮按钮与聊天面板结构 |
| `static/css/style.css` | 聊天面板样式（文件末尾） |
| `static/js/main.js` | 消息收发、商品卡片渲染、加载/错误状态 |

### 安全设计

- API Key 存于后端 `ai_config.py`，**不会下发到浏览器**；支持用环境变量 `DEEPSEEK_API_KEY` 覆盖。
- 数据库查询全部使用**参数化 SQL**，杜绝注入。
- 工具**只读**，不暴露任何写操作（发布/改价/删除/下单）。
- `MAX_TOOL_ROUNDS = 4` 限制模型工具调用轮数，防止失控。
- 输入长度限制 500 字符，输出商品最多 8 件。
- 网络异常、API 报错、超时均有友好降级提示。

### 接口约定

`POST /api/chat`

请求：
```json
{ "message": "帮我找50元以内的数码产品" }
```

响应：
```json
{
  "reply": "50元以内找到 1 件：罗技无线鼠标 M330，45 元……",
  "products": [
    { "id": 3, "title": "罗技无线鼠标 M330", "price": 45.0,
      "category": "数码电子", "seller": "王同学",
      "image": "demo_3.png", "image_url": "/uploads/demo_3.png" }
  ],
  "error": null
}
```

错误时 `error` 非空，`reply` 为空；空消息返回 400。

### 部署到公开环境前

1. 把 `ai_config.py` 加入 `.gitignore`，改用环境变量注入 Key。
2. 给 `/api/chat` 加登录校验与 IP/用户级限流（如 Flask-Limiter）。
3. 生产环境用 Waitress / Gunicorn 替代 Flask 开发服务器。

## 团队分工与词频统计

- 分工与词频统计文档：[docs/团队分工与词频统计.md](docs/团队分工与词频统计.md)
- 词频统计脚本：[tools/word_freq.py](tools/word_freq.py)（仅标准库，运行 `py -3 tools/word_freq.py` 可复现）

| 成员 | 分工 |
| --- | --- |
| 徐陈行 | 需求分析、系统设计、后端开发（Flask 路由、数据库、权限控制） |
| 应捷超 | 前端页面与样式、AI 智能导购助手、功能测试与文档 |

## 依赖

```
Flask>=3.0
```

AI 助手只用 Python 标准库（`urllib`），无需额外安装 `requests` 或 SDK。
