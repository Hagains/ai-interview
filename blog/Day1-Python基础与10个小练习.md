# Day1 Python 基础与 10 个小练习

C++ 转 Python 的第一天，核心是把「变量是标签，对象才是数据」这件事扭过来：`str`/`int`/`tuple` 不可变，调用方法返回新对象，必须接住返回值；`list`/`dict`/`set` 可变，方法原地修改、返回 `None`。

对号入座：list≈vector、dict≈unordered_map、set≈unordered_set、`for x in arr`≈范围 for、缩进代替 `{}`。单元素 tuple 要写 `(3,)`，`(3)` 只是 int。

今天把 BMI、温度转换、去重、词频统计、字典反转、九九乘法表、猜数字、斐波那契、奇偶判断、列表推导十个练习写成脚本，全部跑通。代码见 `exercises/d01_basics.py`，笔记见 `notes/D01.md`。
