# HJ10 — 小模型编程智能体脚手架（内部开发仓库）

全组协作仓库。三位成员在同一个仓库内并行开发，各自负责的文件在下方"文件分工表"中列出；
每个源文件开头的文档字符串里写明了该文件的负责人、任务清单、参考资料和完成标准。

详细背景、实验逻辑与验收标准见配套文档《HJ10 内部手册》。

## 目录结构与文件分工

```
hj10-agent/
├── README.md                      ← 本文件（全员共同维护）
├── configs/
│   └── default.json               ← 运行配置：模型、开关、预算（全员）
├── harness/                       ← 智能体本体
│   ├── base_agent.py              ← 基座（fork 自 mini-coding-agent，勿大改）
│   ├── cli.py                     ← [成员一] 批处理入口：读 issue → 跑 → 出补丁
│   ├── repo_map.py                ← [成员一] 仓库地图层（--map 开关）
│   ├── retrieval.py               ← [成员一] 符号检索层（--retrieval 开关）
│   ├── planning.py                ← [成员二] 变更规划层（--planning 开关）
│   ├── patching.py                ← [成员二] 增量补丁 + 备份回滚
│   ├── recovery.py                ← [成员二] 测试驱动恢复层（--recovery 开关）
│   └── metrics.py                 ← [成员二] 计量系统（token/成本/时间，按层归因）
├── evaluation/                    ← 评测设施
│   ├── select_tasks.py            ← [成员三] 从 SWE-bench Verified 筛选任务集
│   ├── literature_anchors.py      ← [成员三] 重算文献系统在子集上的成绩
│   ├── run_benchmark.py           ← [成员三] 批量评测运行器（调 harness 跑题集）
│   └── score.py                   ← [成员三] 判分：注入测试补丁、统计解决率/回归
├── analysis/                      ← 第 6 周分析脚本
│   ├── failure_taxonomy.py        ← [成员一] 失败轨迹归类统计
│   ├── cost_pareto.py             ← [成员二] 成本—性能帕累托图
│   └── model_ladder.py            ← [成员三] 模型阶梯与文献对比图
└── results/
    └── summary.csv                ← 实验总表（成员三维护，列定义见手册 §3.7）
```

## 开发约定

1. 每人只改自己负责的文件；需要改动别人的文件时先沟通，走 Pull Request。
2. 每层脚手架必须能用 `configs/default.json` 里的开关关闭（消融实验依赖这一点）。
3. 调提示词只用开发任务；正式题集只跑最终实验。
4. 每跑一次正式实验，立刻把结果追加进 `results/summary.csv`（列定义见手册 §3.7）。

## 快速开始

```bash
# 安装唯一新增依赖
pip install rank_bm25

# 本地模型（弱档/中档）
ollama serve && ollama pull qwen3:8b

# 跑一个任务（示例）
python -m harness.cli --task tasks/example_issue.txt --cwd /path/to/repo --config configs/default.json
```
