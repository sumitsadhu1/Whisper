# 🤫 Whisper

**Private AI companions, running locally.** Different personalities for different moments — all on your machine, all yours.

![Python](https://img.shields.io/badge/Python-3.9+-blue)
![Streamlit](https://img.shields.io/badge/Streamlit-1.28+-red)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ What is this?

Whisper gives you **four distinct AI personalities** to chat with, each suited for different needs:

| Companion | Personality | Best For |
|-----------|-------------|----------|
| 💛 **Sunny** | Warm, encouraging, real talk | Venting, emotional support, thinking out loud |
| 🧠 **Nova** | Analytical, curious, methodical | Problem-solving, decisions, deep analysis |
| 🎨 **Spark** | Imaginative, playful, bold | Brainstorming, creative projects, wild ideas |
| 🦉 **Sage** | Knowledgeable, patient, wise | Learning, explanations, mentorship |
| ⚙️ **Custom** | You decide | Build your own with sliders |

### Why use this?

- 🔒 **100% Private** — Runs entirely on YOUR computer
- 🎭 **Real Personalities** — Not just prompts, actual behavioral differences
- ⚙️ **Fully Customizable** — Build your own companion with 6 personality sliders
- 🎨 **Optional Images** — Generate images via ComfyUI integration
- 💾 **Persistent** — Conversations are saved and restored

---

## 🚀 Quick Start

### Prerequisites
- **Python 3.9+** installed
- **[LM Studio](https://lmstudio.ai)** or **[Ollama](https://ollama.ai)** for local LLM

### Setting Up Your LLM

Whisper needs a local LLM running. Choose one:

#### Option A: LM Studio (Recommended for beginners)

1. Download [LM Studio](https://lmstudio.ai) for your OS
2. Open LM Studio → Search for a model (e.g., `llama-3.2-3b` or `mistral-7b`)
3. Click **Download** on the model
4. Go to **Local Server** tab (left sidebar)
5. Select your downloaded model and click **Start Server**
6. Keep LM Studio running — Whisper will auto-connect on port `1234`

#### Option B: Ollama (Lightweight, command-line)

1. Install [Ollama](https://ollama.ai)
2. Open Terminal and run:
   ```bash
   ollama pull llama3.2      # Download a model
   ollama serve              # Start the server
   ```
3. Keep Ollama running — Whisper will auto-connect on port `11434`

**Recommended models:** `llama3.2`, `mistral`, `phi3`, `gemma2` (3B-7B sizes work well)

---

### Installation

#### Option 1: Docker (Recommended)

```bash
git clone https://github.com/YOUR_USERNAME/whisper.git
cd whisper
docker-compose up
```

Open **http://localhost:8501** in your browser.

### Option 2: Mac/Linux

```bash
git clone https://github.com/YOUR_USERNAME/whisper.git
cd whisper
./install.sh   # One-time setup
./run.sh       # Start the app
```

### Option 3: Windows

```bash
git clone https://github.com/YOUR_USERNAME/whisper.git
cd whisper
install.bat    # One-time setup (double-click)
run.bat        # Start the app (double-click)
```

### First Run

1. **Start LM Studio** or **Ollama** and load any model
2. **Run the app** — it auto-detects your LLM
3. **Meet your companions** in the onboarding screen
4. **Start chatting!**

---

## 🎛️ Custom Companion

Build your own companion by adjusting these sliders:

| Slider | Range |
|--------|-------|
| **Response Style** | Brief ↔ Detailed |
| **Initiative** | Reactive ↔ Proactive |
| **Vibe** | Professional ↔ Casual |
| **Expertise** | Peer ↔ Expert |
| **Memory Use** | Light ↔ Deep |
| **Own Interests** | Minimal ↔ Strong |

Plus add a **Superpower** — a special capability like *"Expert at explaining complex math using cat analogies"*.

The companion's **color theme** automatically reflects their temperament!

---

## 🎨 Image Generation (Optional)

Whisper can generate images via [ComfyUI](https://github.com/comfyanonymous/ComfyUI):

1. Enable in **Sidebar → More Options → Image Generation**
2. Enter your ComfyUI URL (local or RunPod)
3. Click **Fetch WF** to use your last workflow
4. Companions will suggest images when appropriate

---

## 📁 Project Structure

```
whisper/
├── app.py              # Main application
├── src/
│   ├── config.py          # Configuration
│   ├── llm_connector.py   # LLM backend connector
│   └── comfyui_client.py  # Image generation
├── requirements.txt       # Python dependencies
├── Dockerfile             # Docker support
├── docker-compose.yml     # Easy orchestration
├── install.sh / .bat      # Installation scripts
├── run.sh / .bat          # Launch scripts
└── chat_history.json      # Your saved conversations
```

---

## 💾 Data & Privacy

- **Everything stays local** — No data is sent anywhere
- **Conversations auto-save** to `chat_history.json`
- **Export anytime** — Download conversations as JSON
- **No telemetry** — Zero tracking, zero analytics

---

## ⚠️ Disclaimer

**Whisper is a frontend — the AI responses come entirely from your chosen LLM.**

- The quality, accuracy, and safety of responses depend on the model you run
- If you use an unfiltered or uncensored model, responses may include inappropriate, inaccurate, or harmful content
- Whisper does not add any content filtering beyond what your LLM provides
- **You are responsible for choosing an appropriate model for your use case**

For general use, we recommend mainstream models like Llama, Mistral, or Phi which include standard safety measures.

---

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- [Streamlit](https://streamlit.io) — Beautiful UI framework
- [LM Studio](https://lmstudio.ai) & [Ollama](https://ollama.ai) — Local LLM inference
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI) — Image generation

---

<p align="center">
  🤫 Whisper — Made with 💛 for local AI enthusiasts
</p>
