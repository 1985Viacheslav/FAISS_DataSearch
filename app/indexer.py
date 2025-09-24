import os
from typing import List, Tuple, Optional

import pandas as pd
from sentence_transformers import SentenceTransformer
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings


class SentenceTransformerEmbeddings(Embeddings):
    def __init__(self, model_name: str = "cointegrated/rubert-tiny2") -> None:
        self.model = SentenceTransformer(model_name)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

    def embed_query(self, text: str) -> List[float]:
        return self.model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0].tolist()


def read_excel_database(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return pd.read_excel(path)


def build_documents(df: pd.DataFrame, text_columns: List[str]) -> List[Document]:
    documents: List[Document] = []
    for idx, row in df.iterrows():
        parts = [str(row[col]) for col in text_columns if col in df.columns and pd.notna(row[col])]
        content = "\n".join(parts).strip()
        if not content:
            continue
        documents.append(Document(page_content=content, metadata={"row_index": int(idx)}))
    return documents


def build_faiss_index(
    df: pd.DataFrame,
    text_columns: List[str],
    model_name: str = "cointegrated/rubert-tiny2",
) -> Tuple[FAISS, SentenceTransformerEmbeddings]:
    docs = build_documents(df, text_columns)
    embeddings = SentenceTransformerEmbeddings(model_name)
    vectordb = FAISS.from_documents(docs, embeddings)
    return vectordb, embeddings


def save_index(vectordb: FAISS, output_dir: str) -> None:
    os.makedirs(output_dir, exist_ok=True)
    vectordb.save_local(output_dir)


def load_index(output_dir: str, embeddings: Embeddings) -> FAISS:
    return FAISS.load_local(output_dir, embeddings, allow_dangerous_deserialization=True)


