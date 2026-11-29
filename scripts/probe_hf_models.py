import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()
token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACEHUB_API_TOKEN") or os.getenv("HUGGINGFACE_API_KEY")

print("Token available:", bool(token))
if not token:
    print("No token found!")
    exit(1)

headers = {"Authorization": f"Bearer {token}"}

models_to_test = [
    "meta-llama/Llama-3.1-8B-Instruct",
    "meta-llama/Llama-3.2-3B-Instruct",
    "meta-llama/Llama-3.2-1B-Instruct",
    "Qwen/Qwen2.5-7B-Instruct",
    "Qwen/Qwen2.5-1.5B-Instruct",
    "mistralai/Mistral-7B-Instruct-v0.3",
    "microsoft/Phi-3.5-mini-instruct",
    "google/gemma-2-2b-it",
    "google/gemma-2-9b-it",
    "HuggingFaceH4/zephyr-7b-beta",
    "tiiuae/falcon-7b-instruct"
]

print("\n--- PROBING ROUTER API (OpenAI compatible) ---")
for m in models_to_test[:5]:
    try:
        r = requests.post(
            "https://router.huggingface.co/v1/chat/completions",
            headers=headers,
            json={
                "model": m,
                "messages": [{"role": "user", "content": "Hi"}],
                "max_tokens": 10
            },
            timeout=10
        )
        print(f"Router {m}: status={r.status_code}, response={r.text[:120]}")
    except Exception as e:
        print(f"Router {m}: error={e}")

print("\n--- PROBING CLASSIC API-INFERENCE ENDPOINT ---")
for m in models_to_test:
    try:
        r = requests.post(
            f"https://api-inference.huggingface.co/models/{m}",
            headers=headers,
            json={"inputs": "Hi, what is 2+2?", "parameters": {"max_new_tokens": 10}},
            timeout=10
        )
        print(f"Classic {m}: status={r.status_code}, text={r.text[:120]}")
    except Exception as e:
        print(f"Classic {m}: error={e}")

print("\n--- PROBING InferenceClient from huggingface_hub ---")
try:
    from huggingface_hub import InferenceClient
    client = InferenceClient(api_key=token)
    for m in ["meta-llama/Llama-3.1-8B-Instruct", "Qwen/Qwen2.5-7B-Instruct", "google/gemma-2-2b-it"]:
        try:
            res = client.chat_completion(
                model=m,
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=10
            )
            print(f"InferenceClient {m}: SUCCESS! {res.choices[0].message.content}")
            break
        except Exception as e:
            print(f"InferenceClient {m}: error={type(e).__name__}: {str(e)[:150]}")
except Exception as e:
    print("InferenceClient setup error:", e)
