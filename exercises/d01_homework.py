# D1 作业版｜自己把下面 10 个函数的 TODO 补完
# 运行：E:/anaconda/envs/ai-app/python.exe exercises/d01_homework.py
# 规则：只改 TODO 部分，别改函数签名和下面的测试；全部 assert 通过即完成。
# 提示：答案参考 exercises/d01_basics.py（脚本版）和 exercises/d02_functions.py（函数版），
#       先自己写，卡住再看。


def calc_bmi(height, weight):
    """1. 计算 BMI = weight / height**2，返回浮点数。例：calc_bmi(1.75, 68.0) ≈ 22.2"""
    # TODO: 写一行 return
    pass


def c_to_f(c):
    """2. 摄氏转华氏：F = C * 1.8 + 32。例：c_to_f(100) == 212.0"""
    # TODO
    pass


def dedup(items):
    """3. 列表去重并保持原顺序。例：dedup([3,1,2,3,2,4,1]) == [3,1,2,4]
    提示：用 set() 记录出现过的元素 + list.append()
    """
    # TODO
    pass


def word_count(text):
    """4. 统计空格分隔的每个单词出现次数，返回 dict。
    例：word_count('a b a') == {'a': 2, 'b': 1}
    提示：text.split() 切词，dict.get(word, 0) + 1
    """
    # TODO
    pass


def invert_dict(d):
    """5. 反转字典：值相同的键归到同一个 list 里。
    例：invert_dict({'A':90,'B':85,'C':90}) == {90:['A','C'], 85:['B']}
    提示：for k, v in d.items() + result.setdefault(v, []).append(k)
    """
    # TODO
    pass


def multiplication_table(n=9):
    """6. 返回 n 行九九乘法表字符串，行间用 \\n 连接。
    例：multiplication_table(2) == '1x1=1\\n1x2=2  2x2=4'
    提示：外层 for i in range(1, n+1)，内层 for j in range(1, i+1)，
          每行用 '  '.join(...)，最后 '\\n'.join(lines)
    """
    # TODO
    pass


def guess_number(target, guesses):
    """7. 在 guesses 里找 target，返回 (是否猜中, 用了几次) 的 tuple。
    例：guess_number(42, [20, 50, 35, 42]) == (True, 4)
    提示：enumerate(guesses, start=1)，猜中就 return True, i
    """
    # TODO
    pass


def fibonacci(n):
    """8. 返回斐波那契前 n 项，从 0, 1 开始。
    例：fibonacci(5) == [0, 1, 1, 2, 3]
    提示：a, b = 0, 1；循环里 append(a) 后 a, b = b, a + b
    """
    # TODO
    pass


def parity(n):
    """9. 返回 '偶数' 或 '奇数'。例：parity(4) == '偶数'"""
    # TODO
    pass


def odd_squares(*numbers):
    """10. 可变参数 *numbers：返回所有奇数的平方组成的列表。
    例：odd_squares(1, 2, 3, 4, 5) == [1, 9, 25]
    提示：numbers 是 tuple，一行列表推导即可
    """
    # TODO
    pass


if __name__ == '__main__':
    checks = [
        ('1. calc_bmi', lambda: calc_bmi(1.75, 68.0) is not None and abs(calc_bmi(1.75, 68.0) - 22.2) < 0.1),
        ('2. c_to_f', lambda: c_to_f(100) == 212.0),
        ('3. dedup', lambda: dedup([3, 1, 2, 3, 2, 4, 1]) == [3, 1, 2, 4]),
        ('4. word_count', lambda: word_count('a b a') == {'a': 2, 'b': 1}),
        ('5. invert_dict', lambda: invert_dict({'A': 90, 'B': 85, 'C': 90}) == {90: ['A', 'C'], 85: ['B']}),
        ('6. multiplication_table', lambda: multiplication_table(2) == '1x1=1\n1x2=2  2x2=4'),
        ('7. guess_number', lambda: guess_number(42, [20, 50, 35, 42]) == (True, 4)),
        ('8. fibonacci', lambda: fibonacci(5) == [0, 1, 1, 2, 3]),
        ('9. parity', lambda: parity(4) == '偶数' and parity(3) == '奇数'),
        ('10. odd_squares', lambda: odd_squares(1, 2, 3, 4, 5) == [1, 9, 25]),
    ]
    passed = 0
    for name, test in checks:
        try:
            assert test()
            print(f'[PASS] {name}')
            passed += 1
        except Exception as e:
            print(f'[FAIL] {name} -> {type(e).__name__}: {e}')
    print(f'\n通过 {passed}/{len(checks)} 题' + ('，作业完成！' if passed == len(checks) else '，继续补 TODO'))
