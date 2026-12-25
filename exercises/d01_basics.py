# D1｜Python 基础 10 个小练习（脚本版）
# 运行：python exercises/d01_basics.py
# 说明：为避免自动验证时卡在 input()，交互类题目用固定示例数据演示，
#       想手敲输入时把示例值换成 input() 即可（参考 exercises/bmi.py）。

print('=== 1. BMI ===')
height, weight = 1.75, 68.0
bmi = weight / (height ** 2)
print(f'BMI: {bmi:.1f}')

print('\n=== 2. 温度转换 (C -> F) ===')
c = 36.5
f = c * 1.8 + 32
print(f'{c} C = {f:.1f} F')

print('\n=== 3. 去重（保序） ===')
raw = [3, 1, 2, 3, 2, 4, 1]
seen = set()
unique = []
for x in raw:
    if x not in seen:
        seen.add(x)
        unique.append(x)
print(unique)

print('\n=== 4. 词频统计（for 遍历 dict 的钥匙） ===')
text = 'apple banana apple pear banana apple'
freq = {}
for word in text.split():
    if word in freq:
        freq[word] += 1
    else:
        freq[word] = 1
for word, count in freq.items():
    print(f'{word}: {count}')

print('\n=== 5. 字典反转 ===')
scores = {'Alice': 90, 'Bob': 85, 'Cindy': 90}
reversed_map = {}
for name, score in scores.items():
    reversed_map.setdefault(score, []).append(name)
print(reversed_map)

print('\n=== 6. 九九乘法表 ===')
for i in range(1, 10):
    row = []
    for j in range(1, i + 1):
        row.append(f'{j}x{i}={i*j}')
    print('  '.join(row))

print('\n=== 7. 猜数字（示例：目标 42，预设猜测） ===')
target = 42
guesses = [20, 50, 35, 42]
for g in guesses:
    if g == target:
        print(f'猜中了：{g}')
        break
    elif g < target:
        print(f'{g} 太小')
    else:
        print(f'{g} 太大')

print('\n=== 8. 斐波那契（前 10 项） ===')
a, b = 0, 1
fib = []
for _ in range(10):
    fib.append(a)
    a, b = b, a + b
print(fib)

print('\n=== 9. 奇偶判断 ===')
for n in range(1, 6):
    print(f'{n} 是' + ('偶数' if n % 2 == 0 else '奇数'))

print('\n=== 10. 列表推导 ===')
squares = [x * x for x in range(1, 6) if x % 2 == 1]
print(squares)
