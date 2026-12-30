"""30 天算法练习包 —— 带本地测评集（对应 notes/leetcode_30_题单.md）

用法：
    python practice.py 1          # 跑第 1 题测评
    python practice.py 1 2 3      # 跑多题
    python practice.py            # 跑全部（未做的会显示「未做」，不算失败）

规则：
    - 找到对应 Day XX 的函数，把 TODO 换成自己的实现，再跑测评。
    - 先自己写 15 分钟，不看 AI、不搜题解；看懂题解后合上重默一遍。
    - 函数签名尽量和 LeetCode 一致，方便直接粘过去提交。
"""

from __future__ import annotations

import sys


# ============================================================
# 本地测评用的辅助结构（LeetCode 自带，这里仅为离线自测）
# ============================================================

class ListNode:
    def __init__(self, val: int = 0, next: "ListNode | None" = None):
        self.val = val
        self.next = next


class TreeNode:
    def __init__(self, val: int = 0, left: "TreeNode | None" = None, right: "TreeNode | None" = None):
        self.val = val
        self.left = left
        self.right = right


def build_list_node(vals: list[int]) -> ListNode | None:
    dummy = ListNode()
    cur = dummy
    for v in vals:
        cur.next = ListNode(v)
        cur = cur.next
    return dummy.next


def list_node_to_list(head: ListNode | None, limit: int = 100) -> list[int]:
    out = []
    cur = head
    while cur and len(out) < limit:
        out.append(cur.val)
        cur = cur.next
    return out


def build_tree(vals: list[int | None]) -> TreeNode | None:
    if not vals or vals[0] is None:
        return None
    root = TreeNode(vals[0])
    queue = [root]
    i = 1
    while queue and i < len(vals):
        node = queue.pop(0)
        if i < len(vals) and vals[i] is not None:
            node.left = TreeNode(vals[i])
            queue.append(node.left)
        i += 1
        if i < len(vals) and vals[i] is not None:
            node.right = TreeNode(vals[i])
            queue.append(node.right)
        i += 1
    return root


def tree_to_list(root: TreeNode | None) -> list[int | None]:
    if not root:
        return []
    out, queue = [], [root]
    while queue:
        node = queue.pop(0)
        if node is None:
            out.append(None)
            continue
        out.append(node.val)
        queue.append(node.left)
        queue.append(node.right)
    while out and out[-1] is None:
        out.pop()
    return out


# ============================================================
# 第 1 周｜数组 · 哈希 · 字符串
# ============================================================

# Day 1 · LeetCode 1 两数之和（Easy）
# 给定 nums 和 target，返回两个数的下标，使 nums[i] + nums[j] == target。
def d01_two_sum(nums: list[int], target: int) -> list[int]:
    # TODO: 自己写（提示：一遍哈希，边走边查 target - x）
    raise NotImplementedError


# Day 2 · LeetCode 217 存在重复元素（Easy）
def d02_contains_duplicate(nums: list[int]) -> bool:
    # TODO: 自己写
    raise NotImplementedError


# Day 3 · LeetCode 14 最长公共前缀（Easy）
def d03_longest_common_prefix(strs: list[str]) -> str:
    # TODO: 自己写
    raise NotImplementedError


# Day 4 · LeetCode 242 有效的字母异位词（Easy）
def d04_is_anagram(s: str, t: str) -> bool:
    # TODO: 自己写
    raise NotImplementedError


# Day 5 · LeetCode 20 有效的括号（Easy）
def d05_is_valid(s: str) -> bool:
    # TODO: 自己写
    raise NotImplementedError


# Day 6 · LeetCode 26 删除有序数组中的重复项（Easy）
# 原地修改 nums，返回新长度 k；测评会检查 nums[:k] 是否等于预期。
def d06_remove_duplicates(nums: list[int]) -> int:
    # TODO: 自己写（提示：慢指针写、快指针读）
    raise NotImplementedError


# Day 7 · LeetCode 88 合并两个有序数组（Easy）
# 把 nums2 原地合并进 nums1（nums1 前 m 个有效），无返回值。
def d07_merge(nums1: list[int], m: int, nums2: list[int], n: int) -> None:
    # TODO: 自己写（提示：从后往前填，避免覆盖）
    raise NotImplementedError


# ============================================================
# 第 2 周｜链表 · 栈队列 · 二分
# ============================================================

# Day 8 · LeetCode 206 反转链表（Easy）
def d08_reverse_list(head: ListNode | None) -> ListNode | None:
    # TODO: 自己写（提示：prev / cur / next 三指针）
    raise NotImplementedError


# Day 9 · LeetCode 21 合并两个有序链表（Easy）
def d09_merge_two_lists(l1: ListNode | None, l2: ListNode | None) -> ListNode | None:
    # TODO: 自己写（提示：哑节点 dummy）
    raise NotImplementedError


# Day 10 · LeetCode 141 环形链表（Easy）
def d10_has_cycle(head: ListNode | None) -> bool:
    # TODO: 自己写（提示：快慢指针）
    raise NotImplementedError


# Day 11 · LeetCode 232 用栈实现队列（Easy）
# 补齐下面类的 push / pop / peek / empty 四个方法。
class d11_MyQueue:
    def __init__(self):
        # TODO: 自己写
        raise NotImplementedError

    def push(self, x: int) -> None:
        raise NotImplementedError

    def pop(self) -> int:
        raise NotImplementedError

    def peek(self) -> int:
        raise NotImplementedError

    def empty(self) -> bool:
        raise NotImplementedError


# Day 12 · LeetCode 704 二分查找（Easy）
def d12_search(nums: list[int], target: int) -> int:
    # TODO: 自己写，返回下标或 -1
    raise NotImplementedError


# Day 13 · LeetCode 69 x 的平方根（Easy）
# 返回 floor(sqrt(x))，不能用浮点和 **0.5。
def d13_my_sqrt(x: int) -> int:
    # TODO: 自己写
    raise NotImplementedError


# Day 14 · LeetCode 33 搜索旋转排序数组（Medium）
def d14_search_rotated(nums: list[int], target: int) -> int:
    # TODO: 自己写
    raise NotImplementedError


# ============================================================
# 第 3 周｜二叉树 · 堆 · 滑动窗口
# ============================================================

# Day 15 · LeetCode 104 二叉树的最大深度（Easy）
def d15_max_depth(root: TreeNode | None) -> int:
    # TODO: 自己写
    raise NotImplementedError


# Day 16 · LeetCode 102 二叉树的层序遍历（Medium）
def d16_level_order(root: TreeNode | None) -> list[list[int]]:
    # TODO: 自己写（提示：队列 BFS）
    raise NotImplementedError


# Day 17 · LeetCode 101 对称二叉树（Easy）
def d17_is_symmetric(root: TreeNode | None) -> bool:
    # TODO: 自己写
    raise NotImplementedError


# Day 18 · LeetCode 105 从前序与中序遍历序列构造二叉树（Medium）
def d18_build_tree(preorder: list[int], inorder: list[int]) -> TreeNode | None:
    # TODO: 自己写
    raise NotImplementedError


# Day 19 · LeetCode 215 数组中的第 K 个最大元素（Medium）
def d19_find_kth_largest(nums: list[int], k: int) -> int:
    # TODO: 自己写（提示：heapq 小顶堆，或快速选择）
    raise NotImplementedError


# Day 20 · LeetCode 347 前 K 个高频元素（Medium）
def d20_top_k_frequent(nums: list[int], k: int) -> list[int]:
    # TODO: 自己写（顺序不限）
    raise NotImplementedError


# Day 21 · LeetCode 3 无重复字符的最长子串（Medium）
def d21_length_of_longest_substring(s: str) -> int:
    # TODO: 自己写（提示：滑动窗口 + 哈希表记上次出现位置）
    raise NotImplementedError


# Day 22 · LeetCode 209 长度最小的子数组（Medium）
def d22_min_sub_array_len(target: int, nums: list[int]) -> int:
    # TODO: 自己写，不存在返回 0
    raise NotImplementedError


# ============================================================
# 第 4 周｜综合 + 项目自命题
# ============================================================

# Day 23 · LeetCode 15 三数之和（Medium）
# 返回所有不重复的三元组（顺序不限）。
def d23_three_sum(nums: list[int]) -> list[list[int]]:
    # TODO: 自己写（提示：排序 + 固定一个 + 双指针 + 去重）
    raise NotImplementedError


# Day 24 · LeetCode 49 字母异位词分组（Medium）
def d24_group_anagrams(strs: list[str]) -> list[list[str]]:
    # TODO: 自己写（提示：排序后的字符串 / 计数元组当 key）
    raise NotImplementedError


# Day 25 · LeetCode 146 LRU 缓存（Medium）
# 补齐下面类：get / put 都要 O(1)。测评会按操作序列调用。
class d25_LRUCache:
    def __init__(self, capacity: int):
        # TODO: 自己写（提示：OrderedDict 或手写双向链表 + 哈希）
        raise NotImplementedError

    def get(self, key: int) -> int:
        raise NotImplementedError

    def put(self, key: int, value: int) -> None:
        raise NotImplementedError


# Day 26 · LeetCode 200 岛屿数量（Medium）
def d26_num_islands(grid: list[list[str]]) -> int:
    # TODO: 自己写（提示：BFS/DFS 把访问过的 '1' 改成 '0'）
    raise NotImplementedError


# Day 27 · LeetCode 167 两数之和 II - 输入有序数组（Medium）
# 返回 1-based 下标。
def d27_two_sum_ii(numbers: list[int], target: int) -> list[int]:
    # TODO: 自己写（提示：有序数组用双指针）
    raise NotImplementedError


# Day 28 · 项目自命题：切分文本（对应 chunker.py）
# 清洗规则：连续空白折叠成单个空格并去首尾空格（" ".join(text.split())）。
# 再按 size 字一块、相邻块重叠 overlap 字切分。
# 规则：返回列表；文本清洗后长度 <= size 时直接返回 [清洗后的文本]。
# 示例：split_text("abcdefghij", size=4, overlap=1) -> ["abcd", "defg", "ghij"]
def d28_split_text(text: str, size: int = 150, overlap: int = 30) -> list[str]:
    # TODO: 自己写（提示：step = size - overlap，循环切 [start:start+size]）
    raise NotImplementedError


# Day 29 · 项目自命题：RRF 融合（对应 multi_kb/fuse.py）
# rank_lists 是各路检索结果，每路按相关性从高到低排好的 id 列表（如 [["a","b"],["b","c"]]）。
# 对每路每个 id 累加 1/(k + rank)，rank 从 1 开始；按总分降序返回 id 列表，同分按首次出现顺序。
# 示例：rrf_fuse([["a","b"],["b","c"]], k=60) -> ["b", "a", "c"]
def d29_rrf_fuse(rank_lists: list[list[str]], k: int = 60) -> list[str]:
    # TODO: 自己写
    raise NotImplementedError


# Day 30 · 项目自命题：单题检索指标（对应 evaluate.py）
# 给定粗筛 coarse_ids、精排 fine_ids、标准答案块 gold_id，返回 (recall@10, recall@3, mrr@3)。
# 口径：粗筛列表长度按 10 计（不足按实际长度）；fine_ids 只看前 3；
#       MRR@3 = 1 / (在前 3 中的名次)，没命中记 0。
def d30_eval_metrics(coarse_ids: list[str], fine_ids: list[str], gold_id: str) -> tuple[float, float, float]:
    # TODO: 自己写
    raise NotImplementedError


# ============================================================
# 测评集（普通用例：(参数元组, 期望值)，mode 决定比较方式）
#   mode = "exact"  顺序敏感
#   mode = "flat"   列表元素顺序无关
#   mode = "nested" 嵌套列表顺序无关（如三数之和、分组异位词）
# ============================================================

CASES: dict[int, tuple[object, list[tuple], str]] = {
    1: (d01_two_sum, [
        (([2, 7, 11, 15], 9), [0, 1]),
        (([3, 2, 4], 6), [1, 2]),
        (([3, 3], 6), [0, 1]),
    ], "flat"),
    2: (d02_contains_duplicate, [
        (([1, 2, 3, 1],), True),
        (([1, 2, 3, 4],), False),
        (([],), False),
    ], "exact"),
    3: (d03_longest_common_prefix, [
        ((["flower", "flow", "flight"],), "fl"),
        ((["dog", "racecar", "car"],), ""),
        (([""],), ""),
        ((["ab", "ab"],), "ab"),
    ], "exact"),
    4: (d04_is_anagram, [
        (("anagram", "nagaram"), True),
        (("rat", "car"), False),
        (("", ""), True),
    ], "exact"),
    5: (d05_is_valid, [
        (("()[]{}",), True),
        (("(]",), False),
        (("([)]",), False),
        (("{[]}",), True),
    ], "exact"),
    12: (d12_search, [
        (([-1, 0, 3, 5, 9, 12], 9), 4),
        (([-1, 0, 3, 5, 9, 12], 2), -1),
        (([5], 5), 0),
    ], "exact"),
    13: (d13_my_sqrt, [
        ((4,), 2),
        ((8,), 2),
        ((0,), 0),
        ((1,), 1),
        ((2147395599,), 46339),
    ], "exact"),
    14: (d14_search_rotated, [
        (([4, 5, 6, 7, 0, 1, 2], 0), 4),
        (([4, 5, 6, 7, 0, 1, 2], 3), -1),
        (([1], 0), -1),
    ], "exact"),
    15: (d15_max_depth, [
        ((build_tree([3, 9, 20, None, None, 15, 7]),), 3),
        ((build_tree([1, None, 2]),), 2),
        ((None,), 0),
    ], "exact"),
    16: (d16_level_order, [
        ((build_tree([3, 9, 20, None, None, 15, 7]),), [[3], [9, 20], [15, 7]]),
        ((build_tree([1]),), [[1]]),
        ((None,), []),
    ], "exact"),
    17: (d17_is_symmetric, [
        ((build_tree([1, 2, 2, 3, 4, 4, 3]),), True),
        ((build_tree([1, 2, 2, None, 3, None, 3]),), False),
        ((None,), True),
    ], "exact"),
    18: (d18_build_tree, [
        (([3, 9, 20, 15, 7], [9, 3, 15, 20, 7]), [3, 9, 20, None, None, 15, 7]),
        (([-1], [-1]), [-1]),
    ], "tree"),
    19: (d19_find_kth_largest, [
        (([3, 2, 1, 5, 6, 4], 2), 5),
        (([3, 2, 3, 1, 2, 4, 5, 5, 6], 4), 4),
    ], "exact"),
    20: (d20_top_k_frequent, [
        (([1, 1, 1, 2, 2, 3], 2), [1, 2]),
        (([1], 1), [1]),
    ], "flat"),
    21: (d21_length_of_longest_substring, [
        (("abcabcbb",), 3),
        (("bbbbb",), 1),
        (("pwwkew",), 3),
        (("",), 0),
    ], "exact"),
    22: (d22_min_sub_array_len, [
        ((7, [2, 3, 1, 2, 4, 3]), 2),
        ((4, [1, 4, 4]), 1),
        ((11, [1, 1, 1, 1, 1, 1, 1, 1]), 0),
    ], "exact"),
    23: (d23_three_sum, [
        (([-1, 0, 1, 2, -1, -4],), [[-1, -1, 2], [-1, 0, 1]]),
        (([0, 1, 1],), []),
        (([0, 0, 0],), [[0, 0, 0]]),
    ], "nested"),
    24: (d24_group_anagrams, [
        ((["eat", "tea", "tan", "ate", "nat", "bat"],),
         [["bat"], ["nat", "tan"], ["ate", "eat", "tea"]]),
        (([""],), [[""]]),
    ], "nested"),
    26: (d26_num_islands, [
        (([["1", "1", "0", "0", "0"],
           ["1", "1", "0", "0", "0"],
           ["0", "0", "1", "0", "0"],
           ["0", "0", "0", "1", "1"]],), 3),
        (([["1", "1", "1"], ["0", "1", "0"], ["1", "1", "1"]],), 1),
        (([["0"]],), 0),
    ], "exact"),
    27: (d27_two_sum_ii, [
        (([2, 7, 11, 15], 9), [1, 2]),
        (([2, 3, 4], 6), [1, 3]),
        (([3, 3], 6), [1, 2]),
    ], "exact"),
    28: (d28_split_text, [
        (("abcdefghij", 4, 1), ["abcd", "defg", "ghij"]),
        (("abc", 4, 1), ["abc"]),
        (("a  b\n\nc", 10, 2), ["a b c"]),
        (("abcdef", 4, 2), ["abcd", "cdef"]),
    ], "exact"),
    29: (d29_rrf_fuse, [
        (([["a", "b"], ["b", "c"]], 60), ["b", "a", "c"]),
        (([["x", "y", "z"]], 60), ["x", "y", "z"]),
        (([], 60), []),
    ], "exact"),
    30: (d30_eval_metrics, [
        ((["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"], ["a", "b", "c"], "b"),
         (1.0, 1.0, 0.5)),
        ((["x"] * 10, ["x", "y", "z"], "gold"), (0.0, 0.0, 0.0)),
        ((["a", "b"], ["z", "y", "a", "b"], "b"), (1.0, 0.0, 0.0)),
    ], "exact"),
}


# 原地修改 / 链表 / 类题需要专门检查，单独写在这里
def _check_06(fn):
    nums = [1, 1, 1, 2, 2, 3]
    k = fn(nums)
    assert k == 3 and nums[:k] == [1, 2, 3], f"got k={k}, nums={nums}"
    nums = []
    assert fn(nums) == 0


def _check_07(fn):
    nums1, m, nums2, n = [1, 2, 3, 0, 0, 0], 3, [2, 5, 6], 3
    fn(nums1, m, nums2, n)
    assert nums1 == [1, 2, 2, 3, 5, 6], f"got {nums1}"


def _check_08(fn):
    assert list_node_to_list(fn(build_list_node([1, 2, 3, 4, 5]))) == [5, 4, 3, 2, 1]
    assert list_node_to_list(fn(None)) == []


def _check_09(fn):
    a, b = build_list_node([1, 2, 4]), build_list_node([1, 3, 4])
    assert list_node_to_list(fn(a, b)) == [1, 1, 2, 3, 4, 4]
    assert list_node_to_list(fn(None, None)) == []


def _check_10(fn):
    node1, node2, node3 = ListNode(1), ListNode(2), ListNode(3)
    node1.next, node2.next, node3.next = node2, node3, node1
    assert fn(node1) is True
    node3.next = None
    assert fn(node1) is False
    assert fn(None) is False


def _check_11(cls):
    q = cls()
    assert q.empty() is True
    q.push(1)
    q.push(2)
    assert q.peek() == 1
    assert q.pop() == 1
    assert q.empty() is False
    assert q.pop() == 2
    assert q.empty() is True


def _check_25(cls):
    cache = cls(2)
    cache.put(1, 1)
    cache.put(2, 2)
    assert cache.get(1) == 1
    cache.put(3, 3)          # 淘汰 key 2
    assert cache.get(2) == -1
    cache.put(4, 4)          # 淘汰 key 1
    assert cache.get(1) == -1
    assert cache.get(3) == 3
    assert cache.get(4) == 4


SPECIAL: dict[int, tuple[object, object]] = {
    6: (d06_remove_duplicates, _check_06),
    7: (d07_merge, _check_07),
    8: (d08_reverse_list, _check_08),
    9: (d09_merge_two_lists, _check_09),
    10: (d10_has_cycle, _check_10),
    11: (d11_MyQueue, _check_11),
    25: (d25_LRUCache, _check_25),
}


def _normalize(value, mode: str):
    if mode == "flat" and isinstance(value, list):
        return sorted(value)
    if mode == "nested" and isinstance(value, list):
        return sorted([sorted(x) for x in value])
    if mode == "tree" and (value is None or isinstance(value, TreeNode)):
        return tree_to_list(value)
    return value


def run_day(day: int) -> str:
    """返回 'PASS' / 'FAIL: ...' / 'TODO'"""
    if day in SPECIAL:
        target, checker = SPECIAL[day]
        try:
            checker(target)
            return "PASS"
        except NotImplementedError:
            return "TODO"
        except AssertionError as e:
            return f"FAIL: {e}"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    if day not in CASES:
        return "NO_CASE"

    fn, cases, mode = CASES[day]
    try:
        for idx, (args, expected) in enumerate(cases, 1):
            got = fn(*args)
            if _normalize(got, mode) != _normalize(expected, mode):
                return f"FAIL case{idx}: got {got}, want {expected}"
        return "PASS"
    except NotImplementedError:
        return "TODO"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


if __name__ == "__main__":
    days = [int(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else list(range(1, 31))
    passed, todo = 0, 0
    for d in days:
        status = run_day(d)
        print(f"Day {d:2d}: {status}")
        if status == "PASS":
            passed += 1
        elif status == "TODO":
            todo += 1
    print(f"\n通过 {passed} / {len(days)}，未做 {todo}，失败 {len(days) - passed - todo}")
