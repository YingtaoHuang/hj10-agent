"""
文献锚点重算（负责人：成员三）
================================

任务定位
--------
把其他已发表系统的逐题成绩重新统计到我们自己的题集上，作为外部对照，
回答评审的质疑："你的题集是不是特别偏门？""你的 harness 和别人比怎么样？"
全程零算力——不需要重新运行任何系统。

对应手册章节：§3.3

数据在哪
--------
GitHub 仓库 swe-bench/experiments，两个目录两种格式：
- evaluation/lite/<系统名>/results/results.json     → 旧格式，看 "resolved" 列表
- evaluation/verified/<系统名>/per_instance_details.json → 新格式（2025 年后），
  每条记录是 {"cost": 美元, "api_calls": 次数, "resolved": 是否解决}
注意：新格式还带逐题成本，Q3 的文献对比数据也从这里来。

需要完成的任务
--------------
1. 下载下列系统在 Verified 上的逐题结果（优先）：
   agentless-1.5（GPT-4o 和 Claude 3.5 两个配置）、SWE-agent（Claude 4 Sonnet）、
   EntroPO（30B 开源）、SWE-Fixer、mini-SWE-agent 家族（各档模型，共约 40 次运行）。
2. 用 tasks/suite.json 里的 instance_id 列表筛选，重算每个系统在我们题集上的
   解决率；新格式条目同时算出平均成本。
3. 产出 results/literature_anchors.csv：系统、模型、脚手架类型、
   子集解决率、平均成本（如有）。

实现提示
--------
- instance_id 前缀即仓库名（"django__django-11099" → django/django），
  不需要另下数据集元信息；
- 批量下载文件多时注意加并发控制和重试；
- 已验证可行：实验前期我们已用同样方法重算过 Lite 子集成绩。

完成标准
--------
- literature_anchors.csv 覆盖至少 10 个系统，其中至少 3 个是小模型系统；
- 附一段方法说明（数据来源、筛选方法），写进报告附录。
"""
