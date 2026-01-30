"""
Configuration and Model Profiles
================================
Centralized configuration for RLM Chat application.
"""

from dataclasses import dataclass, field
from typing import Optional, Literal


@dataclass
class ModelProfile:
    """Profile for a model type with optimized settings."""
    name: str
    model_type: Literal["reasoning", "instruct", "unknown"]
    recommended_max_tokens: int
    recommended_chunk_size: int
    context_window: int
    notes: str


# Known model patterns and their optimal settings
MODEL_PROFILES = {
    # Reasoning models - need more tokens, longer thinking
    "phi-4-reasoning": ModelProfile("Phi-4 Reasoning", "reasoning", 2048, 600, 4096, "Uses <think> tags"),
    "phi-4-reasoning-plus": ModelProfile("Phi-4 Reasoning+", "reasoning", 2048, 600, 4096, "Uses <think> tags"),
    "qwen3-thinking": ModelProfile("Qwen3 Thinking", "reasoning", 2048, 500, 8192, "Thinking model"),
    "qwen3-4b-thinking": ModelProfile("Qwen3-4B Thinking", "reasoning", 2048, 500, 8192, "Thinking model"),
    "deepseek-r1": ModelProfile("DeepSeek R1", "reasoning", 2048, 600, 8192, "Reasoning model"),
    
    # Large models (10B+)
    "gpt-oss": ModelProfile("GPT-OSS", "instruct", 384, 800, 8192, "Large model"),
    "llama-70b": ModelProfile("Llama 70B", "instruct", 384, 1000, 8192, "Large model"),
    "qwen-72b": ModelProfile("Qwen 72B", "instruct", 384, 1000, 32768, "Large model"),
    "mixtral": ModelProfile("Mixtral", "instruct", 512, 800, 32768, "MoE model"),
    
    # Standard instruct models
    "llama-3": ModelProfile("Llama 3", "instruct", 512, 400, 8192, "General purpose"),
    "llama-3.1": ModelProfile("Llama 3.1", "instruct", 1024, 800, 128000, "Large context"),
    "llama-3.2": ModelProfile("Llama 3.2", "instruct", 512, 400, 8192, "Efficient instruct"),
    "dolphin": ModelProfile("Dolphin", "instruct", 512, 400, 8192, "Good for RLM"),
    "qwen2.5": ModelProfile("Qwen 2.5", "instruct", 1024, 800, 32768, "Large context"),
    "qwen3-coder": ModelProfile("Qwen3 Coder", "instruct", 1024, 800, 32768, "Coding focused"),
    "mistral": ModelProfile("Mistral", "instruct", 512, 400, 8192, "Fast model"),
    "gemma": ModelProfile("Gemma", "instruct", 512, 400, 8192, "Google model"),
    "phi-4": ModelProfile("Phi-4", "instruct", 512, 400, 4096, "Microsoft model"),
}


def detect_model_type(model_name: str) -> ModelProfile:
    """Detect model type from name and return optimized profile."""
    model_lower = model_name.lower()
    
    # Check for exact matches first
    for pattern, profile in MODEL_PROFILES.items():
        if pattern in model_lower:
            return profile
    
    # Check for reasoning indicators
    reasoning_indicators = ["reasoning", "thinking", "cot", "r1", "o1"]
    if any(ind in model_lower for ind in reasoning_indicators):
        return ModelProfile("Unknown Reasoning", "reasoning", 2048, 500, 4096, "Detected as reasoning")
    
    # Check for large model indicators (10B+)
    large_indicators = ["20b", "30b", "40b", "70b", "72b", "65b", "34b", "13b"]
    if any(ind in model_lower for ind in large_indicators):
        return ModelProfile("Large Model", "instruct", 384, 800, 8192, "Large model detected")
    
    # Default
    return ModelProfile("Unknown Model", "instruct", 512, 400, 4096, "Default settings")


@dataclass
class Config:
    """Application configuration with adaptive settings."""
    # LLM Backend
    backend: str = "lmstudio"  # "lmstudio", "ollama", or "runpod"
    ollama_url: str = "http://localhost:11434"
    lmstudio_url: str = "http://localhost:1234"
    model: str = "auto"
    
    # RunPod
    runpod_endpoint: str = ""
    runpod_api_key: str = ""
    runpod_model: str = ""
    
    # Generation
    temperature: float = 0.7
    max_tokens: int = 512
    
    # RLM
    enable_rlm: bool = True
    chunk_size: int = 400
    overlap_size: int = 100
    
    # Memory
    enable_memory_compression: bool = True
    max_history_tokens: int = 2000
    keep_recent_messages: int = 4
    
    # Auto-optimization
    auto_optimize: bool = True
    detected_profile: Optional[ModelProfile] = None
    
    # Features
    enable_web_search: bool = False
    max_search_results: int = 3
    enable_image_gen: bool = False
    comfyui_url: str = ""
    comfyui_checkpoint: str = ""  # SD checkpoint model name
    
    # LM Studio
    model_idle_ttl: int = 300
