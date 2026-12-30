# -*- coding: utf-8 -*-
"""AI 助手配置示例：复制为 ai_config.py 后填入自己的 Key，或用环境变量注入。"""

import os

DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY', '')
DEEPSEEK_API_URL = os.environ.get('DEEPSEEK_API_URL') or 'https://api.deepseek.com/chat/completions'
DEEPSEEK_MODEL = os.environ.get('DEEPSEEK_MODEL') or 'deepseek-chat'

MAX_TOOL_ROUNDS = 4
REQUEST_TIMEOUT = 30
