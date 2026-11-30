# Local LLM Model Setup & Verification Guide
## Qwen2.5-1.5B-Instruct GGUF (Q4_K_M)

This document contains the exact model specification, SHA-256 cryptographic verification checksum, download links, and llama.cpp configuration for the RVCE Campus Information Assistant.

---

## 1. Exact Model Specification

| Property | Value |
| :--- | :--- |
| **Model Name** | Qwen2.5-1.5B-Instruct |
| **Publisher / Organization** | Qwen (Alibaba Cloud) |
| **Model Architecture** | `qwen2` (1.54B parameters) |
| **Quantization Format** | `Q4_K_M` (4-bit medium K-quantization) |
| **Binary Filename** | `qwen2.5-1.5b-instruct-q4_k_m.gguf` |
| **Local File Path** | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` |
| **Exact File Size** | `1,117,320,736` bytes (1.04 GiB / 1,065.56 MB) |
| **SHA-256 Checksum** | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| **Hugging Face Repository** | [`Qwen/Qwen2.5-1.5B-Instruct-GGUF`](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) |
| **Pinned Git Commit** | `91cad51170dc346986eccefdc2dd33a9da36ead9` |

---

## 2. Verified Download Links

Because the model file is approximately 1.04 GB, it is not embedded directly in this ZIP archive to maintain portability. Instead, download the official open weights using one of the methods below:

### Direct Download URL:
`https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf`

### Pinned Revision URL (Exact Commit):
`https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf`

---

## 3. Download Commands

Execute from the root directory of your project:

### Method A: Linux / WSL2 / macOS (cURL)
```bash
mkdir -p models
curl -L -o models/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
```

### Method B: Hugging Face CLI
```bash
pip install -U huggingface_hub
huggingface-cli download Qwen/Qwen2.5-1.5B-Instruct-GGUF qwen2.5-1.5b-instruct-q4_k_m.gguf \
  --local-dir models --local-dir-use-symlinks False
```

### Method C: Windows PowerShell
```powershell
if (-not (Test-Path models)) { New-Item -ItemType Directory -Path models }
Invoke-WebRequest -Uri "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf" -OutFile "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
```

---

## 4. SHA-256 Checksum Verification

After downloading, verify that the binary is authentic and not corrupted:

### Linux / WSL2:
```bash
sha256sum models/qwen2.5-1.5b-instruct-q4_k_m.gguf
```
**Expected Output:**
```text
6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e  models/qwen2.5-1.5b-instruct-q4_k_m.gguf
```

### Windows PowerShell:
```powershell
Get-FileHash -Path models\qwen2.5-1.5b-instruct-q4_k_m.gguf -Algorithm SHA256
```

---

## 5. Runtime & llama.cpp Configuration

The model is loaded in `src/generation/providers/llama_cpp_provider.py` via `llama-cpp-python` with the following parameters:
- `n_ctx`: `4096` (context window length)
- `n_threads`: `4` (controlled CPU thread budget to prevent core starvation)
- `n_threads_batch`: `4`
- `n_batch`: `256`
- `temperature`: `0.1` (low temperature for strict factual grounded generation)
- `max_tokens`: `512`
- `use_mmap`: `True`
- `use_mlock`: `False`

These settings ensure low memory overhead (~1.6 GB RAM) and fast CPU inference (~14s per answer) on standard consumer quad-core and octa-core laptops.
