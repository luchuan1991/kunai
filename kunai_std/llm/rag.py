"""检索增强问答（RAG）：本地文档 → 切片 → 检索 → 带引用作答。

两种检索后端，自动降级
--------------------
* **向量检索**：调用 ``/embeddings``（本地模型服务），余弦相似度
* **关键词检索**：服务不支持嵌入时，用字符二元组 TF-IDF 手算余弦。
  中文不需要分词，临床术语（"血管通路""糖尿病肾病"）召回够用，且**完全离线**。

引用格式：``[1] 文件名 · 片段前 40 字``，回答里用 ``[1]`` 标注，医生可逐条核对。
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from .client import LLMClient, LLMError
from .prompts import render

TEXT_EXTS = {".md", ".txt", ".csv", ".json", ".html"}
_CJK = re.compile(r"[\u4e00-\u9fa5]")


def chunk_text(text: str, size: int = 600, overlap: int = 80) -> list[str]:
    """按段落聚合切片，保留重叠，避免句子被切断。"""
    text = re.sub(r"\r\n?", "\n", text or "").strip()
    if not text:
        return []
    paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks, buf = [], ""
    for p in paras:
        if len(buf) + len(p) + 1 <= size:
            buf = f"{buf}\n{p}".strip()
        else:
            if buf:
                chunks.append(buf)
            if len(p) <= size:
                buf = p
            else:  # 超长段落硬切
                for i in range(0, len(p), size - overlap):
                    chunks.append(p[i:i + size])
                buf = ""
    if buf:
        chunks.append(buf)
    return chunks


@dataclass
class Document:
    source: str
    chunk: str
    vector: np.ndarray | None = None
    tokens: Counter = field(default_factory=Counter)


def _tokens(text: str) -> Counter:
    """字符二元组 + 英文单词，无需分词即可支撑中文检索。"""
    text = text.lower()
    grams = [text[i:i + 2] for i in range(len(text) - 1)]
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9_+-]{1,}", text)
    return Counter(grams + words)


class RagPipeline:
    """把一堆本地文档变成可问答的知识库。"""

    def __init__(self, client: LLMClient | None = None, chunk_size: int = 600, overlap: int = 80):
        self.client = client
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.docs: list[Document] = []
        self.idf: dict[str, float] = {}
        self.mode = "keyword"

    # -- 建库 -------------------------------------------------------------
    def add_text(self, text: str, source: str) -> int:
        n = 0
        for c in chunk_text(text, self.chunk_size, self.overlap):
            self.docs.append(Document(source=source, chunk=c, tokens=_tokens(c)))
            n += 1
        return n

    def add_file(self, path: str | Path) -> int:
        p = Path(path)
        if p.suffix.lower() not in TEXT_EXTS:
            raise ValueError(f"不支持的文件类型 {p.suffix}（支持 {sorted(TEXT_EXTS)}）")
        return self.add_text(p.read_text(encoding="utf-8", errors="ignore"), p.name)

    def index_dir(self, root: str | Path) -> int:
        root = Path(root)
        total = 0
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in TEXT_EXTS:
                total += self.add_file(p)
        if not total:
            raise ValueError(f"{root} 下没有可索引的文本文件")
        return total

    def build(self, use_embeddings: bool = True) -> str:
        """建索引，返回实际使用的检索模式（``vector`` / ``keyword``）。"""
        if not self.docs:
            raise ValueError("索引为空：先 add_file / add_text / index_dir")
        # 关键词模式：先算 IDF
        df = Counter()
        for d in self.docs:
            df.update({t: 1 for t in d.tokens})
        n = len(self.docs)
        self.idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}

        self.mode = "keyword"
        if use_embeddings and self.client is not None:
            try:
                vecs = self.client.embed([d.chunk for d in self.docs])
                mat = np.asarray(vecs, dtype=float)
                mat /= np.maximum(np.linalg.norm(mat, axis=1, keepdims=True), 1e-9)
                for d, v in zip(self.docs, mat):
                    d.vector = v
                self.mode = "vector"
            except Exception:
                self.mode = "keyword"
        return self.mode

    # -- 检索 -------------------------------------------------------------
    def _kw_score(self, query: str, doc: Document) -> float:
        q = _tokens(query)
        if not q:
            return 0.0
        dot = sum(q[t] * doc.tokens.get(t, 0) * self.idf.get(t, 1.0) ** 2 for t in q)
        norm_q = math.sqrt(sum((v * self.idf.get(t, 1.0)) ** 2 for t, v in q.items()))
        norm_d = math.sqrt(sum((v * self.idf.get(t, 1.0)) ** 2 for t, v in doc.tokens.items()))
        return dot / max(norm_q * norm_d, 1e-9)

    def search(self, query: str, top_k: int = 5) -> list[tuple[Document, float]]:
        if not self.docs:
            raise ValueError("索引为空")
        if self.mode == "vector" and self.client is not None:
            try:
                qv = np.asarray(self.client.embed([query])[0], dtype=float)
                qv /= max(np.linalg.norm(qv), 1e-9)
                scores = [float(d.vector @ qv) if d.vector is not None else -1.0 for d in self.docs]
            except Exception:
                self.mode = "keyword"
                scores = [self._kw_score(query, d) for d in self.docs]
        else:
            scores = [self._kw_score(query, d) for d in self.docs]
        order = np.argsort(scores)[::-1][:top_k]
        return [(self.docs[i], float(scores[i])) for i in order if scores[i] > 0]

    # -- 问答 -------------------------------------------------------------
    def ask(
        self,
        question: str,
        top_k: int = 5,
        run: RunContext | None = None,
        save: bool = True,
    ) -> Result:
        """检索并作答，返回带引用的 Result（``text`` 里是答案）。"""
        hits = self.search(question, top_k)
        res = Result.create("RAG 问答", run, question=question, mode=self.mode, chunks=len(self.docs))
        if not hits:
            res.add_text("资料中未检索到相关内容，请补充文档或换问法。")
            if save:
                res.save()
            return res

        context = "\n".join(
            f"[{i}] {d.source}：{d.chunk[:400]}" for i, (d, _) in enumerate(hits, 1)
        )
        system, user = render("rag_answer", context=context, question=question)
        res.add_table("retrieved", pd.DataFrame([
            {"引用号": i, "来源": d.source, "相似度": round(s, 4), "片段": d.chunk[:120]}
            for i, (d, s) in enumerate(hits, 1)
        ]))

        if self.client is None:
            answer = "（未配置大模型，仅返回检索结果）\n" + context
        else:
            answer = self.client.chat(
                [{"role": "system", "content": system}, {"role": "user", "content": user}]
            )
        res.add_text(answer)
        res.add_metric("answer_chars", len(answer))
        if save:
            res.save()
        return res


def quick_ask(
    question: str,
    docs: list[str | Path],
    run: RunContext | None = None,
    use_llm: bool = True,
) -> Result:
    """一行代码的 RAG：给问题和文档路径，直接要答案。"""
    client = None
    if use_llm:
        try:
            client = LLMClient.from_env()
        except LLMError:
            client = None
    pipe = RagPipeline(client)
    for d in docs:
        p = Path(d)
        if p.is_dir():
            pipe.index_dir(p)
        else:
            pipe.add_file(p)
    pipe.build(use_embeddings=client is not None)
    return pipe.ask(question, run=run)
