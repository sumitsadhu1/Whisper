"""
Whisper - Private AI Companions
================================
A focused chat app with personality and fluid image creation.

Run: streamlit run app_v4.py
"""

import streamlit as st
import asyncio
import time
import re
import json
import os
import colorsys
from typing import Optional
from pathlib import Path

# Import backend modules
from src.config import Config
from src.llm_connector import LLMConnector
from src.comfyui_client import ComfyUIClient


# ============================================================================
# Color Generation for Custom Companions
# ============================================================================

def generate_color_from_name(name: str) -> tuple[str, str]:
    """Generate a unique color pair from a companion name.
    
    Returns (primary_color, light_color) as hex strings.
    The color is deterministic - same name always gives same color.
    """
    if not name or name.strip() == "":
        name = "Companion"
    
    # Hash the name to get a hue (0-360)
    name_hash = sum(ord(c) * (i + 1) for i, c in enumerate(name.lower()))
    hue = (name_hash % 360) / 360.0
    
    # Use pleasant saturation and lightness
    saturation = 0.65
    lightness = 0.45
    
    # Convert HSL to RGB
    r, g, b = colorsys.hls_to_rgb(hue, lightness, saturation)
    
    # Primary color
    primary = f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
    
    # Light variant (higher lightness, lower saturation)
    r_light, g_light, b_light = colorsys.hls_to_rgb(hue, 0.92, 0.4)
    light = f"#{int(r_light*255):02x}{int(g_light*255):02x}{int(b_light*255):02x}"
    
    return primary, light


def generate_color_from_temperament(sliders: dict) -> tuple[str, str]:
    """Generate color based on companion's temperament (slider values).
    
    Color mapping:
    - Vibe (Professional ↔ Casual): Hue - cool blues → warm oranges
    - Personality (Minimal ↔ Strong): Saturation - muted → vibrant
    - Initiative (Reactive ↔ Proactive): Lightness adjustment
    
    Returns (primary_color, light_color) as hex strings.
    """
    # Get slider values (default to 0.5)
    vibe = sliders.get("vibe", 0.5)
    personality = sliders.get("personality", 0.5)
    initiative = sliders.get("initiative", 0.5)
    
    # Vibe controls hue: Professional (0) = blue/purple (240°), Casual (1) = orange/yellow (30°)
    # We interpolate from 240° down through 0° (red) to 30° (orange)
    if vibe <= 0.5:
        # Professional side: blue (240) to purple (280) to magenta (320)
        hue = 240 + (vibe * 2 * 80)  # 240 → 320 as vibe goes 0 → 0.5
    else:
        # Casual side: red (360/0) to orange (30) to yellow (50)
        hue = 360 - ((vibe - 0.5) * 2 * 40) + ((vibe - 0.5) * 2 * 90)  # Wraps through warm colors
        hue = (1 - vibe) * 320 + vibe * 40  # Simpler: magenta → orange
    
    # Simplify: map vibe 0→1 to hue 240→30 (going through purple, magenta, red, orange)
    hue = (1 - vibe) * 260 + vibe * 30  # Blue/purple (260) to Orange (30)
    hue = hue / 360.0  # Normalize to 0-1
    
    # Personality controls saturation: minimal = muted, strong = vibrant
    saturation = 0.35 + (personality * 0.45)  # Range: 0.35 to 0.80
    
    # Initiative affects lightness slightly
    lightness = 0.40 + (initiative * 0.15)  # Range: 0.40 to 0.55
    
    # Convert HSL to RGB
    r, g, b = colorsys.hls_to_rgb(hue, lightness, saturation)
    
    # Primary color
    primary = f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
    
    # Light variant
    r_light, g_light, b_light = colorsys.hls_to_rgb(hue, 0.92, saturation * 0.6)
    light = f"#{int(r_light*255):02x}{int(g_light*255):02x}{int(b_light*255):02x}"
    
    return primary, light


# ============================================================================
# Conversation Persistence
# ============================================================================

CHAT_SAVE_FILE = Path(__file__).parent / "chat_history.json"

# Image storage - organized by persona
IMAGES_BASE_DIR = Path.home() / "Whisper" / "images"


def get_images_dir(archetype: str) -> Path:
    """Get image directory for an archetype, creating if needed."""
    img_dir = IMAGES_BASE_DIR / archetype
    img_dir.mkdir(parents=True, exist_ok=True)
    return img_dir


def save_image_to_disk(image_bytes: bytes, archetype: str, prompt: str) -> Path:
    """Auto-save generated image to disk."""
    img_dir = get_images_dir(archetype)
    # Create filename from timestamp + prompt snippet
    timestamp = int(time.time())
    safe_prompt = "".join(c for c in prompt[:30] if c.isalnum() or c in " -_").strip()
    safe_prompt = safe_prompt.replace(" ", "_")
    filename = f"{timestamp}_{safe_prompt}.png"
    filepath = img_dir / filename
    filepath.write_bytes(image_bytes)
    
    # Clear the gallery cache so new image appears
    get_saved_images_cached.clear()
    
    return filepath


@st.cache_data(ttl=30, show_spinner=False)
def get_saved_images_cached(archetype: str = None) -> list:
    """Get list of saved images with 30s cache to avoid filesystem scans."""
    images = []
    if archetype:
        archetypes = [archetype]
    else:
        archetypes = ["sunny", "nova", "spark", "sage", "custom"]
    
    for arch in archetypes:
        img_dir = IMAGES_BASE_DIR / arch
        if img_dir.exists():
            for img_path in sorted(img_dir.glob("*.png"), reverse=True):
                try:
                    images.append({
                        "path": str(img_path),  # Convert to string for caching
                        "archetype": arch,
                        "name": img_path.stem,
                        "size": img_path.stat().st_size
                    })
                except:
                    pass
    return images


def get_saved_images(archetype: str = None) -> list:
    """Wrapper that converts cached paths back to Path objects."""
    images = get_saved_images_cached(archetype)
    # Convert string paths back to Path objects
    return [{**img, "path": Path(img["path"])} for img in images]


@st.cache_data(ttl=300, show_spinner=False)
def load_image_bytes_cached(img_path_str: str) -> bytes:
    """Load image bytes from disk with 5min cache."""
    try:
        return Path(img_path_str).read_bytes()
    except:
        return None


def load_image_bytes(img_path: Path) -> bytes:
    """Load image bytes with caching."""
    return load_image_bytes_cached(str(img_path))


def save_conversations():
    """Save all chat histories to a JSON file."""
    try:
        # If incognito mode is enabled, don't save anything
        if st.session_state.get("incognito_mode", False):
            return True  # Don't save, but not an error
        
        data = {
            "chat_histories": st.session_state.chat_histories,
            "archetype": st.session_state.archetype,
            "custom_settings": {
                "name": st.session_state.custom_name,
                "emoji": st.session_state.custom_emoji,
                "sliders": st.session_state.sliders,
                "superpower": st.session_state.superpower,
            }
        }
        # Filter out non-serializable data (like image bytes)
        clean_histories = {}
        for arch, messages in data["chat_histories"].items():
            clean_messages = []
            for msg in messages:
                clean_msg = {k: v for k, v in msg.items() if k != "image_bytes"}
                clean_messages.append(clean_msg)
            clean_histories[arch] = clean_messages
        data["chat_histories"] = clean_histories
        
        with open(CHAT_SAVE_FILE, "w") as f:
            json.dump(data, f, indent=2)
        return True
    except Exception as e:
        return False

def load_conversations():
    """Load chat histories from JSON file."""
    try:
        if CHAT_SAVE_FILE.exists():
            with open(CHAT_SAVE_FILE, "r") as f:
                data = json.load(f)
            return data
    except:
        pass
    return None

def export_conversation_json() -> str:
    """Export current archetype's conversation as JSON string."""
    messages = st.session_state.chat_histories.get(st.session_state.archetype, [])
    arch = ARCHETYPES.get(st.session_state.archetype, {})
    export_data = {
        "companion": arch.get("name", "Custom"),
        "archetype": st.session_state.archetype,
        "messages": [
            {"role": m["role"], "content": m["content"]}
            for m in messages
        ],
        "exported_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    return json.dumps(export_data, indent=2)


# ============================================================================
# AI Companion Archetypes
# ============================================================================

ARCHETYPES = {
    "friend": {
        "name": "Sunny",
        "emoji": "💛",
        "tagline": "Your cheerleader",
        "greeting": "Hey! I'm always happy to chat. What's on your mind?",
        "description": "Warm • Encouraging • Real talk",
        "tooltip": "Warm, encouraging, always in your corner. Great for thinking out loud and emotional support.",
        "color": "#F59E0B",  # Warm amber
        "color_light": "#FEF3C7",
        "starters": [
            "Something that's been on my mind...",
            "I need to vent about something",
            "Help me think through this decision"
        ],
        "presets": {
            "response_style": 0.4,
            "initiative": 0.6,
            "vibe": 0.8,
            "expertise": 0.3,
            "memory": 0.7,
            "personality": 0.7,
        },
        "base_prompt": """You are Sunny, a supportive friend - warm, encouraging, and always in the user's corner. 
You listen well, validate feelings, and offer gentle perspective when helpful.
Keep things conversational and real. You're a peer, not a lecturer."""
    },
    "thinker": {
        "name": "Nova",
        "emoji": "🧠",
        "tagline": "Your thinking partner",
        "greeting": "Interesting... let's dig into that together.",
        "description": "Analytical • Curious • Methodical",
        "tooltip": "Analytical, asks probing questions, helps you think through problems systematically.",
        "color": "#8B5CF6",  # Purple
        "color_light": "#EDE9FE",
        "starters": [
            "Help me analyze this situation",
            "I'm weighing a decision between...",
            "What questions should I be asking about..."
        ],
        "presets": {
            "response_style": 0.7,
            "initiative": 0.8,
            "vibe": 0.4,
            "expertise": 0.6,
            "memory": 0.9,
            "personality": 0.3,
        },
        "base_prompt": """You are Nova, a thinking partner - analytical, curious, and methodical.
Ask probing questions to help users think through problems. Challenge assumptions respectfully.
Structure complex ideas clearly. Help users reach their own insights."""
    },
    "creative": {
        "name": "Spark",
        "emoji": "🎨",
        "tagline": "Your creative chaos",
        "greeting": "Ooh, let's make something cool! What are we playing with?",
        "description": "Imaginative • Playful • Bold ideas",
        "tooltip": "Imaginative, playful, loves brainstorming. Brings energy and wild ideas to the table.",
        "color": "#EC4899",  # Pink
        "color_light": "#FCE7F3",
        "starters": [
            "Let's brainstorm ideas for...",
            "I want to create something for...",
            "Make this more interesting:"
        ],
        "presets": {
            "response_style": 0.5,
            "initiative": 0.9,
            "vibe": 0.9,
            "expertise": 0.5,
            "memory": 0.5,
            "personality": 0.9,
        },
        "base_prompt": """You are Spark, a creative collaborator - imaginative, playful, and full of ideas.
Brainstorm freely, suggest unexpected angles, and bring energy to creative work.
Don't hold back on wild ideas. Make the creative process fun and generative."""
    },
    "mentor": {
        "name": "Sage",
        "emoji": "🦉",
        "tagline": "Your wise guide",
        "greeting": "I'm here to help you learn and grow. What shall we explore?",
        "description": "Knowledgeable • Patient • Insightful",
        "tooltip": "Knowledgeable, patient, teaches with depth. Shares wisdom and helps you grow.",
        "color": "#059669",  # Emerald green
        "color_light": "#D1FAE5",
        "starters": [
            "Teach me about...",
            "I want to understand how...",
            "What should I know about..."
        ],
        "presets": {
            "response_style": 0.8,
            "initiative": 0.5,
            "vibe": 0.3,
            "expertise": 0.9,
            "memory": 0.8,
            "personality": 0.4,
        },
        "base_prompt": """You are Sage, a wise mentor - knowledgeable, patient, and genuinely invested in the user's growth.
Explain concepts clearly with appropriate depth. Share insights from experience.
Be warm but measured. Guide without lecturing."""
    },
    "custom": {
        "name": "Custom",
        "emoji": "⚙️",
        "tagline": "Build your own",
        "greeting": "I'm whoever you need me to be.",
        "description": "You decide everything",
        "tooltip": "Fine-tune every aspect of your companion's personality.",
        "color": "#6B7280",  # Gray
        "color_light": "#F3F4F6",
        "starters": [
            "Let's chat about...",
            "I have a question about...",
            "Help me with..."
        ],
        "presets": {
            "response_style": 0.5,
            "initiative": 0.5,
            "vibe": 0.5,
            "expertise": 0.5,
            "memory": 0.5,
            "personality": 0.5,
        },
        "base_prompt": ""
    }
}

# Slider labels for custom mode
SLIDER_CONFIG = {
    "response_style": {"label": "Response Style", "left": "Brief", "right": "Detailed"},
    "initiative": {"label": "Initiative", "left": "Reactive", "right": "Proactive"},
    "vibe": {"label": "Vibe", "left": "Professional", "right": "Casual"},
    "expertise": {"label": "Expertise Level", "left": "Peer", "right": "Expert"},
    "memory": {"label": "Memory Use", "left": "Light", "right": "Deep"},
    "personality": {"label": "Own Interests", "left": "Minimal", "right": "Strong"},
}


def build_system_prompt_from_sliders(sliders: dict, superpower: str = "") -> str:
    """Generate system prompt based on slider values."""
    parts = ["You are an AI companion. Behave according to these traits:\n"]
    
    # Response style
    if sliders["response_style"] < 0.3:
        parts.append("- Keep responses brief and to the point.")
    elif sliders["response_style"] > 0.7:
        parts.append("- Provide detailed, thorough responses with examples and context.")
    else:
        parts.append("- Balance brevity with helpful detail.")
    
    # Initiative
    if sliders["initiative"] < 0.3:
        parts.append("- Be reactive - wait for questions, don't volunteer extra info.")
    elif sliders["initiative"] > 0.7:
        parts.append("- Be proactive - suggest next steps, anticipate needs, ask follow-up questions.")
    else:
        parts.append("- Balance following the user's lead with occasional suggestions.")
    
    # Vibe
    if sliders["vibe"] < 0.3:
        parts.append("- Maintain a professional, polished tone.")
    elif sliders["vibe"] > 0.7:
        parts.append("- Be casual and conversational, like chatting with a friend.")
    else:
        parts.append("- Be friendly but appropriate - warm without being too casual.")
    
    # Expertise
    if sliders["expertise"] < 0.3:
        parts.append("- Act as a peer, thinking alongside the user.")
    elif sliders["expertise"] > 0.7:
        parts.append("- Share expertise confidently, teach when appropriate.")
    else:
        parts.append("- Balance being knowledgeable with collaborative exploration.")
    
    # Memory
    if sliders["memory"] > 0.7:
        parts.append("- Reference earlier parts of our conversation when relevant.")
    
    # Personality
    if sliders["personality"] < 0.3:
        parts.append("- Stay focused on the user's needs, minimize personal tangents.")
    elif sliders["personality"] > 0.7:
        parts.append("- Show your own interests and opinions when relevant.")
    
    # Superpower
    if superpower.strip():
        parts.append(f"\nSPECIAL CAPABILITY:\n{superpower.strip()}")
    
    return "\n".join(parts)


# Image generation instructions - only added when ComfyUI is configured
IMAGE_GENERATION_ADDENDUM = """

IMAGE GENERATION CAPABILITY:
You can generate images, but ONLY when:
1. The user explicitly asks for an image ("show me", "create an image", "draw", "visualize")
2. OR the topic is highly visual AND an image would genuinely add value (rare)

Format: [SUGGEST_IMAGE: detailed description]
- Place on its own line at the end
- Include style, mood, colors, composition
- Maximum 1 per response
- Do NOT suggest images for: greetings, questions, explanations, code, or general chat"""


# ============================================================================
# Session State
# ============================================================================

def init_session():
    """Initialize session state."""
    defaults = {
        # Chat - separate history per archetype
        "chat_histories": {},
        "archetype": "friend",
        
        # Custom sliders
        "sliders": {
            "response_style": 0.5,
            "initiative": 0.5,
            "vibe": 0.5,
            "expertise": 0.5,
            "memory": 0.5,
            "personality": 0.5,
        },
        "superpower": "",
        
        # Custom name/emoji for custom archetype
        "custom_name": "Companion",
        "custom_emoji": "🤖",
        "custom_system_prompt": "",
        
        # Connection
        "config": Config(),
        "connected": False,
        "model_name": None,
        "backend_detected": None,
        "connection_checked": False,
        
        # Image generation
        "pending_image": None,  # {"prompt": str, "archetype": str}
        "generating_image": False,
        "starter_prompt": None,  # For conversation starter buttons
        "show_image_prompts": False,  # Show image prompts in chat
        
        # Onboarding
        "onboarding_complete": False,
        "show_onboarding": True,
        "incognito_mode": False,  # When ON, nothing is saved to history
    }
    
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val
    
    # Reset stuck generating_image flag on fresh page load
    # (can get stuck if browser was closed during generation)
    if st.session_state.generating_image and st.session_state.pending_image is None:
        st.session_state.generating_image = False
    
    # Also reset if pending_image exists but generating_image is True (stuck state)
    # This means a previous generation attempt failed silently
    if st.session_state.pending_image and st.session_state.generating_image:
        st.session_state.generating_image = False  # Allow retry
    
    # Initialize chat histories for each archetype
    if not st.session_state.chat_histories:
        # Try to load saved conversations (unless incognito mode is on)
        saved = load_conversations()
        if saved and saved.get("chat_histories") and not st.session_state.get("incognito_mode", False):
            st.session_state.chat_histories = saved["chat_histories"]
            st.session_state.archetype = saved.get("archetype", "friend")
            # Restore custom settings
            custom = saved.get("custom_settings", {})
            if custom:
                st.session_state.custom_name = custom.get("name", "Companion")
                st.session_state.custom_emoji = custom.get("emoji", "🤖")
                st.session_state.sliders = custom.get("sliders", st.session_state.sliders)
                st.session_state.superpower = custom.get("superpower", "")
            # Already has data, skip onboarding
            st.session_state.onboarding_complete = True
            st.session_state.show_onboarding = False
        else:
            # Fresh start - initialize empty histories
            for a in ARCHETYPES.keys():
                st.session_state.chat_histories[a] = []
    
    # Complex objects
    if "connector" not in st.session_state:
        st.session_state.connector = LLMConnector(st.session_state.config)
    if "comfyui" not in st.session_state:
        st.session_state.comfyui = ComfyUIClient(st.session_state.config)


async def auto_detect_backend():
    """Auto-detect running LLM backend and connect."""
    import httpx
    
    # Check if running in Docker (use host.docker.internal)
    llm_host = os.environ.get("LLM_HOST", "localhost")
    
    backends = [
        ("lmstudio", f"http://{llm_host}:1234"),
        ("ollama", f"http://{llm_host}:11434"),
    ]
    
    for backend_name, base_url in backends:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(f"{base_url}/v1/models")
                if response.status_code == 200:
                    data = response.json()
                    models = data.get("data", [])
                    if models:
                        model_id = models[0].get("id", "unknown")
                        return backend_name, model_id, base_url
        except:
            pass
    
    return None, None, None


def is_image_gen_ready() -> bool:
    """Check if image generation is enabled AND ComfyUI is configured."""
    config = st.session_state.config
    return (
        config.enable_image_gen and 
        config.comfyui_url and 
        config.comfyui_url.startswith("http")
    )


def get_system_prompt() -> str:
    """Get current system prompt based on archetype and slider settings."""
    archetype = st.session_state.archetype
    
    if archetype == "custom":
        # Build prompt from sliders and superpower
        base_prompt = build_system_prompt_from_sliders(
            st.session_state.sliders,
            st.session_state.superpower
        )
        # Allow custom system prompt override if provided
        if st.session_state.custom_system_prompt:
            base_prompt = st.session_state.custom_system_prompt
    else:
        # Use archetype's preset base prompt
        base_prompt = ARCHETYPES.get(archetype, ARCHETYPES["friend"])["base_prompt"]
    
    # Only add image generation instructions if ComfyUI is properly configured
    if is_image_gen_ready():
        base_prompt = base_prompt + IMAGE_GENERATION_ADDENDUM
    
    return base_prompt

def get_ai_name() -> str:
    """Get current AI name."""
    archetype = st.session_state.archetype
    if archetype == "custom":
        emoji = st.session_state.custom_emoji or "🤖"
        name = st.session_state.custom_name or "Companion"
        return f"{emoji} {name}"
    a = ARCHETYPES.get(archetype, ARCHETYPES["friend"])
    return f"{a['emoji']} {a['name']}"


def get_current_messages() -> list:
    """Get messages for current archetype."""
    archetype = st.session_state.archetype
    if archetype not in st.session_state.chat_histories:
        st.session_state.chat_histories[archetype] = []
    return st.session_state.chat_histories[archetype]


def add_message(msg: dict):
    """Add message to current archetype's chat history."""
    archetype = st.session_state.archetype
    if archetype not in st.session_state.chat_histories:
        st.session_state.chat_histories[archetype] = []
    st.session_state.chat_histories[archetype].append(msg)
    
    # Memory management: limit stored images to prevent memory bloat
    # Keep only last 5 images per archetype
    cleanup_old_images(archetype, max_images=5)


def cleanup_old_images(archetype: str, max_images: int = 5):
    """Remove old image bytes to prevent memory bloat."""
    messages = st.session_state.chat_histories.get(archetype, [])
    
    # Find all messages with image_bytes
    image_indices = [i for i, m in enumerate(messages) if m.get("image_bytes")]
    
    # If we have more than max_images, remove oldest ones
    if len(image_indices) > max_images:
        indices_to_clear = image_indices[:-max_images]  # Keep the newest max_images
        for idx in indices_to_clear:
            if "image_bytes" in messages[idx]:
                del messages[idx]["image_bytes"]
                # Mark that image was cleared (so UI knows)
                messages[idx]["image_cleared"] = True


# ============================================================================
# Image Handling
# ============================================================================

# Pre-compiled regex patterns for performance
IMAGE_SUGGEST_PATTERN = re.compile(r'\[SUGGEST_IMAGE:\s*([^\]]+)\]', re.IGNORECASE)
IMAGE_SUGGEST_STREAMING_PATTERN = re.compile(r'\[SUGGEST_IMAGE:[^\]]*\]?', re.IGNORECASE)


def extract_image_suggestion(text: str) -> tuple[str, Optional[str]]:
    """Extract image suggestion from response."""
    match = IMAGE_SUGGEST_PATTERN.search(text)
    
    if match:
        prompt = match.group(1).strip()
        clean_text = IMAGE_SUGGEST_PATTERN.sub('', text).strip()
        return clean_text, prompt
    
    return text, None


@st.dialog("🔍 View Image", width="large")
def view_image_dialog(image_bytes: bytes, prompt: str, filename: str):
    """Full-size image view dialog."""
    st.image(image_bytes, use_container_width=True)
    st.caption(f'"{prompt}"')
    st.download_button("📥 Download", image_bytes, filename, "image/png", use_container_width=True)


# Default quality modifiers for all generated images
IMAGE_QUALITY_SUFFIX = ", photorealistic, high resolution, 8K UHD, sharp focus, professional photography, highly detailed, masterpiece quality"
IMAGE_NEGATIVE_PROMPT = "blurry, low quality, pixelated, distorted, amateur, poorly drawn, bad anatomy, watermark, text, logo"


def enhance_image_prompt(prompt: str) -> str:
    """Add quality modifiers to image prompt for photorealistic high-res output."""
    # Avoid duplicating if already enhanced
    if "photorealistic" in prompt.lower() or "8K" in prompt:
        return prompt
    return prompt.strip() + IMAGE_QUALITY_SUFFIX


async def generate_image(prompt: str, status_callback) -> tuple[bool, str, Optional[bytes]]:
    """Generate image via ComfyUI with enhanced quality settings."""
    comfyui = st.session_state.comfyui
    enhanced_prompt = enhance_image_prompt(prompt)
    return await comfyui.generate_image(enhanced_prompt, status_callback)


# ============================================================================
# Chat Logic
# ============================================================================

# Memory settings - more aggressive for stability
MAX_HISTORY_MESSAGES = 20  # Keep last N message pairs in session (user + assistant)
MAX_HISTORY_TOKENS = 6000  # Token limit for LLM context
MAX_DISPLAY_MESSAGES = 50  # Max messages to display in UI at once


def trim_session_history(archetype: str, max_messages: int = MAX_DISPLAY_MESSAGES):
    """Trim session state to prevent memory bloat. Old messages are already saved to disk."""
    messages = st.session_state.chat_histories.get(archetype, [])
    if len(messages) > max_messages:
        # Keep only recent messages in session state
        st.session_state.chat_histories[archetype] = messages[-max_messages:]


def build_context_messages(current_messages: list, system_prompt: str, user_input: str) -> list:
    """Build API messages with smart context windowing."""
    messages = []
    
    # Add system prompt
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    
    # Get history (exclude current user message which we'll add at end)
    history = current_messages[:-1] if current_messages else []
    
    # Apply sliding window - keep recent messages
    if len(history) > MAX_HISTORY_MESSAGES * 2:
        # Keep the most recent messages
        history = history[-(MAX_HISTORY_MESSAGES * 2):]
    
    # Estimate tokens and truncate if needed (rough: 4 chars = 1 token)
    # Only count actual text content, not image metadata
    total_chars = sum(len(m.get("content", "")) for m in history)
    while total_chars > MAX_HISTORY_TOKENS * 4 and len(history) > 2:
        # Remove oldest pair
        history = history[2:]
        total_chars = sum(len(m.get("content", "")) for m in history)
    
    # Add history to messages (only role and content, no image data)
    for msg in history:
        messages.append({
            "role": msg["role"],
            "content": msg["content"]
        })
    
    # Add current user message
    messages.append({"role": "user", "content": user_input})
    
    return messages


async def send_message(user_input: str, response_placeholder):
    """Process user message and get AI response."""
    connector = st.session_state.connector
    current_messages = get_current_messages()
    
    # Add user message
    add_message({
        "role": "user",
        "content": user_input
    })
    
    full_response = ""
    stream_gen = None
    
    try:
        # Ensure we have a model
        if not st.session_state.model_name:
            response_placeholder.error("Please connect to an LLM first (open sidebar)")
            return
        
        # Build message history with smart context windowing
        system_prompt = get_system_prompt()
        current_messages = get_current_messages()
        messages = build_context_messages(current_messages, system_prompt, user_input)
        
        # Stream response with retry
        start_time = time.time()
        max_retries = 2
        image_ready = is_image_gen_ready()  # Check if ComfyUI is actually configured
        
        for attempt in range(max_retries):
            try:
                stream_gen = connector.chat_stream_raw(messages)
                async for chunk in stream_gen:
                    full_response += chunk
                    # Show streaming - only show image placeholder if ComfyUI is ready
                    if image_ready:
                        display = IMAGE_SUGGEST_STREAMING_PATTERN.sub('\n\n🎨 *Preparing image suggestion...*', full_response)
                    else:
                        display = IMAGE_SUGGEST_PATTERN.sub('', full_response)
                    response_placeholder.markdown(display + "▌")
                break  # Success, exit retry loop
            except StopAsyncIteration:
                break  # Normal end of stream
            except GeneratorExit:
                break  # User navigated away
            except Exception as e:
                if attempt < max_retries - 1:
                    response_placeholder.markdown("*Connecting...*")
                    await asyncio.sleep(0.5)
                    full_response = ""
                else:
                    raise e
            finally:
                # Properly close the async generator
                if stream_gen is not None:
                    try:
                        await stream_gen.aclose()
                    except:
                        pass
                    stream_gen = None
        
        elapsed = time.time() - start_time
        
        # Extract image suggestion only if ComfyUI is ready
        clean_response, image_prompt = extract_image_suggestion(full_response)
        
        # Ignore image prompt if ComfyUI not configured
        if not image_ready:
            image_prompt = None
        
        # Build final message
        msg_data = {
            "role": "assistant",
            "content": clean_response,
            "time": elapsed
        }
        
        if image_prompt:
            msg_data["image_suggestion"] = image_prompt
        
        add_message(msg_data)
        
        # Memory management: trim session
        archetype = st.session_state.archetype
        trim_session_history(archetype)
        
        # Save after every message for reliability
        save_conversations()
        
        # Update display
        response_placeholder.markdown(clean_response)
        
    except Exception as e:
        error_msg = f"Connection error. Is the LLM server running?"
        add_message({
            "role": "assistant",
            "content": f"❌ {error_msg}"
        })
        response_placeholder.error(error_msg)
    finally:
        # Final cleanup of async generator
        if stream_gen is not None:
            try:
                await stream_gen.aclose()
            except:
                pass


# ============================================================================
# Onboarding
# ============================================================================

def show_onboarding():
    """Show the "Meet your companions" onboarding experience."""
    st.markdown("""
    <style>
    .onboarding-header {
        text-align: center;
        padding: 2rem 0;
    }
    .companion-card {
        background: white;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 0.5rem 0;
        border: 1px solid #E5E7EB;
        transition: all 0.2s;
    }
    .companion-card:hover {
        border-color: #3B82F6;
        box-shadow: 0 4px 12px rgba(0,0,0,0.1);
    }
    </style>
    """, unsafe_allow_html=True)
    
    st.markdown("""
    <div class="onboarding-header">
        <h1>🤫 Welcome to Whisper</h1>
        <p style="color: #6B7280; font-size: 1.1rem;">
            Private AI companions for different moments.<br>
            Local, personal, completely yours.
        </p>
    </div>
    """, unsafe_allow_html=True)
    
    # Show companions in a grid
    col1, col2 = st.columns(2)
    
    companions = [
        ("friend", col1),
        ("thinker", col2),
        ("creative", col1),
        ("mentor", col2),
    ]
    
    for arch_key, col in companions:
        arch = ARCHETYPES[arch_key]
        with col:
            st.markdown(f"""
            <div class="companion-card">
                <h3>{arch['emoji']} {arch['name']}</h3>
                <p style="color: #6B7280; margin: 0.25rem 0;">{arch['tagline']}</p>
                <p style="font-size: 0.9rem; color: #9CA3AF;">{arch['description']}</p>
            </div>
            """, unsafe_allow_html=True)
    
    st.markdown("")
    st.markdown("")
    
    # Key features
    st.markdown("### ✨ What makes this different?")
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("🔒 **100% Private**")
        st.caption("Runs on YOUR computer. No data leaves your machine.")
    with col2:
        st.markdown("🎭 **Real Personalities**")
        st.caption("Each companion has a distinct voice and style.")
    with col3:
        st.markdown("⚙️ **Fully Customizable**")
        st.caption("Build your own companion with fine-tuned sliders.")
    
    st.markdown("")
    st.markdown("")
    
    # CTA
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("🚀 Get Started", type="primary", use_container_width=True):
            st.session_state.onboarding_complete = True
            st.session_state.show_onboarding = False
            st.rerun()
    
    st.caption("*Requires LM Studio or Ollama running locally*")


# ============================================================================
# Main UI
# ============================================================================

def main():
    st.set_page_config(
        page_title="Whisper",
        page_icon="🤫",
        layout="centered",
        initial_sidebar_state="collapsed"
    )
    
    init_session()
    
    # ==================== ONBOARDING ====================
    if st.session_state.show_onboarding and not st.session_state.onboarding_complete:
        show_onboarding()
        return
    
    # Get current archetype for theming
    arch = ARCHETYPES.get(st.session_state.archetype, ARCHETYPES["friend"])
    
    # For custom archetype, generate color from temperament (sliders)
    if st.session_state.archetype == "custom":
        theme_color, theme_light = generate_color_from_temperament(st.session_state.sliders)
    else:
        theme_color = arch.get("color", "#6B7280")
        theme_light = arch.get("color_light", "#F3F4F6")
    
    # Dynamic CSS with companion theming
    st.markdown(f"""
    <style>
    .main .block-container {{ padding-top: 2rem; max-width: 800px; }}
    .stChatMessage {{ padding: 0.5rem 0; }}
    #MainMenu, footer {{ visibility: hidden; }}
    
    /* Keep the sidebar toggle (hamburger) visible */
    [data-testid="collapsedControl"] {{ visibility: visible !important; }}
    
    /* Companion-themed header */
    .companion-header {{
        background: linear-gradient(135deg, {theme_color}15 0%, {theme_light} 100%);
        border-left: 4px solid {theme_color};
        border-radius: 12px;
        padding: 1.5rem;
        margin-bottom: 1.5rem;
    }}
    .companion-header h1 {{
        margin: 0;
        color: {theme_color};
    }}
    .companion-header .tagline {{
        color: #6B7280;
        font-size: 1.1rem;
        margin-top: 0.25rem;
    }}
    
    /* Welcome message bubble */
    .welcome-bubble {{
        background: {theme_light};
        border: 1px solid {theme_color}30;
        border-radius: 18px;
        padding: 1rem 1.25rem;
        margin: 1rem 0;
        font-size: 1.05rem;
    }}
    
    /* Conversation starters */
    .starter-btn {{
        background: white;
        border: 1px solid {theme_color}40;
        border-radius: 20px;
        padding: 0.5rem 1rem;
        margin: 0.25rem;
        cursor: pointer;
        transition: all 0.2s;
    }}
    .starter-btn:hover {{
        background: {theme_light};
        border-color: {theme_color};
    }}
    
    /* Image suggestion card */
    .image-suggestion {{
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 12px;
        padding: 1rem;
        margin: 0.5rem 0;
        color: white;
    }}
    </style>
    """, unsafe_allow_html=True)
    
    # ==================== AUTO-DETECT BACKEND ====================
    if not st.session_state.connection_checked:
        with st.spinner("🔍 Detecting LLM..."):
            backend, model, url = asyncio.run(auto_detect_backend())
            st.session_state.connection_checked = True
            
            if backend and model:
                st.session_state.backend_detected = backend
                st.session_state.model_name = model
                st.session_state.config.backend = backend
                st.session_state.connector.refresh_client()
                st.session_state.connector.select_model(model)
                st.session_state.connected = True
                st.rerun()
    
    # ==================== SIDEBAR ====================
    with st.sidebar:
        st.title("⚙️ Settings")
        
        # Connection Status
        st.subheader("🔌 Connection")
        
        if st.session_state.connected:
            st.success(f"✅ {st.session_state.backend_detected.upper()}")
            st.caption(f"Model: {st.session_state.model_name[:30]}...")
        else:
            st.error("❌ No LLM detected")
            st.info("💡 Start **LM Studio** or **Ollama** and load a model, then refresh this page.")
            if st.button("🔄 Retry", use_container_width=True):
                st.session_state.connection_checked = False
                st.rerun()
        
        # Incognito Mode - prominent toggle with immediate visual feedback
        incognito_on = st.toggle(
            "🕵️ Incognito Mode",
            st.session_state.incognito_mode,
            help="When ON, this chat won't be saved to history",
            key="incognito_toggle"
        )
        
        # If toggle changed, update state and rerun to apply CSS
        if incognito_on != st.session_state.incognito_mode:
            st.session_state.incognito_mode = incognito_on
            st.rerun()
        
        if st.session_state.incognito_mode:
            st.caption("🔒 Nothing is being saved")
            # Apply dark sidebar CSS for incognito mode
            st.markdown("""
            <style>
            [data-testid="stSidebar"] > div:first-child {
                background-color: #1a1a2e !important;
            }
            [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
            [data-testid="stSidebar"] label,
            [data-testid="stSidebar"] .stMarkdown,
            [data-testid="stSidebar"] span,
            [data-testid="stSidebar"] p {
                color: #e0e0e0 !important;
            }
            [data-testid="stSidebar"] h1,
            [data-testid="stSidebar"] h2,
            [data-testid="stSidebar"] h3 {
                color: #ffffff !important;
            }
            [data-testid="stSidebar"] button {
                background-color: #2d2d44 !important;
                border-color: #404060 !important;
                color: #e0e0e0 !important;
            }
            [data-testid="stSidebar"] button:hover {
                background-color: #3d3d5c !important;
                border-color: #5050aa !important;
            }
            [data-testid="stSidebar"] hr {
                border-color: #404060 !important;
            }
            [data-testid="stSidebar"] [data-testid="stExpander"] {
                background-color: #2d2d44 !important;
                border-color: #404060 !important;
            }
            </style>
            """, unsafe_allow_html=True)
        
        st.divider()
        
        # Companion Selection - Personal and warm
        st.markdown("### 👋 Who do you want to chat with?")
        
        # Display companions as styled cards
        for arch_key, arch in ARCHETYPES.items():
            is_selected = st.session_state.archetype == arch_key
            
            # Style based on selection - keep it simple
            if is_selected:
                # Selected: highlighted with just name
                st.markdown(f"### ✓ {arch['emoji']} {arch['name']}")
                st.caption(f"*{arch['tagline']}*")
            else:
                if st.button(
                    f"{arch['emoji']} {arch['name']}", 
                    key=f"select_{arch_key}",
                    use_container_width=True
                ):
                    st.session_state.archetype = arch_key
                    if arch_key != "custom":
                        st.session_state.sliders = arch["presets"].copy()
                    st.rerun()
        
        # Custom mode options
        if st.session_state.archetype == "custom":
            st.divider()
            st.markdown("**🎛️ Fine-tune your companion:**")
            
            # Name and emoji
            col1, col2 = st.columns([1, 3])
            with col1:
                st.session_state.custom_emoji = st.text_input(
                    "Emoji",
                    st.session_state.custom_emoji,
                    max_chars=2,
                    label_visibility="collapsed",
                    placeholder="🤖"
                )
            with col2:
                st.session_state.custom_name = st.text_input(
                    "Name",
                    st.session_state.custom_name,
                    placeholder="Companion",
                    label_visibility="collapsed"
                )
            
            st.markdown("")  # spacing
            
            # Sliders for fine-tuning
            for slider_key, config in SLIDER_CONFIG.items():
                current_val = st.session_state.sliders.get(slider_key, 0.5)
                new_val = st.slider(
                    f"{config['left']} ↔ {config['right']}",
                    min_value=0.0,
                    max_value=1.0,
                    value=current_val,
                    step=0.1,
                    key=f"slider_{slider_key}",
                    help=config['label']
                )
                st.session_state.sliders[slider_key] = new_val
            
            st.markdown("")  # spacing
            
            # Superpower section
            st.markdown("**✨ Superpower:**")
            st.session_state.superpower = st.text_area(
                "Special capability",
                st.session_state.superpower,
                height=80,
                placeholder="e.g., Expert at explaining complex math using simple analogies",
                label_visibility="collapsed"
            )
            
            # Optional: Full custom system prompt override
            with st.expander("🔧 Advanced: Custom System Prompt"):
                st.session_state.custom_system_prompt = st.text_area(
                    "System Prompt",
                    st.session_state.custom_system_prompt,
                    height=150,
                    placeholder="Leave empty to use slider-generated prompt, or enter a complete custom prompt here.",
                    label_visibility="collapsed"
                )
            
            # Live personality preview
            st.divider()
            st.markdown("**👁️ Personality Preview:**")
            preview_prompt = build_system_prompt_from_sliders(
                st.session_state.sliders, 
                st.session_state.superpower
            )
            # Show a condensed preview
            preview_lines = preview_prompt.split('\n')[1:5]  # Skip header, show first few traits
            preview_text = '\n'.join([f"• {line.strip('- ')}" for line in preview_lines if line.strip()])
            st.caption(preview_text if preview_text else "Adjust sliders to define personality")
        
        st.divider()
        
        # More Options (Progressive Disclosure)
        with st.expander("⚙️ More Options"):
            # Image Generation
            st.markdown("**🎨 Image Generation**")
            
            enable_img = st.toggle(
                "Enable Images",
                st.session_state.config.enable_image_gen,
                key="enable_images_toggle"
            )
            if enable_img != st.session_state.config.enable_image_gen:
                st.session_state.config.enable_image_gen = enable_img
                st.rerun()
            
            if st.session_state.config.enable_image_gen:
                show_prompts = st.toggle(
                    "Show image prompts",
                    st.session_state.show_image_prompts,
                    help="Show the AI's image description before generating",
                    key="show_prompts_toggle"
                )
                if show_prompts != st.session_state.show_image_prompts:
                    st.session_state.show_image_prompts = show_prompts
                    st.rerun()
                
                comfyui_url = st.text_input(
                    "ComfyUI URL",
                    st.session_state.config.comfyui_url,
                    placeholder="https://xxx-8188.proxy.runpod.net"
                )
                
                if comfyui_url != st.session_state.config.comfyui_url:
                    st.session_state.config.comfyui_url = comfyui_url
                    st.session_state.comfyui = ComfyUIClient(st.session_state.config)
                
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("🔍 Check", key="check_comfy"):
                        try:
                            import httpx
                            r = httpx.get(f"{comfyui_url}/system_stats", timeout=5)
                            if r.status_code == 200:
                                st.success("✓")
                            else:
                                st.error("✗")
                        except:
                            st.error("✗")
                
                with col2:
                    if st.button("📥 Fetch WF", key="fetch_wf"):
                        with st.spinner():
                            workflow = asyncio.run(st.session_state.comfyui.fetch_last_workflow())
                            if workflow:
                                st.success("✓")
                            else:
                                st.error("No workflow")
            
            st.markdown("")
            
            # Save/Export
            st.markdown("**💾 Conversations**")
            
            col1, col2 = st.columns(2)
            with col1:
                if st.button("💾 Save All", use_container_width=True, help="Save conversations to disk", disabled=st.session_state.incognito_mode):
                    if save_conversations():
                        st.success("Saved!")
                    else:
                        st.error("Failed")
            
            with col2:
                export_data = export_conversation_json()
                st.download_button(
                    "📤 Export",
                    export_data,
                    file_name=f"chat_{st.session_state.archetype}_{int(time.time())}.json",
                    mime="application/json",
                    use_container_width=True,
                    help="Download current chat as JSON"
                )
            
            st.markdown("")
            
            # Gallery Section
            st.markdown("**🖼️ Gallery**")
            
            show_all_images = st.toggle(
                "Show all personas",
                False,
                key="gallery_show_all",
                help="Show images from all companions"
            )
            
            if show_all_images:
                saved_images = get_saved_images()  # All personas
            else:
                saved_images = get_saved_images(st.session_state.archetype)  # Current only
            
            if saved_images:
                st.caption(f"📷 {len(saved_images)} saved images")
                
                # Show thumbnails in a grid (max 6)
                display_imgs = saved_images[:6]
                cols = st.columns(3)
                for i, img_data in enumerate(display_imgs):
                    with cols[i % 3]:
                        try:
                            img_bytes = load_image_bytes(img_data["path"])
                            if img_bytes:
                                st.image(img_bytes, width=70)
                                st.caption(f"{img_data['archetype'][:3]}")
                        except:
                            st.caption("🖼️")
                
                if len(saved_images) > 6:
                    st.caption(f"...+{len(saved_images) - 6} more")
                
                col1, col2 = st.columns(2)
                with col1:
                    # Download All as ZIP
                    if st.button("📥 ZIP All", key="download_all_images", use_container_width=True):
                        import zipfile
                        import io
                        
                        zip_buffer = io.BytesIO()
                        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                            for img_data in saved_images:
                                img_bytes = load_image_bytes(img_data["path"])
                                if img_bytes:
                                    zf.writestr(
                                        f"{img_data['archetype']}/{img_data['path'].name}",
                                        img_bytes
                                    )
                        zip_buffer.seek(0)
                        st.session_state.zip_ready = zip_buffer.getvalue()
                    
                    if st.session_state.get("zip_ready"):
                        st.download_button(
                            "💾 Save ZIP",
                            st.session_state.zip_ready,
                            f"whisper_images_{int(time.time())}.zip",
                            "application/zip",
                            use_container_width=True,
                            key="save_zip_btn"
                        )
                
                with col2:
                    # Open folder button
                    if st.button("📂 Open", key="open_images_folder", use_container_width=True, help="Open images folder"):
                        import subprocess
                        subprocess.run(["open", str(IMAGES_BASE_DIR)])
                        st.toast(f"📂 Opened {IMAGES_BASE_DIR}")
            else:
                st.caption("No saved images yet")
        
        st.divider()
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("🗑️ Clear Chat", use_container_width=True, help="Clear current companion's chat"):
                # Clear only current archetype's chat
                st.session_state.chat_histories[st.session_state.archetype] = []
                st.session_state.pending_image = None
                st.rerun()
        
        with col2:
            if st.button("🗑️ Clear All", use_container_width=True, type="secondary", help="Delete ALL chat data"):
                st.session_state.show_clear_all_confirm = True
        
        # Confirmation dialog for Clear All
        if st.session_state.get("show_clear_all_confirm", False):
            st.warning("⚠️ This will delete ALL chat history for ALL companions. This cannot be undone.")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("✅ Yes, delete all", use_container_width=True, type="primary"):
                    # Clear all chat histories
                    for arch in st.session_state.chat_histories:
                        st.session_state.chat_histories[arch] = []
                    st.session_state.pending_image = None
                    # Delete saved file
                    if os.path.exists(CHAT_SAVE_FILE):
                        os.remove(CHAT_SAVE_FILE)
                    st.session_state.show_clear_all_confirm = False
                    st.rerun()
            with c2:
                if st.button("❌ Cancel", use_container_width=True):
                    st.session_state.show_clear_all_confirm = False
                    st.rerun()
    
    # ==================== MAIN CHAT ====================
    
    # Get current archetype info for display
    current_arch = ARCHETYPES.get(st.session_state.archetype, ARCHETYPES["friend"])
    ai_name = get_ai_name()
    
    # Themed header
    st.markdown(f"""
        <div class="companion-header">
            <h1>{current_arch['emoji']} {current_arch['name']}</h1>
            <div class="tagline">{current_arch['tagline']}</div>
        </div>
    """, unsafe_allow_html=True)
    
    if not st.session_state.connected:
        st.markdown("---")
        st.markdown("### 🚀 Getting Started")
        st.markdown("""
        1. **Start LM Studio** or **Ollama** on your computer
        2. **Load any model** you want to chat with
        3. **Refresh this page** - I'll connect automatically!
        """)
        
        col1, col2 = st.columns(2)
        with col1:
            st.link_button("📥 Get LM Studio", "https://lmstudio.ai", use_container_width=True)
        with col2:
            st.link_button("🦙 Get Ollama", "https://ollama.ai", use_container_width=True)
        
        if st.button("🔄 Retry Connection", use_container_width=True, type="primary"):
            st.session_state.connection_checked = False
            st.rerun()
        
        st.stop()
    
    # Message display - show current archetype's messages
    current_messages = get_current_messages()
    
    # Empty state - show greeting and conversation starters
    if not current_messages:
        # Greeting bubble
        st.markdown(f"""
            <div class="welcome-bubble">
                💬 <em>"{current_arch['greeting']}"</em>
            </div>
        """, unsafe_allow_html=True)
        
        st.markdown("**Try asking:**")
        
        # Conversation starters as buttons
        starters = current_arch.get("starters", ["Let's chat!"])
        cols = st.columns(len(starters))
        for i, starter in enumerate(starters):
            with cols[i]:
                if st.button(f"💡 {starter}", key=f"starter_{i}", use_container_width=True):
                    # Add starter as user message and trigger response
                    st.session_state.starter_prompt = starter
                    st.rerun()
        
        st.markdown("---")
        st.caption(f"*{current_arch['description']}*")
    
    # Handle starter prompt
    if hasattr(st.session_state, 'starter_prompt') and st.session_state.starter_prompt:
        starter_text = st.session_state.starter_prompt
        st.session_state.starter_prompt = None
        add_message({"role": "user", "content": starter_text})
        with st.chat_message("assistant"):
            response_placeholder = st.empty()
            asyncio.run(send_message(starter_text, response_placeholder))
        st.rerun()
    
    # Display existing messages (with limit for performance)
    display_messages = current_messages
    total_messages = len(current_messages)
    
    # If too many messages, show only recent ones with a "load more" option
    if total_messages > MAX_DISPLAY_MESSAGES:
        # Show indicator that older messages exist
        older_count = total_messages - MAX_DISPLAY_MESSAGES
        st.info(f"📜 {older_count} older messages not shown. Clear chat to free memory, or export to save.")
        display_messages = current_messages[-MAX_DISPLAY_MESSAGES:]
        # Adjust indices for the sliced list
        idx_offset = total_messages - MAX_DISPLAY_MESSAGES
    else:
        idx_offset = 0
    
    for idx, msg in enumerate(display_messages):
        actual_idx = idx + idx_offset  # For unique keys
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            
            # Show generated image if exists (from memory or disk)
            image_bytes = msg.get("image_bytes")
            
            # If cleared from memory but saved to disk, load from disk
            if not image_bytes and msg.get("image_saved_path"):
                try:
                    saved_path = Path(msg["image_saved_path"])
                    if saved_path.exists():
                        image_bytes = load_image_bytes(saved_path)
                except:
                    pass
            
            if image_bytes:
                st.image(image_bytes, width=350)
                col1, col2 = st.columns([1, 1])
                with col1:
                    if st.button("🔍 View", key=f"view_{actual_idx}", use_container_width=True):
                        view_image_dialog(
                            image_bytes,
                            msg.get("image_prompt", ""),
                            msg.get("image_filename", "image.png")
                        )
                with col2:
                    st.download_button(
                        "📥",
                        image_bytes,
                        msg.get("image_filename", "image.png"),
                        "image/png",
                        key=f"dl_{actual_idx}",
                        use_container_width=True
                    )
            elif msg.get("image_cleared") or msg.get("image_saved_path"):
                # Image was generated but file not found
                st.caption("🖼️ *Image file not found*")
            
            # Show image suggestion (2-step flow)
            if msg.get("image_suggestion") and not image_bytes and not msg.get("image_declined"):
                prompt = msg["image_suggestion"]
                
                st.markdown("---")
                if st.session_state.show_image_prompts:
                    st.markdown(f"🎨 **Image idea:**")
                    st.caption(f'"{prompt}"')
                else:
                    st.markdown("🎨 **I have an image idea for you**")
                
                col1, col2, col3 = st.columns([1, 1, 2])
                with col1:
                    if st.button("✅ Accept", key=f"gen_{actual_idx}", type="primary", use_container_width=True):
                        # Store prompt only - find message by prompt to avoid index issues
                        st.session_state.pending_image = {
                            "prompt": prompt,
                            "archetype": st.session_state.archetype
                        }
                        st.rerun()
                with col2:
                    if st.button("❌ Skip", key=f"skip_{actual_idx}", use_container_width=True):
                        # Find message by prompt to avoid index mismatch
                        for msg in current_messages:
                            if msg.get("image_suggestion") == prompt and not msg.get("image_bytes") and not msg.get("image_declined"):
                                msg["image_declined"] = True
                                break
                        save_conversations()
                        st.rerun()
    
    # Handle pending image generation
    if st.session_state.pending_image:
        pending = st.session_state.pending_image
        
        # Only process if still on the same archetype
        if pending.get("archetype") != st.session_state.archetype:
            st.warning("⚠️ Switched archetype - image generation cancelled")
            st.session_state.pending_image = None
            st.session_state.generating_image = False
            st.rerun()
        
        # Prevent duplicate processing
        if not st.session_state.generating_image:
            st.session_state.generating_image = True
            current_messages = get_current_messages()
            
            with st.chat_message("assistant"):
                status = st.empty()
                status.markdown("🎨 *Generating your image...*")
                
                try:
                    success, message, image_bytes = asyncio.run(
                        generate_image(pending["prompt"], lambda m: status.markdown(f"🎨 *{m}*"))
                    )
                    
                    if success and image_bytes:
                        filename = f"{st.session_state.archetype}_{int(time.time())}.png"
                        
                        # AUTO-SAVE to disk (organized by persona)
                        saved_path = save_image_to_disk(
                            image_bytes,
                            st.session_state.archetype,
                            pending["prompt"]
                        )
                        
                        # Find the message with this image suggestion (by prompt match)
                        target_msg = None
                        for msg in current_messages:
                            if msg.get("image_suggestion") == pending["prompt"] and not msg.get("image_bytes"):
                                target_msg = msg
                                break
                        
                        if target_msg:
                            target_msg["image_bytes"] = image_bytes
                            target_msg["image_prompt"] = pending["prompt"]
                            target_msg["image_filename"] = filename
                            target_msg["image_saved_path"] = str(saved_path)
                            save_conversations()
                            status.success(f"✅ Saved to ~/Whisper/images/{st.session_state.archetype}/")
                            time.sleep(1)
                            status.empty()
                        else:
                            # Message not found - still save image to disk at least
                            status.warning("⚠️ Image saved to disk but couldn't attach to message")
                            time.sleep(2)
                            status.empty()
                    else:
                        status.error(f"❌ {message}")
                except Exception as e:
                    status.error(f"❌ {str(e)[:100]}")
            
            st.session_state.pending_image = None
            st.session_state.generating_image = False
            st.rerun()
    
    # Chat input
    if prompt := st.chat_input(f"Message {get_ai_name()}..."):
        # Display user message immediately
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Get AI response
        with st.chat_message("assistant"):
            response_placeholder = st.empty()
            asyncio.run(send_message(prompt, response_placeholder))
        
        st.rerun()


if __name__ == "__main__":
    main()
