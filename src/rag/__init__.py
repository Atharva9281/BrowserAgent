"""
RAG (Retrieval-Augmented Generation) module for SoftLight

Provides intelligent workflow recommendations based on past successful tasks.
"""

from .gemini_rag import GeminiRAG, setup_rag, load_rag

__all__ = ["GeminiRAG", "setup_rag", "load_rag"]
