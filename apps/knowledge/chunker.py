from typing import List, Dict, Any
import re

from apps.core.logging_config import get_logger

logger = get_logger("knowledge.chunker")


class TextChunker:
    @staticmethod
    def split_by_separator(
        text: str,
        separator: str = "\n\n",
        chunk_size: int = 1000,
        chunk_overlap: int = 200
    ) -> List[str]:
        if not text.strip():
            return []

        paragraphs = text.split(separator)
        chunks = []
        current_chunk = ""

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            if len(current_chunk) + len(para) <= chunk_size:
                current_chunk += (separator if current_chunk else "") + para
            else:
                if current_chunk:
                    chunks.append(current_chunk)

                while len(para) > chunk_size:
                    chunk = para[:chunk_size]
                    chunks.append(chunk)
                    para = para[chunk_size - chunk_overlap:]

                current_chunk = para

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    @staticmethod
    def split_by_tokens(
        text: str,
        chunk_size: int = 500,
        chunk_overlap: int = 50
    ) -> List[str]:
        words = text.split()
        chunks = []
        start = 0

        while start < len(words):
            end = start + chunk_size
            chunk_words = words[start:end]
            chunk = " ".join(chunk_words)
            chunks.append(chunk)
            start = end - chunk_overlap
            if start < end - chunk_overlap + 1:
                start = end - chunk_overlap
            else:
                break

        return chunks

    @staticmethod
    def split_smart(
        text: str,
        max_chunk_size: int = 1000,
        chunk_overlap: int = 100
    ) -> List[Dict[str, Any]]:
        sentence_endings = re.compile(r'(?<=[.!?。！？])\s+')
        sentences = sentence_endings.split(text)

        chunks = []
        current_chunk = []
        current_length = 0
        chunk_index = 0

        for i, sentence in enumerate(sentences):
            sentence = sentence.strip()
            if not sentence:
                continue

            sent_length = len(sentence)

            if current_length + sent_length <= max_chunk_size:
                current_chunk.append(sentence)
                current_length += sent_length + 1
            else:
                if current_chunk:
                    chunk_text = " ".join(current_chunk)
                    chunks.append({
                        "index": chunk_index,
                        "content": chunk_text,
                        "char_length": len(chunk_text),
                        "start_sentence": i - len(current_chunk),
                        "end_sentence": i
                    })
                    chunk_index += 1

                    overlap_size = 0
                    overlap_sentences = []
                    for s in reversed(current_chunk):
                        if overlap_size + len(s) <= chunk_overlap:
                            overlap_sentences.insert(0, s)
                            overlap_size += len(s) + 1
                        else:
                            break

                    current_chunk = overlap_sentences
                    current_length = overlap_size

                while sent_length > max_chunk_size:
                    chunk = sentence[:max_chunk_size]
                    chunks.append({
                        "index": chunk_index,
                        "content": chunk,
                        "char_length": len(chunk),
                        "start_sentence": i,
                        "end_sentence": i
                    })
                    chunk_index += 1
                    sentence = sentence[max_chunk_size - chunk_overlap:]
                    sent_length = len(sentence)

                current_chunk.append(sentence)
                current_length += sent_length + 1

        if current_chunk:
            chunk_text = " ".join(current_chunk)
            chunks.append({
                "index": chunk_index,
                "content": chunk_text,
                "char_length": len(chunk_text),
                "start_sentence": len(sentences) - len(current_chunk),
                "end_sentence": len(sentences)
            })

        logger.debug(f"Smart chunking: {len(chunks)} chunks from {len(text)} chars")
        return chunks

    @staticmethod
    def split_markdown(
        text: str,
        max_chunk_size: int = 1500
    ) -> List[Dict[str, Any]]:
        heading_pattern = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)

        sections = []
        current_section = {"heading": None, "content": "", "level": 0}

        last_pos = 0
        for match in heading_pattern.finditer(text):
            if last_pos < match.start():
                current_section["content"] += text[last_pos:match.start()]

            if current_section["content"].strip():
                sections.append(current_section)

            level = len(match.group(1))
            current_section = {
                "heading": match.group(2),
                "content": "",
                "level": level
            }
            last_pos = match.end()

        current_section["content"] += text[last_pos:]
        if current_section["content"].strip():
            sections.append(current_section)

        chunks = []
        for idx, section in enumerate(sections):
            if len(section["content"]) <= max_chunk_size:
                chunk_content = f"{'#' * section['level']} {section['heading']}\n\n{section['content']}" if section["heading"] else section["content"]
                chunks.append({
                    "index": idx,
                    "content": chunk_content.strip(),
                    "heading": section["heading"],
                    "level": section["level"]
                })
            else:
                sub_chunks = TextChunker.split_by_separator(
                    section["content"],
                    chunk_size=max_chunk_size
                )
                for sub_idx, sub_content in enumerate(sub_chunks):
                    chunk_content = f"{'#' * section['level']} {section['heading']} (Part {sub_idx + 1})\n\n{sub_content}" if section["heading"] else sub_content
                    chunks.append({
                        "index": idx,
                        "sub_index": sub_idx,
                        "content": chunk_content.strip(),
                        "heading": section["heading"],
                        "level": section["level"]
                    })

        logger.debug(f"Markdown chunking: {len(chunks)} chunks from {len(sections)} sections")
        return chunks
