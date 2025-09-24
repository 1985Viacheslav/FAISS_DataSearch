from typing import List, Optional
import os
import math

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from fastapi.responses import Response
from dotenv import load_dotenv

from .indexer import (
    SentenceTransformerEmbeddings,
    read_excel_database,
    build_faiss_index,
    load_index,
)


REQUESTS_TOTAL = Counter("search_requests_total", "Total search requests")
REQUEST_ERRORS_TOTAL = Counter("search_errors_total", "Search request errors")
REQUEST_LATENCY = Histogram("search_latency_seconds", "Search latency in seconds")
INDEX_DOCS = Gauge("index_documents", "Number of documents in the index")
RESULTS_RETURNED = Histogram("search_results_returned", "Number of results returned", buckets=(1,3,5,10,20,50))
TEXT_SCORE = Histogram("search_text_score", "Normalized text score per hit", buckets=(0,0.2,0.4,0.6,0.8,1.0))
GEO_SCORE = Histogram("search_geo_score", "Geo score per hit", buckets=(0,1))
FINAL_SCORE = Histogram("search_final_score", "Final score per hit", buckets=(0,0.2,0.4,0.6,0.8,1.0))

load_dotenv(dotenv_path=os.getenv("ENV_FILE", None))

app = FastAPI(title="FAISS Search API", version="1.0.0")


class SearchRequest(BaseModel):
    query: str
    top_k: int = 5
    # Гео-поля опциональны
    user_region: Optional[str] = None
    weight_text: float = 0.7
    weight_geo: float = 0.3


def normalize(values: List[float]) -> List[float]:
    if not values:
        return values
    vmin, vmax = min(values), max(values)
    if math.isclose(vmax, vmin):
        return [1.0 for _ in values]
    return [(v - vmin) / (vmax - vmin) for v in values]


@app.on_event("startup")
def startup() -> None:
    # Приоритет: переменные окружения → data/database.xlsx → database.xlsx
    env_data_path = os.getenv("DATA_PATH")
    data_path = env_data_path or ("./data/database.xlsx" if os.path.exists("./data/database.xlsx") else "./database.xlsx")
    env_index_dir = os.getenv("INDEX_DIR")
    index_dir = env_index_dir or ("./data/index_api")
    model_name = os.getenv("MODEL_NAME", "cointegrated/rubert-tiny2")

    global DF, EMBEDDINGS, VECTORDb
    DF = read_excel_database(data_path)
    text_cols = [c for c in DF.columns if DF[c].dtype == object]
    EMBEDDINGS = SentenceTransformerEmbeddings(model_name)

    if os.path.exists(index_dir):
        VECTORDb = load_index(index_dir, EMBEDDINGS)
    else:
        VECTORDb, _ = build_faiss_index(DF, text_cols, model_name)
        VECTORDb.save_local(index_dir)
    try:
        INDEX_DOCS.set(len(DF))
    except Exception:
        pass


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/search")
def search(req: SearchRequest):
    REQUESTS_TOTAL.inc()
    with REQUEST_LATENCY.time():
        if not req.query:
            REQUEST_ERRORS_TOTAL.inc()
            raise HTTPException(status_code=400, detail="query is required")

        results = VECTORDb.similarity_search_with_score(req.query, k=req.top_k * 5)
        if not results:
            RESULTS_RETURNED.observe(0)
            return {"items": []}

        # Текстовые скора нормируем
        text_scores = [float(score) for _, score in results]
        text_scores_norm = normalize([1.0 / (1.0 + s) for s in text_scores])  # обратная зависимость

        items = []
        geo_matches = 0
        items_count = 0
        for (doc, score), s_norm in zip(results, text_scores_norm):
            row_index = int(doc.metadata.get("row_index", -1))
            geo_score = 0.0
            if req.user_region and "localityName" in DF.columns and row_index >= 0:
                locality = str(DF.loc[row_index, "localityName"]).lower()
                geo_score = 1.0 if req.user_region.lower() in locality else 0.0
            if geo_score > 0:
                geo_matches += 1

            final_score = req.weight_text * s_norm + req.weight_geo * geo_score

            items.append({
                "row_index": row_index,
                "snippet": doc.page_content[:300],
                "score_text": s_norm,
                "score_geo": geo_score,
                "score_final": float(final_score),
            })
            # метрики по каждому хиту
            try:
                TEXT_SCORE.observe(float(s_norm))
                GEO_SCORE.observe(float(geo_score))
                FINAL_SCORE.observe(float(final_score))
            except Exception:
                pass
            items_count += 1

        items.sort(key=lambda x: x["score_final"], reverse=True)
        top_items = items[: req.top_k]
        try:
            RESULTS_RETURNED.observe(len(top_items))
        except Exception:
            pass
        return {"items": top_items, "meta": {"geo_matches": geo_matches, "scanned": items_count}}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


