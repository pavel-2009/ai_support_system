"""Schemas for retrieval."""

from pydantic import BaseModel


class RetrievedChunk(BaseModel):
    """Retrieved chunk"""


class RetrievedDocument(BaseModel):
    """Retrieved document"""
