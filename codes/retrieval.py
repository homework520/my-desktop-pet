# codes/retrieval.py
"""
原文检索（RAG）。

把清洗后的剧本原文切块，用中文二元组做倒排索引，
每轮对话取最相关的几块拼进 system prompt。

不依赖向量库，纯标准库实现。原文缺失时自动禁用，不影响启动。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

PAGE_RE = re.compile(r"(?m)^【p\.(\d+)】$")
BOOK_RE = re.compile(r"(?m)^##########\s*(\w+)\s*##########$")

# 高频但没有区分度的二元组，建索引时直接丢掉
STOP_BIGRAMS = {
    "的时", "时候", "一个", "什么", "没有", "自己", "这个", "那个", "不是",
    "就是", "可以", "因为", "所以", "但是", "还是", "已经", "如果", "这样",
    "那样", "我们", "你们", "他们", "起来", "出来", "下去", "过来", "知道",
    "觉得", "看着", "说着", "一样", "有些", "一点", "这么", "那么", "怎么",
    "于是", "然后", "而且", "虽然", "不过", "只是", "还有", "一样", "不会",
}


@dataclass
class Chunk:
    book: str
    page: str
    text: str


def _bigrams(text: str) -> list[str]:
    """只保留汉字，切成二元组。中文检索里这是最便宜也够用的做法。"""
    text = re.sub(r"[^\u4e00-\u9fff]", "", text)
    return [text[i:i + 2] for i in range(len(text) - 1)]


def _split_chunks(text: str, target: int = 400) -> list[Chunk]:
    """按书 → 页 → 段落切块，每块大致 target 字。"""
    chunks: list[Chunk] = []

    parts = BOOK_RE.split(text)
    for i in range(1, len(parts), 2):
        book = parts[i]
        body = parts[i + 1]

        pages = PAGE_RE.split(body)
        for j in range(1, len(pages), 2):
            page = pages[j]
            page_text = pages[j + 1]

            buf = ""
            for para in page_text.split("\n"):
                para = para.strip()
                if not para:
                    continue
                if buf and len(buf) + len(para) > target:
                    chunks.append(Chunk(book, page, buf))
                    buf = para
                else:
                    buf += para
            if buf:
                chunks.append(Chunk(book, page, buf))

    return chunks


class ScriptIndex:
    """原文倒排索引。文件不存在时 ready 为 False，调用方据此跳过检索。"""

    def __init__(self, path):
        self.path = Path(path) if path else None
        self.chunks: list[Chunk] = []
        self._postings: dict[str, list[int]] = {}
        self._idf: dict[str, float] = {}

        if self.path and self.path.exists():
            self._load()

    def _load(self) -> None:
        text = self.path.read_text(encoding="utf-8")
        self.chunks = _split_chunks(text)
        self._build_index()

    def _build_index(self) -> None:
        postings: dict[str, list[int]] = {}
        df: dict[str, int] = {}

        for index, chunk in enumerate(self.chunks):
            seen = set()
            for bigram in _bigrams(chunk.text):
                if bigram in STOP_BIGRAMS or bigram in seen:
                    continue
                seen.add(bigram)
                postings.setdefault(bigram, []).append(index)
                df[bigram] = df.get(bigram, 0) + 1

        total = max(len(self.chunks), 1)
        self._idf = {
            bigram: math.log(1 + total / (1 + count))
            for bigram, count in df.items()
        }
        self._postings = postings

    @property
    def ready(self) -> bool:
        return bool(self.chunks)

    def search(
        self,
        query: str,
        top_k: int = 3,
        min_score: float = 1.0,
        min_matches: int = 2,
    ):
        """
        返回 [(Chunk, score)]，按相关度降序。

        闸门是「命中词数」而不是「词有多稀有」：
        真查询通常命中 3~5 个二元组，日常话只会撞上 1 个跨词二元组。
        所以 min_matches=2 就能把「今天好累」这类误召挡掉，
        又不会误伤「关山口」这种高频但关键的词。
        """
        if not self.chunks:
            return []

        query_bigrams = {
            bigram for bigram in _bigrams(query)
            if bigram not in STOP_BIGRAMS
        }
        if len(query_bigrams) < min_matches:
            return []

        scores: dict[int, float] = {}
        matches: dict[int, int] = {}
        for bigram in query_bigrams:
            idf = self._idf.get(bigram)
            if not idf:
                continue
            for index in self._postings.get(bigram, ()):
                scores[index] = scores.get(index, 0.0) + idf
                matches[index] = matches.get(index, 0) + 1

        if not scores:
            return []

        norm = math.sqrt(len(query_bigrams))
        ranked = sorted(scores.items(), key=lambda item: -item[1])

        results = []
        for index, score in ranked:
            if matches[index] < min_matches:
                continue
            normalized = score / norm
            if normalized < min_score:
                continue
            results.append((self.chunks[index], normalized))
            if len(results) >= top_k:
                break
        return results

    def build_context(
        self,
        query: str,
        top_k: int = 3,
        min_score: float = 1.0,
    ) -> str:
        """拼成可直接注入 prompt 的原文片段。检索不到就返回空串。"""
        hits = self.search(query, top_k, min_score)
        if not hits:
            return ""

        blocks = [
            f"（{i}）\n{chunk.text}"
            for i, (chunk, _score) in enumerate(hits, 1)
        ]
        return (
            "【原文片段 · 只作参考，不要照抄，也不要整段复述】\n\n"
            + "\n\n".join(blocks)
        )
