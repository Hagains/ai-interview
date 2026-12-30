# -*- coding: utf-8 -*-
"""
Step 3 精写：粗筛（问题向量化 + Milvus 余弦检索 + 阈值过滤）

从上往下就是执行顺序，一共 4 块：
    块 1：import + 常量           —— 准备好要用的东西
    块 2：_client + get_client()  —— 建立一个"全进程共用"的连接（单例）
    块 3：retrieve()              —— 真正干活的函数（核心）
    块 4：main() + 启动判断        —— 拿来演示，并被 check.py 对拍

敲的时候合上原版 retriever.py，只看本文件注释；卡住再翻原版。
验收：python check.py 3 → 3 个问题的 chunk_id 顺序 + 分数与原版逐条一致。
"""

# ==================================================================
# 块 1：import 和常量
# ==================================================================
# from 某个文件 import 某个东西 = "去那个文件里把那个名字拿过来，本文件直接用"
#
# ① 从第三方库 pymilvus 拿 MilvusClient 这个类，用来连向量库
# ② 从你自己 Step 2 写的 my_embed_store.py 拿三样东西：
#    - embed_query：输入问题文本 → 输出 512 维向量
#    - DB_PATH：你自己的 my_milvus.db 路径（独立库，不碰原版 data/milvus.db）
#    - COLLECTION_NAME：集合名（类似"表名"）
#
# 为什么不在这里重新 SentenceTransformer("BAAI/bge-small-zh-v1.5")？
#   1. 加载模型要几秒到几十秒，重复加载浪费内存和时间；
#   2. 更致命：如果两处用了不同模型，向量空间对不上，余弦相似度完全失效。
#   → 复用 embed_query = 保证问题和文档落在同一套语义空间里。
from pymilvus import MilvusClient

from my_embed_store import embed_query, DB_PATH, COLLECTION_NAME

# 全大写 = 常量约定（不打算再改），单独放顶部方便调参，只改一行
TOP_K = 10        # 粗筛先多捞 10 块，留给 Step 4 精排挑 3 块
MIN_SCORE = 0.43  # 余弦相似度低于这个数就当"不相关"丢弃


# ==================================================================
# 块 2：_client 和 get_client()（最容易卡的一块）
# ==================================================================
# ① 文件最外层（不在任何函数里）定义 _client = None
#    None = Python 里的"空"，表示"还没建连接"
#    变量名前面的下划线 _ 是约定：这是内部变量，别从外面乱动（不是语法要求）
_client = None


def get_client():
    """懒加载并缓存 MilvusClient，同时把集合 load 进内存（只做一次）。"""
    # ② 语法点：global _client
    #    Python 规则：函数里给变量赋值，默认是"新建函数内部的局部变量"，外面看不到。
    #        x = 1
    #        def f():
    #            x = 2      # 新建局部变量，外面的 x 还是 1
    #    想让函数里改的是文件最外层那个 _client，必须写 global _client。
    #    不写的后果：外面 _client 永远是 None，每次调用都重新建连接，单例失效。
    #
    # ③ 语法点：if _client is None
    #    第一次调用：_client 是 None → 进 if 建连接 + load
    #    第二次以后：_client 已经是真 client → 跳过整个 if，直接 return 现成的
    #    （is None 是判断"是不是 None 对象"的标准写法；== None 能跑但不地道）
    #
    # 【TODO 块 2】在这里补 3 行：
    #   1) global _client
    #   2) if _client is None:
    #        _client = MilvusClient(uri=str(DB_PATH))
    #        _client.load_collection(collection_name=COLLECTION_NAME)
    #      提示：str(DB_PATH) 是因为 DB_PATH 可能是 pathlib.Path 对象，
    #            转成纯字符串最保险；load_collection 不写会报 not loaded 错。
    #   3) return _client   ←【易错】这行必须和 if 平级（顶格在函数体里），
    #      不能缩进在 if 里面！否则第二次调用跳过 if 会返回 None。
    #
    # 为什么非要搞"单例"，不每次 retrieve 里新建？
    #   每次 MilvusClient(...) 都新开连接、每次 load_collection 都让服务端重载一次，
    #   累积起来底层 gRPC 会报 Too many pings (ENHANCE_YOUR_CALM)，30 题评测必崩。
    #   单例 = 全进程只建一次的对象，像全公司共用一部前台电话。
    global _client
    if _client is None:
        _client = MilvusClient(uri=str(DB_PATH))
        _client.load_collection(collection_name=COLLECTION_NAME)

    return _client


# ==================================================================
# 块 3：retrieve()（核心干活的函数）
# ==================================================================
def retrieve(query, top_k=TOP_K, min_score=MIN_SCORE):
    """粗筛主函数：输入问题，返回相关候选 dict 列表；全部低于阈值返回 []。"""
    # 函数头语法点：默认参数
    #   retrieve("问题")            → top_k=10, min_score=0.43
    #   retrieve("问题", top_k=5)   → 只改 top_k，阈值仍用 0.43
    #   retrieve("问题", 5, 0.5)    → 全手填（评测扫阈值时就靠这个局部覆盖）
    #
    # 步骤 ① 问题向量化
    #   q_vec = embed_query(query)
    #   拿到 512 维 numpy 数组；和库里 38 条向量同模型、同空间，才能算余弦。
    #
    # 步骤 ② 拿单例连接
    #   client = get_client()
    #   第一次真的建连接 + load，后面直接拿现成的。
    #
    # 步骤 ③ 检索（逐参数讲）
    #   hits = client.search(
    #       collection_name=COLLECTION_NAME,
    #       data=[q_vec.tolist()],
    #       limit=top_k,
    #       output_fields=["text", "source", "chunk_id", "index", "chars"],
    #       search_params={"metric_type": "COSINE", "params": {}},
    #   )[0]
    #
    #   - collection_name：去哪张"表"里查
    #   - data=[q_vec.tolist()]：两层都不能少
    #       · q_vec.tolist()：numpy 数组 → Python 原生 list，Milvus 只认 list
    #       · 外面再包 [...]：search 是批量接口，永远吃"一组查询向量"。
    #         传 2 个问题是 data=[v1, v2]，传 1 个是 data=[v1]
    #   - limit=top_k：最多返回 10 条（先按相似度降序取前 10，再在 Python 过滤）
    #   - output_fields：默认只回 id 和 distance，不回正文！必须列出来才能拿到 text
    #   - search_params：metric_type 必须和建库时一致（COSINE）；params 用不到传 {}
    #       ·【易错】拼写是 COSINE，不是 CONSINE
    #       ·【易错】每个参数之间要有英文逗号，漏逗号是 SyntaxError
    #   - 末尾 [0]：search 返回的是"按查询分组"的嵌套列表 [[hit,...]]，
    #       外层长度 = 查询条数。本例只查 1 条，[0] 取出唯一那组命中列表。
    #       漏写 [0] 的话 for hit in results 拿到的是"一整组列表"，
    #       下一句 hit["distance"] 会报 TypeError: list indices must be integers。
    #
    # 步骤 ④ 遍历 + 过滤 + 组装 dict
    #   results = []
    #   for hit in hits:
    #       score = hit["distance"]     # COSINE 下叫 distance 但语义是相似度，越大越像
    #       if score < min_score:
    #           continue                # 跳过低分，直接处理下一条（注意是 < 不是 >）
    #       entity = hit["entity"]      # output_fields 的字段都在 entity 这个内层 dict 里
    #       results.append({
    #           "score": round(score, 4),
    #           "text": entity["text"],
    #           "source": entity["source"],
    #           "chunk_id": entity["chunk_id"],
    #           "index": entity["index"],
    #       })
    #   return results
    #
    #   补充：
    #   - 为什么阈值在 Python 里过滤？Milvus 不支持按相似度分数直接拦截，
    #     所以"先取 Top10，再丢弃 < 0.43 的"，最终可能不足 10 条甚至 0 条。
    #   - round(score, 4)：保留 4 位小数，对拍和日志不因浮点尾差对不上。
    #   - 全部 < 0.43 → results 从头到尾没 append，返回 [] = 没有相关资料，
    #     上层 Step 4/5 看到 [] 就知道该拒答。
    #   - 若报 KeyError: "entity"，说明这版 pymilvus 把字段平铺在 hit 上，改 hit[...] 即可。
    #
    # 【TODO 块 3】按 ①→②→③→④ 把代码敲出来，替换下面这行。
    q_vec = embed_query(query)
    client = get_client

    hits = client.search(
        
    )


# ==================================================================
# 块 4：main() 和启动判断
# ==================================================================
def main():
    """演示：命中 / 阈值拒答 / 词面像但无答案 三种情况。"""
    # 【TODO 块 4】自己写演示，参考要点：
    #   questions = ["默认气体报警阈值是多少？",
    #                "2027年考研国家线是多少？",
    #                "主控板级维修流程是什么？"]
    #   for q in questions:
    #       items = retrieve(q)
    #       if not items:                  # not [] 为 True，比 len(items)==0 更 Pythonic
    #           print("  -> 未检索到相关资料（应拒答）")
    #       else:
    #           print(f"  -> 命中 {len(items)} 块")
    #           for it in items[:3]:       # 切片取前 3，打印不刷屏
    #               print(...)             # 可只用 f-string 打 score / chunk_id / text[:45]
    #
    # 为什么单独抽 main()？核心功能（retrieve）和演示分开，
    # 别人 from my_retriever import retrieve 时不会误触发满屏打印。
    raise NotImplementedError


# 【必写】if __name__ == "__main__": main()
#   直接运行 python my_retriever.py 时，__name__ == "__main__" → 执行 main()
#   被 check.py import 时，__name__ == "my_retriever" → 不执行 main()，只提供函数
#   不加这一行：别人 import 你时会自动跑一遍演示，既刷屏又浪费时间
if __name__ == "__main__":
    main()
