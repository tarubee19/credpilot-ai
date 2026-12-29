"""QLoRA fine-tuning of Qwen2.5-Coder-1.5B-Instruct for CredPilot's Text-to-SQL prompt.

Run with the isolated environment (.tools/ft/venv), never the application's .venv:

    .tools/ft/venv/Scripts/python.exe evaluation/finetune/train_qlora.py

4-bit NF4 base weights, LoRA adapters on all attention and MLP projections, loss only on the answer tokens.
Hyper-parameters are fixed here before any held-out score exists and are not changed afterwards.
"""
import json
import math
import random
import sys
import time
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
BASE = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
OUT = ROOT / ".tools" / "ft" / "adapter"
CFG = {"seed": 2718, "epochs": 2, "lr": 2e-4, "rank": 16, "alpha": 32, "dropout": 0.05, "batch": 1, "accum": 16,
       "max_len": 1400, "warmup": 0.05}


def build_prompt(tok, system: str, question: str) -> str:
    return tok.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": question}],
                                   tokenize=False, add_generation_prompt=True)


def main() -> None:
    random.seed(CFG["seed"])
    torch.manual_seed(CFG["seed"])
    tok = AutoTokenizer.from_pretrained(BASE)
    rows = [json.loads(line) for line in (HERE / "data" / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    examples = []
    for r in rows:
        prompt = build_prompt(tok, r["system"], r["question"])
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        a_ids = tok(r["answer"] + tok.eos_token, add_special_tokens=False)["input_ids"]
        ids = (p_ids + a_ids)[:CFG["max_len"]]
        labels = ([-100] * len(p_ids) + a_ids)[:CFG["max_len"]]
        examples.append((ids, labels))
    print(f"{len(examples)} examples, max length {max(len(e[0]) for e in examples)}", flush=True)

    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                               bnb_4bit_compute_dtype=torch.float16)
    model = AutoModelForCausalLM.from_pretrained(BASE, quantization_config=quant, device_map={"": 0},
                                                 torch_dtype=torch.float16)
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    model = get_peft_model(model, LoraConfig(
        r=CFG["rank"], lora_alpha=CFG["alpha"], lora_dropout=CFG["dropout"], task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=CFG["lr"], weight_decay=0.0)
    steps = math.ceil(len(examples) * CFG["epochs"] / CFG["accum"])
    warm = max(1, int(steps * CFG["warmup"]))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: (s + 1) / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, steps - warm))))
    scaler = torch.amp.GradScaler("cuda")
    model.train()
    started, step, seen, running = time.time(), 0, 0, []
    for epoch in range(CFG["epochs"]):
        order = list(range(len(examples)))
        random.Random(CFG["seed"] + epoch).shuffle(order)
        for i in order:
            ids, labels = examples[i]
            x = torch.tensor([ids], device="cuda")
            y = torch.tensor([labels], device="cuda")
            with torch.autocast("cuda", dtype=torch.float16):
                loss = model(input_ids=x, labels=y).loss / CFG["accum"]
            scaler.scale(loss).backward()
            running.append(loss.item() * CFG["accum"])
            seen += 1
            if seen % CFG["accum"] == 0:
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                scaler.step(opt)
                scaler.update()
                opt.zero_grad(set_to_none=True)
                sched.step()
                step += 1
                if step % 5 == 0:
                    print(f"epoch {epoch} step {step}/{steps} loss {sum(running[-80:]) / len(running[-80:]):.4f} "
                          f"elapsed {time.time() - started:.0f}s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(OUT)
    (OUT / "training_config.json").write_text(json.dumps(
        {**CFG, "base": BASE, "examples": len(examples), "steps": step, "seconds": round(time.time() - started),
         "final_loss": sum(running[-80:]) / len(running[-80:]), "gpu": torch.cuda.get_device_name(0)}, indent=1))
    print("saved", OUT, f"in {time.time() - started:.0f}s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
