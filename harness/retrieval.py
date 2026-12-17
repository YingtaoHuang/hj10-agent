"""Index Python symbols and retrieve issue-relevant snippets with BM25."""

import re
from pathlib import Path

from .repo_map import _python_files, extract_symbol_spans

try:
    from rank_bm25 import BM25Okapi
except ImportError:
    BM25Okapi = None


def _tokenize(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def index_repo(root):
    root = Path(root).resolve()
    documents = []
    for path in _python_files(root):
        spans = extract_symbol_spans(path)
        if not spans:
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            relative_path = path.relative_to(root).as_posix()
        except (OSError, ValueError):
            continue
        for span in spans:
            start_line = span["start_line"]
            end_line = max(start_line, span["end_line"])
            documents.append(
                {
                    "path": relative_path,
                    "symbol": span["name"],
                    "start_line": start_line,
                    "end_line": end_line,
                    "source": "\n".join(lines[start_line - 1:end_line]),
                }
            )
    return documents


def retrieve(issue_text, index, top_k=8):
    limit = max(0, int(top_k))
    query = _tokenize(issue_text)
    if not index or not query or limit == 0:
        return []
    if BM25Okapi is None:
        raise RuntimeError("BM25 retrieval requires the 'rank_bm25' package; install it with 'pip install rank_bm25'.")

    corpus = [_tokenize(f"{item['path']} {item['symbol']}\n{item['source']}") for item in index]
    scores = BM25Okapi(corpus).get_scores(query)
    ranked = sorted(
        enumerate(scores),
        key=lambda pair: (
            -float(pair[1]),
            index[pair[0]]["path"],
            index[pair[0]]["start_line"],
            index[pair[0]]["symbol"],
        ),
    )
    results = []
    for position, score in ranked[:limit]:
        result = dict(index[position])
        result["score"] = float(score)
        results.append(result)
    return results


def render_for_prompt(snippets, token_budget=2000):
    char_budget = max(0, int(token_budget)) * 4
    if char_budget == 0:
        return ""

    header = "Relevant code snippets ranked by BM25:"
    if not snippets:
        return (header + "\n(no Python snippets indexed)")[:char_budget]

    rendered = header
    for position, snippet in enumerate(snippets):
        remaining_blocks = len(snippets) - position
        block_share = (char_budget - len(rendered)) // remaining_blocks
        if block_share <= 0:
            break
        block = (
            f"\n\n### {snippet['path']}:{snippet['symbol']} "
            f"(lines {snippet['start_line']}-{snippet['end_line']})\n"
            f"```python\n{snippet['source']}\n```"
        )
        rendered += block[:block_share]
    return rendered
