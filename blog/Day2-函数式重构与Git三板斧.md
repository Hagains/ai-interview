# Day2 函数式重构与 Git 三板斧

把 Day1 的十个练习全部重构成函数版，重点练函数参数这套机制：

- 默认参数必须指向不可变对象，否则多次调用共用一个可变对象
- `*numbers` 把多余位置参数打包成 tuple，`**kw` 把多余 `key=value` 打包成 dict；调用时 `*` 拆列表、`**` 拆字典
- C++ 是编译期检查类型，Python 要自己用 `isinstance` + `raise TypeError` 在入口挡住错误参数
- `return x1, x2` 本质是返回一个 tuple，可直接解包

Git 三板斧：`git add` 进暂存区 → `git commit` 入库留档 → `git push` 同步远端；`git reset --soft` 只回退 HEAD，`--hard` 连工作区一起清。

代码见 `exercises/d02_functions.py`（20 个断言全过），笔记见 `notes/D02.md`。
