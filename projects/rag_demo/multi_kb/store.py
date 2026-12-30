"""按 kb_id 管理多个向量 collection（D12 填）。

【TODO D12】
1. 读 data/kb/ 下 3 份 *_chunks.json，每库带 kb_id 字段
2. 复用 embed_store.get_embed_model() 单例，避免重复加载模型
3. 每个 kb_id 建独立 collection（或同一 collection 按 kb_id 过滤）
4. 提供 search_by_kb(kb_id, query, limit=10) 返回该库 Top10
"""
