# -*- coding: utf-8 -*-
"""项目源码词频统计（仅标准库，可重复运行）。

统计对象：仓库内后端 Python 源码、Jinja2 模板标签、CSS 属性、JavaScript 标识符。
用法：
    py -3 tools/word_freq.py            # 输出 Markdown 表格
    py -3 tools/word_freq.py --top 20   # 每种语言取前 20
    py -3 tools/word_freq.py --json     # 输出 JSON
"""

import argparse
import io
import json
import os
import re
import sys
import tokenize
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 按成员分工划分统计范围（与 docs/团队分工与词频统计.md 一致）
GROUPS = {
    # 徐陈行：后端（第一次提交 df98aad）
    "徐陈行（后端）": [
        "app.py",
        "schema.sql",
        "seed_demo.py",
        "requirements.txt",
    ],
    # 应捷超：前端改版与 AI 助手（第二、三次提交 7d2c487、3195fdc）
    "应捷超（前端 + AI 助手）": [
        "ai_assistant.py",
        "ai_config.example.py",
        "templates/_macros.html",
        "templates/admin.html",
        "templates/base.html",
        "templates/detail.html",
        "templates/error.html",
        "templates/favorites.html",
        "templates/index.html",
        "templates/login.html",
        "templates/my_items.html",
        "templates/publish.html",
        "templates/register.html",
        "static/css/style.css",
        "static/js/main.js",
    ],
}


def rel(path):
    return path.replace("\\", "/")


def py_words(path):
    """Python：统计 NAME 记号（关键字 + 标识符），转小写。"""
    counter = Counter()
    with open(path, "rb") as f:
        for tok in tokenize.tokenize(f.readline):
            if tok.type == tokenize.NAME:
                w = tok.string.lower()
                if len(w) >= 2:
                    counter[w] += 1
    return counter


def html_words(path):
    """Jinja2 模板：统计 HTML 标签名与 Jinja 块关键字。"""
    counter = Counter()
    with io.open(path, encoding="utf-8") as f:
        text = f.read()
    for m in re.finditer(r"<\s*([a-zA-Z][\w-]*)", text):
        w = m.group(1).lower()
        if len(w) >= 2:
            counter[w] += 1
    for m in re.finditer(r"\{%-?\s*([a-zA-Z_]+)", text):
        counter["{% " + m.group(1).lower() + " %}"] += 1
    return counter


def css_words(path):
    """CSS：统计声明块中的属性名。"""
    counter = Counter()
    with io.open(path, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for block in re.finditer(r"\{([^{}]*)\}", text):
        for m in re.finditer(r"([-a-zA-Z]+)\s*:", block.group(1)):
            w = m.group(1).lower()
            if len(w) >= 2:
                counter[w] += 1
    return counter


def js_words(path):
    """JavaScript：按标识符切分统计（含关键字），转小写。"""
    counter = Counter()
    with io.open(path, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"(?m)//.*$", " ", text)
    for m in re.finditer(r"[A-Za-z_$][\w$]*", text):
        w = m.group(0).lower()
        if len(w) >= 2:
            counter[w] += 1
    return counter


def analyze(top):
    lang_counter = {"Python": Counter(), "HTML/Jinja2 模板": Counter(), "CSS": Counter(), "JavaScript": Counter()}
    group_counter = {g: Counter() for g in GROUPS}
    group_files = {g: 0 for g in GROUPS}
    group_lines = {g: 0 for g in GROUPS}

    for group, files in GROUPS.items():
        for relpath in files:
            path = os.path.join(ROOT, relpath)
            if not os.path.isfile(path):
                continue
            group_files[group] += 1
            with io.open(path, encoding="utf-8", errors="ignore") as f:
                group_lines[group] += sum(1 for _ in f)
            ext = os.path.splitext(relpath)[1].lower()
            if ext == ".py":
                c = py_words(path)
                lang = "Python"
            elif ext in (".html", ".htm"):
                c = html_words(path)
                lang = "HTML/Jinja2 模板"
            elif ext == ".css":
                c = css_words(path)
                lang = "CSS"
            elif ext == ".js":
                c = js_words(path)
                lang = "JavaScript"
            else:
                continue
            lang_counter[lang].update(c)
            group_counter[group].update(c)

    return {
        "lang_top": {k: [[w, n] for w, n in v.most_common(top)] for k, v in lang_counter.items()},
        "lang_total": {k: sum(v.values()) for k, v in lang_counter.items()},
        "group_top": {g: [[w, n] for w, n in c.most_common(10)] for g, c in group_counter.items()},
        "group_total": {g: sum(c.values()) for g, c in group_counter.items()},
        "group_files": group_files,
        "group_lines": group_lines,
    }


def pt_rows(pairs):
    return ["| 排名 | 词/记号 | 频次 |", "| --- | --- | --- |"] + [
        "| {} | `{}` | {} |".format(i + 1, w, n) for i, (w, n) in enumerate(pairs)
    ]


def to_markdown(data):
    out = []
    for lang in ("Python", "HTML/Jinja2 模板", "CSS", "JavaScript"):
        out.append("### {}（共 {} 个记号，前 {}）".format(lang, data["lang_total"][lang], len(data["lang_top"][lang])))
        out.append("")
        out.extend(pt_rows(data["lang_top"][lang]))
        out.append("")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description="项目源码词频统计")
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = analyze(args.top)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(to_markdown(data))


if __name__ == "__main__":
    sys.exit(main())
