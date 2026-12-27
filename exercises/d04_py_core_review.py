# D04 Python 核心语法复习自测（10 题）
#
# 用法：把每个函数里的 TODO 补完，然后运行
#   & "E:\anaconda\envs\ai-app\python.exe" exercises/d04_py_core_review.py
# 每道题会单独打印 PASS / FAIL，方便定位，不用一次全对才往下走。
#
# 注意：这些题全部来自 RAG 项目里真实会写到的句式，以及之前踩过的坑。
# 关键字、引号、括号一律手打，别从聊天记录复制（&#8203; 零宽空格坑）。

import json

# ------------------------------------------------------------------
# 1. 切片：不用 strip()，用切片去掉字符串首尾空格
#    提示：空串时 s[0] 会 IndexError，用 s[:1] / s[-1:] 才安全。
# ------------------------------------------------------------------
def trim(s):
    # TODO
    while s[:1] == ' ':
        s = s[1:]
    while s[-1:] == ' ':
        s = s[:-1]
    return s



# ------------------------------------------------------------------
# 2. 滑动窗口切分（Step 1 预热）
#    size=窗口长度，overlap=相邻两块的重叠字数，step = size - overlap
#    - range(0, len(text), step) 逐块切
#    - 最后一块若少于 overlap 字，直接 pop()（内容已被上一块覆盖）
#    返回切好的字符串列表。
# ------------------------------------------------------------------
def split_text(text, size=150, overlap=30):
    # TODO
    if not text:
        return []
    if overlap < 0 or size <= overlap:
        raise ValueError("size 必须大于 overlap,且overlap不能为负")

    result = []
    step = size - overlap

    for start in range(0, len(text), step):
        piece = text[start:start + size]
        result.append(piece)

    if len(result) > 1 and len(result[-1]) < overlap:
        result.pop()

    return result
    


# ------------------------------------------------------------------
# 3. 阈值过滤（Step 3 粗筛写法）
#    candidates 是 dict 列表，每项形如 {"distance": 0.67, "text": "..."}
#    distance 越大越像。返回 distance >= min_score 的项，保持原顺序。
#    注意：是「先取 Top10，再在 Python 里过滤」，不是交给 Milvus。
# ------------------------------------------------------------------
def filter_by_score(candidates, min_score):
    # TODO
    result = []
    for item in candidates:
        if item["distance"] >= min_score:
            result.append(item)

    return result


# ------------------------------------------------------------------
# 4. 列表生成式（Step 4 精排写法）
#    把 query 和每个候选的 text 拼成 (query, text) 对的列表。
#    要求一行写完，不要用 for 循环 + append。
# ------------------------------------------------------------------
def make_pairs(query, candidates):
    # TODO
    return [(query,item["text"]) for item in candidates]


# ------------------------------------------------------------------
# 5. set 判重 + list 保序
#    返回去重后的列表，顺序按第一次出现的先后顺序保留。
#    提示：set 能判重但无序；list 保序但不能快速判重，两者配合。
# ------------------------------------------------------------------
def unique_keep_order(items):
    # TODO
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


# ------------------------------------------------------------------
# 6. 排序 + lambda（Step 4 精排取 TopN）
#    items 是 dict 列表，每项有 "score"。按 score 降序排，取前 top_n 项。
#    不要改动传入的原列表（先复制一份再排）。
# ------------------------------------------------------------------
def top_n_by_score(items, top_n):
    # TODO
    return sorted(items, key = lambda x: x["score"], reverse=True)[:top_n]

'''
def top_n_by_score(items, top_n):
    # 1. 按 score 降序排，返回新列表，不改原 items
    ordered = sorted(items, key=lambda x: x["score"], reverse=True)

    # 2. 取前 top_n
    return ordered[:top_n]
'''

# ------------------------------------------------------------------
# 7. global + 模块级懒加载缓存（Step 4/5 单例写法）
#    模拟大模型加载：第一次调用 load_model() 才「加载」，之后直接返回缓存，
#    加载次数统计在全局变量 _load_count 里。
#    要求：连续调用 3 次后 _load_count 仍然是 1。
# ------------------------------------------------------------------
_model = None
_load_count = 0


def load_model():
    global _model, _load_count
    # TODO
    if _model == None:
        _model = object() 
        _load_count += 1
    return _model


# ------------------------------------------------------------------
# 8. 类与 self
#    实现 Counter 类：
#    - __init__ 里用实例属性 self.value 初始化为 0
#    - inc() 让 self.value 加 1
#    - get() 返回 self.value
#    注意：别写成 self.value += 1 时误改了类属性，也别覆盖内置名。
# ------------------------------------------------------------------
class Counter:
    def __init__(self):
        # TODO
        self.value = 0

    def inc(self):
        # TODO
        self.value += 1

    def get(self):
        # TODO
        return self.value

# ------------------------------------------------------------------
# 9. 文件 IO + JSON（Step 1 / Step 5 落盘写法）
#    save_json(path, data) 用 with open 写 UTF-8 文件，中文可读、缩进 2 格
#    load_json(path) 用 with open 读回 Python 对象
#    提示：json.dump 直接写文件，json.dumps 返回字符串。
# ------------------------------------------------------------------
def save_json(path, data):
    # TODO
    with open(path, 'w', encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent = 2)
    


def load_json(path):
    # TODO
    with open(path, 'r', encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------
# 10. try / except（异常兜底）
#     把字符串安全转成整数，转不了返回 None，不要抛异常出去。
#     提示：except ValueError as e: ...
# ------------------------------------------------------------------
def safe_int(s):
    # TODO
    try:
        return int(s)
    except ValueError as e:
        return None


# ==================================================================
# 自测区：逐题打印 PASS / FAIL，不用改这里
# ==================================================================
def run_checks():
    import json
    from pathlib import Path
    import tempfile

    checks = []

    def check(name, fn):
        try:
            fn()
            checks.append((name, True, ""))
        except Exception as e:
            checks.append((name, False, f"{type(e).__name__}: {e}"))

    def t1():
        assert trim('hello  ') == 'hello'
        assert trim('  hello') == 'hello'
        assert trim('  hello  ') == 'hello'
        assert trim('') == ''
        assert trim('   ') == ''

    def t2():
        s = '0123456789' * 30      # 300 字符
        cs = split_text(s, size=150, overlap=30)
        assert len(cs) == 3 and [len(c) for c in cs] == [150, 150, 60], cs
        assert cs[0][-30:] == cs[1][:30], '重叠没发生'
        short = split_text('abcdefghij', size=6, overlap=3)
        assert short == ['abcdef', 'defghi', 'ghij'], short

    def t3():
        c = [{'distance': 0.67, 'text': 'a'},
             {'distance': 0.42, 'text': 'b'},
             {'distance': 0.90, 'text': 'c'}]
        got = filter_by_score(c, 0.43)
        assert [x['text'] for x in got] == ['a', 'c'], got
        assert filter_by_score(c, 0.99) == []

    def t4():
        c = [{'text': '甲'}, {'text': '乙'}]
        assert make_pairs('问题', c) == [('问题', '甲'), ('问题', '乙')]

    def t5():
        assert unique_keep_order([3, 1, 3, 2, 1, 4]) == [3, 1, 2, 4]

    def t6():
        orig = [{'score': 1}, {'score': 9}, {'score': 5}]
        got = top_n_by_score(orig, 2)
        assert [x['score'] for x in got] == [9, 5], got
        assert [x['score'] for x in orig] == [1, 9, 5], '原列表被改动了'

    def t7():
        global _model, _load_count
        _model = None
        _load_count = 0
        a, b, c = load_model(), load_model(), load_model()
        assert a is b is c, '返回的不是同一个对象'
        assert _load_count == 1, f'加载了 {_load_count} 次，应只加载 1 次'

    def t8():
        c = Counter()
        c.inc()
        c.inc()
        assert c.get() == 2
        c2 = Counter()
        assert c2.get() == 0, '两个实例的属性串了'

    def t9():
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'out.json'
            data = [{'text': '中文测试', 'chars': 4}]
            save_json(p, data)
            raw = p.read_text(encoding='utf-8')
            assert '中文测试' in raw, '中文被转义成了 \\uXXXX'
            assert load_json(p) == data

    def t10():
        assert safe_int('42') == 42
        assert safe_int('-7') == -7
        assert safe_int('abc') is None
        assert safe_int('') is None

    for name, fn in [
        ('1. 切片 trim', t1),
        ('2. 滑动窗口 split_text', t2),
        ('3. 阈值过滤 filter_by_score', t3),
        ('4. 列表生成式 make_pairs', t4),
        ('5. 去重保序 unique_keep_order', t5),
        ('6. 排序 top_n_by_score', t6),
        ('7. 懒加载缓存 load_model', t7),
        ('8. 类 Counter', t8),
        ('9. JSON 读写', t9),
        ('10. 异常兜底 safe_int', t10),
    ]:
        check(name, fn)

    passed = sum(1 for _, ok, _ in checks if ok)
    for name, ok, msg in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  -> {msg}" if msg else ""))
    print(f"\n{passed}/{len(checks)} 通过")


if __name__ == '__main__':
    run_checks()
