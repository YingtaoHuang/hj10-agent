"""
任务集筛选（负责人：成员三）
================================

任务定位
--------
从 SWE-bench Verified（500 题）按预先固定的标准选出我们的 30–50 题考题。
选题标准在运行本脚本前定死，定稿后不随实验结果调整（防止"挑顺手的题"）。

对应手册章节：§3.1

筛选标准（按顺序过滤）
----------------------
1. 范围：仅 Python 仓库的 bug 修复（Verified 本身全是 Python）；
2. 规模分层抽样：
   - 小仓档 ≤1.5 万行（psf/requests、mwaskom/seaborn、pallets/flask，共 11 题池）
   - 中仓档 7–10 万行（pytest、pylint、xarray、sphinx，共 95 题池，统计主力）
   - 大仓档抽样 15–20 题（django、sympy、matplotlib、scikit-learn、astropy）
3. 难度：gold patch 只改一个文件、≤3 处修改块、problem_statement ≥ 40 词；
4. 留出开发集：先划出 5–8 题作为开发任务（调提示词/预算专用），
   再从剩余池里抽正式考题。

实现提示
--------
- 数据集：HuggingFace 上 princeton-nlp/SWE-bench_Verified，
  pip install datasets 后 load_dataset 即可；
- patch 的改动文件数/块数：解析 patch 字段里的 "diff --git" 和 "@@" 计数；
- 输出：tasks/suite.json，每题含 instance_id、repo、base_commit、
  problem_statement、所属规模档。

完成标准
--------
- 输出 suite.json，题数 30–50，三个规模档都有覆盖；
- 脚本可重复运行产出同一题集（随机抽样要固定 seed）；
- 把选题标准和最终题单写进报告附录（评审会查）。
"""
