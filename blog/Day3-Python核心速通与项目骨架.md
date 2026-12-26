# Day3 Python 核心速通与项目 1 开骨架

从 C/C++ 转 Python，把「AI 应用真正用得到」的那一半语法一天清完，冷门的全跳（生成器、偏函数、单元测试、正则、多进程）。

几个转不过来但必须扭过来的点：

- `for x in L` 拿的是元素不是下标，`L[x]` 会直接报错；要下标才用 `range(len(L))`
- 切片 `[起点:终点]` 左闭右开，`s[1:]` 去头、`s[:-1]` 去尾；判断首尾用 `s[:1]` / `s[-1:]` 而不是 `s[0]`，空串才不炸
- 列表生成式里 `for` 后的 `if` 是筛选，`continue` 是语句不能塞进表达式
- 类方法第一个参数必须是 `self`（对应 C++ 隐式 `this`）；改类属性写 `Student.count += 1`，写 `self.count += 1` 只会遮住它
- 序列化默认 JSON：跨版本跨语言、反序列化安全；pickle 绑死 Python 版本且不可信文件可执行代码
- requests 调大模型 API 就一行：`post(url, headers=..., json=payload, timeout=...)`，再 `r.raise_for_status()` + `r.json()`

顺手把项目 1 的第一块砖落地了：`projects/rag_demo/` 下 `config.py`（本地/云端切换）+ `llm_client.py`（`LLMClient` 类，`ask(question, context="")` 预留 RAG 资料注入）+ `requests_tutorial.py`（带详细注释的调用教程）。本地 Qwen4-35B-A3B 走 8080 兼容接口，涉密内容不出本机。

练习见 `exercises/d03_slices_iteration.py`（全部断言通过），踩坑与自测见 `notes/D03.md`。下一步启动本地模型跑通第一句问答，再往 `context` 里接检索结果。
