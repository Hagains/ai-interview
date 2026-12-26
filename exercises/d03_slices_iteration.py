# 7.1 切片 / 7.2 迭代 / 7.3 列表生成式 练习


def trim(s):
    """不用 strip()，用切片去除字符串首尾空格"""
    while s[:1] == ' ':
        s = s[1:]
    while s[-1:] == ' ':
        s = s[:-1]
    return s


def findMinAndMax(L):
    """返回列表中的最小值和最大值，空列表返回 (None, None)"""
    if not L:
        return (None, None)
    min_val = max_val = L[0]
    for x in L:
        if x < min_val:
            min_val = x
        if x > max_val:
            max_val = x
    return (min_val, max_val)


def lower_strings(items):
    """只保留字符串元素并转成小写"""
    return [s.lower() for s in items if isinstance(s, str)]


if __name__ == '__main__':
    assert trim('hello  ') == 'hello'
    assert trim('  hello') == 'hello'
    assert trim('  hello  ') == 'hello'
    assert trim('  hello  world  ') == 'hello  world'
    assert trim('') == ''
    assert trim('   ') == ''

    assert findMinAndMax([]) == (None, None)
    assert findMinAndMax([7]) == (7, 7)
    assert findMinAndMax([7, 1]) == (1, 7)
    assert findMinAndMax([7, 1, 3, 9, 5]) == (1, 9)

    assert lower_strings(['Hello', 'World', 18, 'Apple', None]) == ['hello', 'world', 'apple']

    d = {'a': 1, 'b': 2, 'c': 3}
    assert [k for k in d] == ['a', 'b', 'c']
    assert [v for v in d.values()] == [1, 2, 3]
    assert [(k, v) for k, v in d.items()] == [('a', 1), ('b', 2), ('c', 3)]

    print('全部测试通过')
