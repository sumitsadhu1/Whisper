"""
ComfyUI Client
==============
Image generation via ComfyUI on RunPod.
"""

import httpx
import asyncio
import json
import re
from typing import Optional, Callable
from .config import Config


class ComfyUIClient:
    """Client for ComfyUI image generation."""
    
    def __init__(self, config: Config):
        self.config = config
        self.cached_workflow = None  # User's workflow from ComfyUI
    
    async def fetch_checkpoints(self) -> list[str]:
        """Fetch available checkpoint models from ComfyUI."""
        base_url = self.config.comfyui_url.rstrip('/')
        if not base_url:
            return []
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{base_url}/object_info/CheckpointLoaderSimple")
                if response.status_code == 200:
                    data = response.json()
                    ckpt_info = data.get("CheckpointLoaderSimple", {})
                    inputs = ckpt_info.get("input", {}).get("required", {})
                    ckpt_names = inputs.get("ckpt_name", [[]])[0]
                    return ckpt_names if isinstance(ckpt_names, list) else []
        except:
            pass
        return []
    
    async def fetch_last_workflow(self) -> Optional[dict]:
        """Fetch the last successful workflow from ComfyUI history."""
        base_url = self.config.comfyui_url.rstrip('/')
        if not base_url:
            return None
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{base_url}/history?max_items=1")
                if response.status_code == 200:
                    data = response.json()
                    if data:
                        # Get the most recent prompt
                        for prompt_id, item in data.items():
                            prompt_data = item.get("prompt")
                            
                            # prompt_data is [index, prompt_id_str, workflow_dict, extra_data, outputs]
                            if isinstance(prompt_data, list) and len(prompt_data) >= 3:
                                workflow = prompt_data[2]  # Workflow is at index 2
                                if isinstance(workflow, dict):
                                    self.cached_workflow = workflow
                                    return workflow
                            
                            # Fallback: check index 1 (older API versions)
                            if isinstance(prompt_data, list) and len(prompt_data) >= 2:
                                if isinstance(prompt_data[1], dict):
                                    self.cached_workflow = prompt_data[1]
                                    return prompt_data[1]
        except Exception as e:
            print(f"Error fetching workflow: {e}")
        return None
    
    def needs_image_generation(self, message: str) -> tuple[bool, str]:
        """Check if message requests image generation."""
        msg_lower = message.lower().strip()
        
        triggers = [
            (r'^(generate|create|make|draw|render|paint)\s+(an?\s+)?image', None),
            (r'^(generate|create|make|draw)\s+(an?\s+)?picture', None),
            (r'^image\s*:\s*(.+)', 1),
            (r'^generate\s*:\s*(.+)', 1),
        ]
        
        for pattern, group in triggers:
            match = re.match(pattern, msg_lower)
            if match:
                if group:
                    prompt = match.group(group).strip()
                else:
                    prompt = re.sub(r'^(generate|create|make|draw|render|paint)\s+(an?\s+)?(image|picture)\s+(of\s+)?', '', msg_lower)
                return True, prompt if prompt else message
        
        return False, ""
    
    async def generate_image(self, prompt: str, 
                            status_callback: Optional[Callable[[str], None]] = None) -> tuple[bool, str, Optional[bytes]]:
        """Generate image using ComfyUI."""
        base_url = self.config.comfyui_url.rstrip('/')
        
        if not base_url:
            return False, "ComfyUI URL not configured", None
        
        # Auto-fetch workflow if not cached
        if not self.cached_workflow:
            if status_callback:
                status_callback("Fetching workflow from ComfyUI...")
            self.cached_workflow = await self.fetch_last_workflow()
            
            if not self.cached_workflow:
                return False, "No workflow found. Run any workflow in ComfyUI first, then try again.", None
        
        try:
            # Build workflow with prompt
            if status_callback:
                status_callback("Preparing workflow...")
            
            try:
                workflow = self._build_workflow(prompt)
            except ValueError as e:
                return False, str(e), None
            
            if status_callback:
                status_callback("Sending to ComfyUI...")
            
            async with httpx.AsyncClient(timeout=180.0) as client:
                # Queue prompt
                response = await client.post(
                    f"{base_url}/prompt",
                    json={"prompt": workflow}
                )
                
                if response.status_code != 200:
                    error_text = response.text[:200] if response.text else "Unknown"
                    return False, f"Queue failed ({response.status_code}): {error_text}", None
                
                data = response.json()
                prompt_id = data.get("prompt_id")
                
                # Check for errors in response
                if "error" in data:
                    return False, f"ComfyUI error: {data['error']}", None
                if "node_errors" in data and data["node_errors"]:
                    errors = list(data["node_errors"].values())
                    return False, f"Workflow error: {errors[0] if errors else 'Unknown'}", None
                
                if not prompt_id:
                    return False, f"No prompt_id in response: {data}", None
                
                # Wait for completion
                if status_callback:
                    status_callback("Generating...")
                
                for i in range(120):
                    await asyncio.sleep(1.5)
                    
                    history_resp = await client.get(f"{base_url}/history/{prompt_id}")
                    
                    if history_resp.status_code == 200:
                        history = history_resp.json()
                        if prompt_id in history:
                            # Check status
                            status_data = history[prompt_id].get("status", {})
                            is_completed = status_data.get("completed", False) or status_data.get("status_str") == "success"
                            
                            outputs = history[prompt_id].get("outputs", {})
                            
                            # Debug: Log what we found
                            if status_callback and is_completed:
                                status_callback(f"Found {len(outputs)} output nodes")
                            
                            # Look for images in outputs
                            for node_id, node_output in outputs.items():
                                images = node_output.get("images", [])
                                # Also check for 'gifs' key used by some nodes
                                if not images:
                                    images = node_output.get("gifs", [])
                                
                                if images:
                                    img = images[0]
                                    filename = img.get("filename")
                                    subfolder = img.get("subfolder", "")
                                    img_type = img.get("type", "output")
                                    
                                    # Build image URL with type parameter
                                    img_url = f"{base_url}/view?filename={filename}&type={img_type}"
                                    if subfolder:
                                        img_url += f"&subfolder={subfolder}"
                                    
                                    if status_callback:
                                        status_callback(f"Downloading: {filename}")
                                    
                                    img_resp = await client.get(img_url)
                                    
                                    if status_callback:
                                        status_callback(f"Download status: {img_resp.status_code}, size: {len(img_resp.content)} bytes")
                                    
                                    if img_resp.status_code == 200 and len(img_resp.content) > 100:
                                        return True, f"Image: {filename}", img_resp.content
                                    elif img_resp.status_code == 200:
                                        return False, f"Image too small ({len(img_resp.content)} bytes) - may be error", None
                                    else:
                                        return False, f"Download failed: HTTP {img_resp.status_code}", None
                            
                            # Only fail if workflow completed but no images found
                            if is_completed:
                                # Debug: Return info about what outputs we found
                                output_info = []
                                for node_id, node_output in outputs.items():
                                    keys = list(node_output.keys())
                                    output_info.append(f"Node {node_id}: {keys}")
                                
                                if not outputs:
                                    return False, "Workflow completed but outputs dict is empty", None
                                else:
                                    return False, f"No images found. Outputs: {'; '.join(output_info[:3])}", None
                
                return False, "Generation timed out", None
                
        except httpx.ConnectError:
            return False, "Cannot connect to ComfyUI", None
        except Exception as e:
            return False, f"Error: {str(e)[:100]}", None
    
    def _build_workflow(self, prompt: str) -> dict:
        """Build workflow by injecting prompt into cached/fetched workflow."""
        import copy
        
        # Use cached workflow if available
        if not self.cached_workflow:
            raise ValueError("No workflow available. Run a workflow in ComfyUI first, then click 'Fetch Workflow'")
        
        workflow = copy.deepcopy(self.cached_workflow)
        
        # Ensure workflow is a dict
        if not isinstance(workflow, dict):
            raise ValueError(f"Invalid workflow format: {type(workflow)}")
        
        # Find and replace prompt in the workflow
        prompt_injected = False
        
        for node_id, node_data in workflow.items():
            # Skip if not a dict (could be metadata)
            if not isinstance(node_data, dict):
                continue
            
            class_type = node_data.get("class_type", "")
            inputs = node_data.get("inputs", {})
            
            if not isinstance(inputs, dict):
                continue
            
            # CLIPTextEncode - standard prompt node
            if class_type == "CLIPTextEncode":
                if "text" in inputs:
                    # Skip if it looks like a negative prompt
                    current_text = str(inputs.get("text", "")).lower()
                    if not any(neg in current_text for neg in ["bad", "ugly", "blurry", "negative", "worst"]):
                        inputs["text"] = prompt
                        prompt_injected = True
                        break
            
            # PrimitiveStringMultiline or similar text input nodes
            if class_type in ["PrimitiveStringMultiline", "String", "Text", "TextInput", "CLIPTextEncodeFlux"]:
                for key in ["string", "text", "value", "clip_l", "t5xxl"]:
                    if key in inputs and isinstance(inputs[key], str):
                        inputs[key] = prompt
                        prompt_injected = True
                        break
                if prompt_injected:
                    break
        
        # Fallback: find any node with a text/string input that looks like a prompt
        if not prompt_injected:
            for node_id, node_data in workflow.items():
                if not isinstance(node_data, dict):
                    continue
                inputs = node_data.get("inputs", {})
                if not isinstance(inputs, dict):
                    continue
                for key in ["text", "prompt", "string", "positive", "clip_l", "t5xxl"]:
                    if key in inputs and isinstance(inputs[key], str):
                        # Skip negative-looking prompts
                        if not any(neg in str(inputs[key]).lower() for neg in ["bad", "ugly", "blurry"]):
                            inputs[key] = prompt
                            prompt_injected = True
                            break
                if prompt_injected:
                    break
        
        if not prompt_injected:
            raise ValueError("Could not find prompt input in workflow. Try a different workflow.")
        
        return workflow
