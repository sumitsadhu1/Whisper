"""
LLM Connector
=============
Handles connections to LM Studio, Ollama, and RunPod backends.
"""

import httpx
import asyncio
import json
import re
from typing import Optional, AsyncGenerator
from .config import Config, ModelProfile, detect_model_type


class LLMConnector:
    """Unified connector for LM Studio, Ollama, and RunPod."""
    
    # Connection pool for reuse
    _client: Optional[httpx.AsyncClient] = None
    
    def __init__(self, config: Config):
        self.config = config
        self.detected_model: Optional[str] = None
        self.model_profile: Optional[ModelProfile] = None
    
    async def get_client(self) -> httpx.AsyncClient:
        """Get or create async client with connection pooling."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(120.0, connect=10.0),
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
            )
        return self._client
    
    async def close(self):
        """Close the connection pool."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
    
    def refresh_client(self):
        """Force refresh of client (e.g., when config changes)."""
        if self._client and not self._client.is_closed:
            asyncio.create_task(self._client.aclose())
        self._client = None
    
    def get_base_url(self) -> str:
        """Get the appropriate base URL for current backend."""
        if self.config.backend == "ollama":
            return self.config.ollama_url
        elif self.config.backend == "runpod":
            return self.config.runpod_endpoint.rstrip('/')
        return self.config.lmstudio_url
    
    def get_model(self) -> str:
        """Get the model identifier."""
        if self.config.backend == "runpod":
            return self.config.runpod_model or "default"
        return self.detected_model or self.config.model
    
    def get_auth_headers(self) -> dict:
        """Get authentication headers for RunPod."""
        if self.config.backend == "runpod" and self.config.runpod_api_key:
            return {"Authorization": f"Bearer {self.config.runpod_api_key}"}
        return {}
    
    async def check_connection(self) -> tuple[bool, str, Optional[str]]:
        """Check if backend is reachable and get model info."""
        try:
            client = await self.get_client()
            base_url = self.get_base_url()
            headers = self.get_auth_headers()
            
            response = await client.get(f"{base_url}/v1/models", headers=headers)
            
            if response.status_code == 200:
                data = response.json()
                models = data.get("data", [])
                if models:
                    model_id = models[0].get("id", "unknown")
                    self.detected_model = model_id
                    return True, "Connected", model_id
                return True, "Connected (no models loaded)", None
            return False, f"Status {response.status_code}", None
        except httpx.ConnectError:
            return False, "Cannot connect - is the server running?", None
        except Exception as e:
            return False, str(e)[:50], None
    
    async def fetch_available_models(self) -> list[dict]:
        """Fetch list of available models."""
        try:
            client = await self.get_client()
            base_url = self.get_base_url()
            headers = self.get_auth_headers()
            
            response = await client.get(f"{base_url}/v1/models", headers=headers)
            
            if response.status_code == 200:
                data = response.json()
                models = []
                for m in data.get("data", []):
                    model_id = m.get("id", "")
                    if model_id:
                        models.append({
                            "id": model_id,
                            "ram_required": self._estimate_ram(model_id)
                        })
                return models
            return []
        except Exception:
            return []
    
    def _estimate_ram(self, model_name: str) -> str:
        """Estimate RAM requirement from model name."""
        name_lower = model_name.lower()
        
        # Size patterns
        patterns = [
            (r'(\d+)b', lambda m: f"~{int(m.group(1)) // 2 + 1} GB"),
            (r'(\d+\.?\d*)b', lambda m: f"~{float(m.group(1)) / 2 + 1:.0f} GB"),
        ]
        
        for pattern, formatter in patterns:
            match = re.search(pattern, name_lower)
            if match:
                return formatter(match)
        
        # Common models
        if 'qwen3' in name_lower and '4b' in name_lower:
            return "~3 GB"
        elif 'dolphin' in name_lower:
            return "~5 GB"
        
        return "Unknown"
    
    async def load_model(self, model_name: str) -> tuple[bool, str]:
        """Load a model by sending a warmup request."""
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                url = f"{self.get_base_url()}/v1/chat/completions"
                headers = self.get_auth_headers()
                
                response = await client.post(url, json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": "Hello"}],
                    "max_tokens": 5,
                    "temperature": 0
                }, headers=headers)
                
                if response.status_code == 200:
                    return True, f"✅ Model loaded: {model_name}"
                else:
                    return False, f"Failed ({response.status_code})"
                    
        except httpx.TimeoutException:
            return False, "Loading timed out"
        except httpx.ConnectError:
            return False, "Cannot connect to server"
        except Exception as e:
            return False, f"Error: {str(e)[:50]}"
    
    async def unload_model(self, model_name: str) -> tuple[bool, str]:
        """Unload a model from LM Studio."""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.get_base_url()}/v1/models/unload",
                    json={"model": model_name}
                )
                
                if response.status_code == 200:
                    return True, f"Unloaded {model_name}"
                elif response.status_code == 404:
                    return True, "Model not loaded"
                return False, f"Unload failed: {response.status_code}"
        except Exception as e:
            return False, f"Unload error: {str(e)[:30]}"
    
    async def switch_model(self, new_model: str, current_model: Optional[str], 
                          status_callback=None) -> tuple[bool, str]:
        """Switch from one model to another safely."""
        messages = []
        
        if current_model and current_model != new_model:
            if status_callback:
                status_callback(f"Unloading {current_model}...")
            
            success, msg = await self.unload_model(current_model)
            messages.append(msg)
            await asyncio.sleep(1)
        
        if status_callback:
            status_callback(f"Loading {new_model}...")
        
        success, msg = await self.load_model(new_model)
        messages.append(msg)
        
        return success, " → ".join(messages)
    
    def select_model(self, model_name: str):
        """Select and optimize for a specific model."""
        self.detected_model = model_name
        self.config.model = model_name
        self.model_profile = detect_model_type(model_name)
        self.config.detected_profile = self.model_profile
        
        if self.config.auto_optimize and self.model_profile:
            self.config.max_tokens = self.model_profile.recommended_max_tokens
            self.config.chunk_size = self.model_profile.recommended_chunk_size
    
    async def chat_stream(self, message: str, history: list = None, 
                         include_image_instructions: bool = False) -> AsyncGenerator[str, None]:
        """Stream response tokens."""
        messages = self._build_messages(message, history, include_image_instructions)
        async for chunk in self.chat_stream_raw(messages):
            yield chunk
    
    async def chat_stream_raw(self, messages: list) -> AsyncGenerator[str, None]:
        """Stream response with pre-built messages list."""
        client = await self.get_client()
        headers = self.get_auth_headers()
        
        async with client.stream(
            "POST",
            f"{self.get_base_url()}/v1/chat/completions",
            json={
                "model": self.get_model(),
                "messages": messages,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
                "stream": True
            },
            headers=headers
        ) as response:
            response.raise_for_status()
            buffer = ""
            in_think_tag = False
            
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        content = chunk["choices"][0].get("delta", {}).get("content", "")
                        
                        if content:
                            buffer += content
                            if "<think>" in buffer:
                                in_think_tag = True
                            if "</think>" in buffer:
                                in_think_tag = False
                                buffer = buffer.split("</think>")[-1]
                            
                            if not in_think_tag and buffer:
                                yield buffer
                                buffer = ""
                    except:
                        pass
    
    async def chat(self, message: str, history: list = None) -> str:
        """Non-streaming chat for RLM chunks."""
        messages = self._build_messages(message, history, False)
        
        client = await self.get_client()
        headers = self.get_auth_headers()
        
        response = await client.post(
            f"{self.get_base_url()}/v1/chat/completions",
            json={
                "model": self.get_model(),
                "messages": messages,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens
            },
            headers=headers
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return self._clean_response(content)
    
    def _build_messages(self, message: str, history: list = None, 
                       include_image_instructions: bool = False) -> list:
        """Build message list for API call."""
        messages = []
        
        if include_image_instructions:
            system_prompt = """You are a helpful AI assistant with IMAGE GENERATION capability.

When discussing visual concepts, include this tag:
[SUGGEST_IMAGE: detailed image description]

Rules: Use tag on own line, include style/colors/mood, max 1 per response, skip for coding/math."""
            messages.append({"role": "system", "content": system_prompt})
        
        if history:
            for msg in history:
                messages.append({"role": msg["role"], "content": msg["content"]})
        
        messages.append({"role": "user", "content": message})
        return messages
    
    def _clean_response(self, content: str) -> str:
        """Clean up reasoning tags from response."""
        if self.model_profile and self.model_profile.model_type == "reasoning":
            if "</think>" in content:
                content = content.split("</think>")[-1].strip()
        return content
