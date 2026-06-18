from sqlalchemy import Column, String, Text, Integer, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.sqlite import JSON

from apps.core.models import TenantModel


class KnowledgeBase(TenantModel):
    __tablename__ = "knowledge_bases"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    embedding_provider = Column(String(100), default="stub", nullable=False)
    vector_store = Column(String(100), default="stub", nullable=False)
    chunk_size = Column(Integer, default=1000, nullable=False)
    chunk_overlap = Column(Integer, default=200, nullable=False)
    document_count = Column(Integer, default=0, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)


class KnowledgeDocument(TenantModel):
    __tablename__ = "knowledge_documents"

    base_id = Column(String, ForeignKey("knowledge_bases.id"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    content_length = Column(Integer, default=0, nullable=False)
    file_metadata = Column(JSON, default=dict, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    processing_status = Column(String(50), default="completed", nullable=False)
    processing_error = Column(Text, nullable=True)

    base = relationship("KnowledgeBase", backref="documents")


class DocumentChunk(TenantModel):
    __tablename__ = "document_chunks"

    document_id = Column(String, ForeignKey("knowledge_documents.id"), nullable=False, index=True)
    base_id = Column(String, ForeignKey("knowledge_bases.id"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    char_length = Column(Integer, default=0, nullable=False)
    vector_id = Column(String, nullable=True)

    document = relationship("KnowledgeDocument", backref="chunks")
    base = relationship("KnowledgeBase")
