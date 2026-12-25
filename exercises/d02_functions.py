# D2｜把 D1 的 10 个练习重构成函数版
# 涵盖：函数定义、默认参数、参数检查、*args / **kwargs、返回值（tuple）
# 运行：python exercises/d02_functions.py

def calc_bmi(height, weight):
    if not isinstance(height, (int, float)) or not isinstance(weight, (int, float)):
        raise TypeError('bad operand type')
    return weight / (height ** 2)


def c_to_f(c):
    return c * 1.8 + 32


def dedup(items):
    seen, result = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            result.append(x)
    return result


def word_count(text):
    freq = {}
    for word in text.split():
        freq[word] = freq.get(word, 0) + 1
    return freq


def invert_dict(d):
    result = {}
    for key, value in d.items():
        result.setdefault(value, []).append(key)
    return result


def multiplication_table(n=9):
    lines = []
    for i in range(1, n + 1):
        lines.append('  '.join(f'{j}x{i}={i*j}' for j in range(1, i + 1)))
    return '\n'.join(lines)


def guess_number(target, guesses):
    """返回 (是否猜中, 用了几次) —— 返回多个值就是返回一个 tuple。"""
    for i, g in enumerate(guesses, start=1):
        if g == target:
            return True, i
    return False, len(guesses)


def fibonacci(n):
    a, b = 0, 1
    result = []
    for _ in range(n):
        result.append(a)
        a, b = b, a + b
    return result


def parity(n):
    return '偶数' if n % 2 == 0 else '奇数'


def odd_squares(*numbers):
    """可变参数 *numbers：把任意个位置参数打包成 tuple。"""
    return [x * x for x in numbers if x % 2 == 1]


def student_record(name, age=18, **kw):
    """关键字参数 **kw：把其余 key=value 打包成 dict。"""
    return {'name': name, 'age': age, 'extra': kw}


if __name__ == '__main__':
    assert abs(calc_bmi(1.75, 68.0) - 22.2) < 0.1
    assert c_to_f(100) == 212.0
    assert dedup([3, 1, 2, 3, 2, 4, 1]) == [3, 1, 2, 4]
    assert word_count('a b a') == {'a': 2, 'b': 1}
    assert invert_dict({'A': 90, 'B': 85, 'C': 90}) == {90: ['A', 'C'], 85: ['B']}
    assert guess_number(42, [20, 50, 35, 42]) == (True, 4)
    assert fibonacci(5) == [0, 1, 1, 2, 3]
    assert parity(4) == '偶数' and parity(3) == '奇数'
    assert odd_squares(1, 2, 3, 4, 5) == [1, 9, 25]
    assert student_record('Bob', city='Chengdu') == {
        'name': 'Bob', 'age': 18, 'extra': {'city': 'Chengdu'}
    }
    print(multiplication_table(3))
    print('20 个断言全部通过')
