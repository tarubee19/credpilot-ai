"""Tiny local inference server (localhost only) for the base or the fine-tuned model.

    .tools/ft/venv/Scripts/python.exe evaluation/finetune/serve_local.py --mode base   --port 8765
    .tools/ft/venv/Scripts/python.exe evaluation/finetune/serve_local.py --mode tuned  --port 8765

POST /generate {"system", "question"} -> {"text", "input_tokens", "output_tokens"}. Greedy decoding, so a
run is repeatable. The same 4-bit base weights are used in both modes; "tuned" adds the LoRA adapter.
"""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

ROOT = Path(__file__).resolve().parents[2]
BASE = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
ADAPTER = ROOT / ".tools" / "ft" / "adapter"


def load(mode: str):
    tok = AutoTokenizer.from_pretrained(BASE)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                               bnb_4bit_compute_dtype=torch.float16)
    model = AutoModelForCausalLM.from_pretrained(BASE, quantization_config=quant, device_map={"": 0},
                                                 torch_dtype=torch.float16)
    if mode == "tuned":
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, ADAPTER)
    model.eval()
    return tok, model


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("base", "tuned"), required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    tok, model = load(args.mode)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            prompt = tok.apply_chat_template([{"role": "system", "content": body["system"]},
                                              {"role": "user", "content": body["question"]}],
                                             tokenize=False, add_generation_prompt=True)
            x = tok(prompt, return_tensors="pt", add_special_tokens=False).to("cuda")
            started = time.time()
            with torch.no_grad():
                out = model.generate(**x, max_new_tokens=400, do_sample=False, pad_token_id=tok.eos_token_id)
            new = out[0][x["input_ids"].shape[1]:]
            payload = json.dumps({"text": tok.decode(new, skip_special_tokens=True),
                                  "input_tokens": int(x["input_ids"].shape[1]), "output_tokens": int(len(new)),
                                  "seconds": round(time.time() - started, 2), "mode": args.mode}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_):
            pass

    print(f"ready mode={args.mode} port={args.port}", flush=True)
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
