"""库路由：判断一个问题该查哪几个知识库（D13 填）。

【TODO D13】
1. 规则法：按关键词/库元数据匹配，如「J2 排针」→ kb_device
2. LLM 兜底：规则没命中时调用 llm_client.LLMClient().ask() 做库分类
3. 必须支持返回多个 kb_id（跨库问题）
4. 预留 user_visible_kb_ids 参数，供 Java 侧传入权限过滤后的可见库列表
"""
