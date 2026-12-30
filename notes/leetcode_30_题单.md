# 30 天算法题单（AI 应用开发实习版）

按「先建手感 → 模板 → 项目自命题」排好，一天一题，刚好一个月。
所有 LeetCode 题都能直接点链接打开，自带官方测试用例和提交判题；第 28~30 题是项目自命题，用本地测评集判分。

## 练法（比选题更重要）

1. **先自己写 15 分钟**，不看 AI、不搜题解；完全没思路才看题解，看懂后**合上答案重默一遍**。
2. 每道只验收三件事：跑通示例、口述思路、说清时间/空间复杂度。不追求多种解法。
3. 本地自测：在 `notes/algo_30/practice.py` 里找到对应 `Day XX` 的函数（标着 `TODO`），自己填完，运行
   ```powershell
   & "E:\anaconda\envs\ai-app\python.exe" "C:/Users/18462/Desktop/春招实习/ai-interview/notes/algo_30/practice.py" 1
   ```
   每题带 2~4 组断言（含样例和边界）；LeetCode 上再提交一次确认。
4. 周末不新增题，把本周卡住的 1~2 道闭卷重做。

## 第 1 周｜数组 · 哈希 · 字符串（全 Easy，找回手感）

- [ ] Day 1 · [1. 两数之和](https://leetcode.cn/problems/two-sum/) · Easy · 哈希
- [ ] Day 2 · [217. 存在重复元素](https://leetcode.cn/problems/contains-duplicate/) · Easy · 哈希/集合
- [ ] Day 3 · [14. 最长公共前缀](https://leetcode.cn/problems/longest-common-prefix/) · Easy · 字符串
- [ ] Day 4 · [242. 有效的字母异位词](https://leetcode.cn/problems/valid-anagram/) · Easy · 计数
- [ ] Day 5 · [20. 有效的括号](https://leetcode.cn/problems/valid-parentheses/) · Easy · 栈
- [ ] Day 6 · [26. 删除有序数组中的重复项](https://leetcode.cn/problems/remove-duplicates-from-sorted-array/) · Easy · 双指针
- [ ] Day 7 · [88. 合并两个有序数组](https://leetcode.cn/problems/merge-sorted-array/) · Easy · 双指针

## 第 2 周｜链表 · 栈队列 · 二分

- [ ] Day 8 · [206. 反转链表](https://leetcode.cn/problems/reverse-linked-list/) · Easy · 链表
- [ ] Day 9 · [21. 合并两个有序链表](https://leetcode.cn/problems/merge-two-sorted-lists/) · Easy · 链表
- [ ] Day 10 · [141. 环形链表](https://leetcode.cn/problems/linked-list-cycle/) · Easy · 快慢指针
- [ ] Day 11 · [232. 用栈实现队列](https://leetcode.cn/problems/implement-queue-using-stacks/) · Easy · 设计
- [ ] Day 12 · [704. 二分查找](https://leetcode.cn/problems/binary-search/) · Easy · 二分
- [ ] Day 13 · [69. x 的平方根](https://leetcode.cn/problems/sqrtx/) · Easy · 二分
- [ ] Day 14 · [33. 搜索旋转排序数组](https://leetcode.cn/problems/search-in-rotated-sorted-array/) · Medium · 二分

## 第 3 周｜二叉树 · 堆 · 滑动窗口

- [ ] Day 15 · [104. 二叉树的最大深度](https://leetcode.cn/problems/maximum-depth-of-binary-tree/) · Easy · 递归
- [ ] Day 16 · [102. 二叉树的层序遍历](https://leetcode.cn/problems/binary-tree-level-order-traversal/) · Medium · BFS
- [ ] Day 17 · [101. 对称二叉树](https://leetcode.cn/problems/symmetric-tree/) · Easy · 递归
- [ ] Day 18 · [105. 从前序与中序遍历序列构造二叉树](https://leetcode.cn/problems/construct-binary-tree-from-preorder-and-inorder-traversal/) · Medium · 递归
- [ ] Day 19 · [215. 数组中的第 K 个最大元素](https://leetcode.cn/problems/kth-largest-element-in-an-array/) · Medium · 堆/快选
- [ ] Day 20 · [347. 前 K 个高频元素](https://leetcode.cn/problems/top-k-frequent-elements/) · Medium · 堆
- [ ] Day 21 · [3. 无重复字符的最长子串](https://leetcode.cn/problems/longest-substring-without-repeating-characters/) · Medium · 滑动窗口
- [ ] Day 22 · [209. 长度最小的子数组](https://leetcode.cn/problems/minimum-size-subarray-sum/) · Medium · 滑动窗口

## 第 4 周｜综合 + 项目自命题（最值钱的 3 天）

- [ ] Day 23 · [15. 三数之和](https://leetcode.cn/problems/3sum/) · Medium · 排序+双指针
- [ ] Day 24 · [49. 字母异位词分组](https://leetcode.cn/problems/group-anagrams/) · Medium · 哈希
- [ ] Day 25 · [146. LRU 缓存](https://leetcode.cn/problems/lru-cache/) · Medium · 哈希+链表
- [ ] Day 26 · [200. 岛屿数量](https://leetcode.cn/problems/number-of-islands/) · Medium · BFS/DFS
- [ ] Day 27 · [167. 两数之和 II - 输入有序数组](https://leetcode.cn/problems/two-sum-ii-input-array-is-sorted/) · Medium · 双指针
- [ ] Day 28 · **项目自命题：实现 `split_text(text, size=150, overlap=30)`**（对应 `chunker.py` 的切分逻辑）
- [ ] Day 29 · **项目自命题：实现 RRF 融合 `1/(k+rank)`，k=60**（对应 `multi_kb/fuse.py`）
- [ ] Day 30 · **项目自命题：实现单题 Recall@K / MRR@K 计算**（对应 `evaluate.py`）

## 进度记录（自己填）

| 题号 | 一次过? | 卡在哪 / 复杂度 |
|---|---|---|
| | | |
