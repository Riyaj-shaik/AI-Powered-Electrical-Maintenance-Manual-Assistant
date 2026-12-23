"""FastAPI endpoints for manual retrieval and optional Groq answers."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.llm.groq_provider import GroqAnswerProvider, GroqNotConfiguredError, GroqRequestError
from app.rag.retriever import ManualRetriever


logger = logging.getLogger("manual_assistant.api")


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    equipment_model: str | None = Field(default=None, max_length=80)
    top_k: int = Field(default=5, ge=1, le=10)
    generate_answer: bool = False


class QueryService:
    def __init__(self, retriever: Any = None, answer_provider: Any = None):
        self._retriever = retriever
        self._answer_provider = answer_provider

    @property
    def retriever(self):
        if self._retriever is None:
            self._retriever = ManualRetriever()
        return self._retriever

    @property
    def answer_provider(self):
        if self._answer_provider is None:
            self._answer_provider = GroqAnswerProvider()
        return self._answer_provider


def create_app(retriever: Any = None, answer_provider: Any = None) -> FastAPI:
    app = FastAPI(title="Electrical Manual RAG Service", version="0.1.0")
    app.state.query_service = QueryService(retriever, answer_provider)

    @app.middleware("http")
    async def add_safe_headers_and_log_request(request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        logger.info(
            "request method=%s path=%s status=%s elapsed_ms=%.1f",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - start) * 1000,
        )
        return response

    @app.get("/health")
    def health():
        service = app.state.query_service
        initialized = service._retriever is not None
        chunk_count = None
        if initialized:
            try:
                store = getattr(service._retriever, "store", None)
                collection = getattr(store, "collection", None)
                if collection is not None:
                    chunk_count = collection.count()
            except Exception as error:
                logger.error("Vector store health check failed error_type=%s", type(error).__name__)
                raise HTTPException(status_code=503, detail="Vector store is unavailable")
        return {
            "status": "ok",
            "retrieval_initialized": initialized,
            "indexed_chunks": chunk_count,
            "groq_configured": bool(os.getenv("GROQ_API_KEY")),
        }

    @app.post("/query")
    def query(request: QueryRequest):
        if not request.question.strip():
            raise HTTPException(status_code=422, detail="question must not be blank")
        service = app.state.query_service
        start = time.perf_counter()
        try:
            retrieval = service.retriever.search(
                request.question,
                equipment_model=request.equipment_model,
                top_k=request.top_k,
            )
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except Exception as error:
            logger.error("Manual retrieval failed error_type=%s", type(error).__name__)
            raise HTTPException(status_code=503, detail="Manual retrieval is unavailable") from error

        answer = None
        status = retrieval["status"]
        message = retrieval.get("message")
        if request.generate_answer and status == "found":
            try:
                answer = service.answer_provider.answer(request.question, retrieval)
            except GroqNotConfiguredError:
                status = "retrieval_only"
                message = "Manual excerpts are available. Hosted answer generation is not configured."
            except GroqRequestError as error:
                logger.warning("Groq answer request failed")
                raise HTTPException(status_code=503, detail=str(error)) from error
            except Exception as error:
                logger.error("Answer generation failed error_type=%s", type(error).__name__)
                raise HTTPException(status_code=503, detail="Answer generation is unavailable") from error

        return {
            "status": status,
            "equipment_model": retrieval.get("equipment_model"),
            "message": message,
            "answer": answer,
            "retrieval": retrieval,
            "latency_ms": round((time.perf_counter() - start) * 1000, 1),
        }

    return app


app = create_app()
