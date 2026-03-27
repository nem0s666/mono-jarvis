# MONO Jarvis v3.0 Project Specification

## Overview
MONO Jarvis v3.0 is an autonomous AI agent for Windows that combines voice control, multimodal vision, and long-term memory. It is designed to assist the user by executing commands, managing windows and files, and learning from interactions.

## Core Architecture

The project is structured into several key modules:

### 1. Agent (`agent/`)
- **AgentPlanner** (`planner.py`): The core planning engine. It uses an LLM (via Ollama) to convert user requests into sequences of tool calls. Supports tool filtering, RAG context injection, and error correction.
- **Tool Aliases** (`aliases.json`): Maps natural language aliases to actual tool names.

### 2. Memory & Learning (`brain/`)
- **MemoryDatabase** (`memory_db.py`): SQLite database with vector embeddings (using SentenceTransformers) for long-term storage of conversations, user preferences, contacts, and projects.
- **RAGContextManager** (`rag_context.py`): Retrieves relevant context from the memory database for each user request, formatting it for the LLM's system prompt.
- **AutoMemoryLearner** (`auto_learning.py`): Automatically extracts contacts, preferences, and command patterns from conversations; manages memory decay.

### 3. Tools (`tools/`)
All tools inherit from `BaseTool` (`base.py`). Categories:
- **System Tools** (`system.py`): Window management (`OpenApplicationTool`, `CloseWindowTool`, `RestoreWindowTool`, `MinimizeWindowTool`), file operations (`OpenFileTool`, `ListFilesTool`), input simulation (`InputTool`), save dialogs (`SaveDialogTool`, `SaveFileTool`), and navigation (`NavigateExplorerTool`).
- **Browser Tools** (`browser_window.py`, `chrome_launcher.py`, `chrome_tabs.py`): Chrome window/tab control via CDP.
- **Vision Tools** (`vision.py`, `vision_multimodal.py`): OCR (Tesseract/EasyOCR), screenshots, screen description via Moondream (Ollama).
- **Indexer Tools** (`indexer.py`): File search and hardware info.
- **Telegram Tools** (`telegram.py`): (Optional) Messaging via Telethon.
- **Web Tools** (`web.py`): (Optional) Playwright automation.
- **Skills/Advanced** (`advanced.py`): Higher-level skills combining multiple tools.

### 4. Vision (`vision/`)
- **MultimodalVision** (`multimodal.py`): Integrates Moondream (via Ollama) for image understanding, with fallback to OCR + window analysis when GPU memory is low.

### 5. Core Services (`core/`)
- **PerformanceMonitor** (`performance.py`): Monitors CPU, RAM, and GPU usage. Implements hysteresis and moving averages to switch between "normal" and "power_save" modes. Used to pause low-priority tasks under high load.
- **SafetyManager** (`safety.py`): Checks commands against a dangerous patterns list, requests user confirmation for risky actions (e.g., deletions, registry edits).

### 6. Indexer (`indexer/`)
- **IndexerService** (`service.py`): Background service that periodically scans files (based on extensions) and logs hardware usage into SQLite.

### 7. Audio (`audio/`)
- **VoiceManager** (`voice_manager.py`): Handles speech-to-text (Vosk) with wake word detection ("моно", "джарвис") and text-to-speech (edge-tts).

### 8. Configuration
- `config/config.yaml`: Main configuration file (LLM models, paths, feature toggles).
- `agent/aliases.json`: Tool aliases.

## Key Dependencies
- Python 3.9+
- Ollama (required models: `qwen2.5-coder:3b`, `7b`, `14b`)
- Libraries: `pyautogui`, `pygetwindow`, `pynvml`, `psutil`, `PIL`, `opencv-python` (implied), `easyocr`/`pytesseract`, `edge-tts`, `vosk`, `pyaudio`, `sentence-transformers`, `pywin32`, `aiohttp`, `httpx`, `openai` (for Ollama-compatible client)

## Current Functionality Summary
- **Voice/text command execution** with wake word.
- **Application/window control** (open, close, restore, minimize, type text).
- **File management** (open files, list drives, search files).
- **Vision** (screenshots, OCR, screen description).
- **Memory** (stores conversations, learns preferences/contacts).
- **Performance-aware task scheduling**.
- **Safety confirmation for dangerous commands**.

## Potential Development Areas
- Enhance error recovery in dialog handling (e.g., more robust file save/confirm dialogs).
- Integrate external MCP servers for richer context (e.g., web search, GitHub).
- Improve auto-learning with better NLP for entity extraction.
- Add more applications to `OpenApplicationTool` mapping.
- Create a web dashboard for monitoring and interaction.
- Implement plugin system for third-party tools.