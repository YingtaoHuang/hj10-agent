"""
计量系统（负责人：成员二，第 1 周优先完成）
================================

任务定位
--------
整个项目的"账本"：记录每次运行的 token 输入/输出、API 调用次数、墙钟时间、
美元成本，并按脚手架层归因（地图占多少 token、规划占多少、恢复占多少……）。
Q3（成本效益）全部依赖本模块，所以它要在其他任何模块之前可用。

对应手册章节：§2.6

需要完成的任务
--------------
1. class RunLogger：每次模型调用记一条 {step, layer, prompt_tokens,
   completion_tokens, api_calls, wall_seconds}；
   - layer 字段由调用方传入（"map" / "retrieval" / "planning" / "edit" / "recovery" 等）；
   - 末尾落盘为 results/logs/<run_id>.json。
2. token 数据来源：
   - Ollama：响应 JSON 自带 prompt_eval_count / eval_count 字段，
     修改 base_agent.py 第 187 行 OllamaModelClient.complete() 把这两个值取出来
     （这是允许修改基座的少数位置之一，改动请加注释标注）；
   - API 模型：响应的 usage 字段，同理。
3. 成本换算：单价写在 configs/prices.json（新建），按模型名查价，
   API 花费与本地算力时间分开统计（手册 §3.7 要求）。
4. 汇总接口：summary(run_id) -> dict，产出总表（results/summary.csv）需要的全部列。

参考资料
--------
- Ollama /api/generate 响应格式：https://github.com/ollama/ollama/blob/main/docs/api.md
- 定价参考：各模型官网价格页（API 模型）；本地模型记 token 和时间即可，成本记 0。

完成标准
--------
- 任意跑一次任务，summary() 能回答：总 token、每层各占多少、总时长、总成本；
- 模型调用失败/超时时记录不丢（记为 failed step 继续）。
"""
