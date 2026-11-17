
import os
import threading

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
from django.conf import settings


BASE_MODEL_ID = "Qwen/Qwen2.5-Coder-1.5B-Instruct"

ADAPTER_PATH = str(
    settings.BASE_DIR / "model" / "new_adapter"
)

_model = None
_tokenizer = None
_model_lock = threading.Lock()


def load_model():
    global _model, _tokenizer

    if _model is not None and _tokenizer is not None:
        return _model, _tokenizer

    with _model_lock:
        if _model is not None and _tokenizer is not None:
            return _model, _tokenizer

        required_files = [
            "adapter_config.json",
            "adapter_model.safetensors",
        ]

        missing = [
            name for name in required_files
            if not os.path.isfile(os.path.join(ADAPTER_PATH, name))
        ]

        if missing:
            raise FileNotFoundError(
                f"Missing adapter files: {', '.join(missing)}"
            )

        torch.set_num_threads(4)

        print("Loading Qwen tokenizer...")

        tokenizer = AutoTokenizer.from_pretrained(
            BASE_MODEL_ID,
            trust_remote_code=False,
        )

        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        print("Loading original Qwen base model on CPU...")

        base_model = AutoModelForCausalLM.from_pretrained(
            BASE_MODEL_ID,
            torch_dtype=torch.float32,
            device_map="cpu",
            low_cpu_mem_usage=True,
            trust_remote_code=False,
        )

        print("Attaching new LoRA adapter...")

        model = PeftModel.from_pretrained(
            base_model,
            ADAPTER_PATH,
            is_trainable=False,
        )

        model.eval()

        _model = model
        _tokenizer = tokenizer

        print("New Qwen + LoRA adapter loaded successfully.")

        return _model, _tokenizer
