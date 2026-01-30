"""
RLM Manager
===========
Recursive Language Model processing for long documents.
"""

import asyncio
from dataclasses import dataclass
from typing import Optional
from .config import Config
from .llm_connector import LLMConnector


@dataclass
class RLMStats:
    """Statistics for RLM processing."""
    total_chunks: int = 0
    processed_chunks: int = 0
    total_tokens_est: int = 0
    processing_time: float = 0.0
    
    def summary(self) -> str:
        return f"📊 {self.processed_chunks}/{self.total_chunks} chunks, ~{self.total_tokens_est} tokens, {self.processing_time:.1f}s"


class ConversationMemory:
    """Manages conversation history with compression for long sessions."""
    
    def __init__(self, config: Config):
        self.config = config
        self.full_history: list[dict] = []
        self.compressed_context: str = ""
    
    def add_message(self, role: str, content: str):
        self.full_history.append({"role": role, "content": content})
    
    def get_context_for_llm(self) -> list[dict]:
        """Get optimized context for LLM."""
        if not self.config.enable_memory_compression:
            return self.full_history
        
        total_tokens = sum(len(m["content"]) // 4 for m in self.full_history)
        
        if total_tokens <= self.config.max_history_tokens:
            return self.full_history
        
        # Keep recent messages
        recent = self.full_history[-self.config.keep_recent_messages:]
        
        if self.compressed_context:
            return [
                {"role": "system", "content": f"Previous context: {self.compressed_context}"},
                *recent
            ]
        return recent
    
    async def compress_if_needed(self, connector: LLMConnector):
        """Compress old messages if history is too long."""
        total_tokens = sum(len(m["content"]) // 4 for m in self.full_history)
        
        if total_tokens <= self.config.max_history_tokens:
            return
        
        old_messages = self.full_history[:-self.config.keep_recent_messages]
        if not old_messages:
            return
        
        history_text = "\n".join([f"{m['role']}: {m['content'][:200]}" for m in old_messages])
        
        prompt = f"Summarize this conversation in 2-3 sentences:\n{history_text[:1500]}"
        
        try:
            self.compressed_context = await connector.chat(prompt, [])
            self.full_history = self.full_history[-self.config.keep_recent_messages:]
        except:
            pass


class RLMManager:
    """Manages recursive processing of long inputs."""
    
    def __init__(self, connector: LLMConnector, config: Config, memory: ConversationMemory):
        self.connector = connector
        self.config = config
        self.memory = memory
        self.stats: Optional[RLMStats] = None
        self.status_callback = None
        self.parallel_chunks: int = 3
    
    def count_tokens(self, text: str) -> int:
        return len(text) // 4
    
    def chunk_text(self, text: str) -> list[str]:
        """Split text into overlapping chunks."""
        words = text.split()
        if not words:
            return [text] if text else []
        
        chunk_words = max(1, int(self.config.chunk_size * 0.75))
        overlap_words = max(0, min(int(self.config.overlap_size * 0.75), chunk_words - 1))
        
        chunks = []
        start = 0
        while start < len(words):
            end = min(start + chunk_words, len(words))
            chunk = " ".join(words[start:end])
            chunks.append(chunk)
            start += chunk_words - overlap_words
            if start >= len(words):
                break
        
        return chunks if chunks else [text]
    
    def update_status(self, message: str):
        if self.status_callback:
            self.status_callback(message)
    
    async def process_chunk(self, chunk: str, chunk_idx: int, 
                           context: str, question: str) -> str:
        """Process a single chunk."""
        prompt = f"""Context from document (part {chunk_idx}):
{chunk}

{f'Previous analysis: {context[:500]}' if context else ''}

Question: {question}

Extract relevant information for answering this question. Be concise."""
        
        return await self.connector.chat(prompt, [])
    
    async def process_chunks_parallel(self, chunks: list[str], 
                                     question: str) -> list[str]:
        """Process chunks in parallel batches."""
        results = [""] * len(chunks)
        
        for batch_start in range(0, len(chunks), self.parallel_chunks):
            batch_end = min(batch_start + self.parallel_chunks, len(chunks))
            batch = chunks[batch_start:batch_end]
            
            self.update_status(f"Processing chunks {batch_start + 1}-{batch_end}/{len(chunks)}...")
            
            tasks = []
            for i, chunk in enumerate(batch):
                idx = batch_start + i
                prev_context = results[idx - 1] if idx > 0 else ""
                tasks.append(self.process_chunk(chunk, idx + 1, prev_context, question))
            
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for i, result in enumerate(batch_results):
                if isinstance(result, Exception):
                    results[batch_start + i] = f"[Error: {str(result)[:50]}]"
                else:
                    results[batch_start + i] = result
            
            self.stats.processed_chunks = batch_end
        
        return results
    
    async def synthesize(self, chunk_results: list[str], question: str) -> str:
        """Synthesize final answer from chunk results."""
        self.update_status("Synthesizing final answer...")
        
        combined = "\n\n".join([f"[Part {i+1}]: {r}" for i, r in enumerate(chunk_results) if r])
        
        prompt = f"""Based on this analysis:
{combined[:3000]}

Answer the question: {question}

Provide a comprehensive answer based on all parts."""
        
        return await self.connector.chat(prompt, [])
    
    async def process(self, content: str, history: list, status_callback=None) -> tuple[str, RLMStats]:
        """Process long content using RLM."""
        import time
        start_time = time.time()
        self.status_callback = status_callback
        
        # Extract question (usually last user message)
        question = content
        if ":" in content:
            parts = content.split(":", 1)
            if len(parts[1]) > len(parts[0]):
                question = parts[0]
        
        chunks = self.chunk_text(content)
        
        self.stats = RLMStats(
            total_chunks=len(chunks),
            total_tokens_est=self.count_tokens(content)
        )
        
        self.update_status(f"Processing {len(chunks)} chunks...")
        
        # Process chunks
        if len(chunks) == 1:
            result = await self.connector.chat(content, history)
        else:
            chunk_results = await self.process_chunks_parallel(chunks, question)
            result = await self.synthesize(chunk_results, question)
        
        self.stats.processing_time = time.time() - start_time
        
        return result, self.stats
