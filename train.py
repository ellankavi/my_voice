"""Train the LoRA adapter on an NVIDIA GPU and export it for the Mac.

Runs on the rented GPU box; ./cloud.sh starts it there. Writes:
    runs/NAME/lora/        the adapter (safetensors, small): the actual training result
    runs/NAME/gguf/        base model + adapter merged and quantised, for llama.cpp on the Mac
    runs/NAME/info.json    settings, data counts and losses
    runs/NAME/DONE         written last (FAILED instead if something broke)

Usage:
    python train.py --name science1 --adapter science
    python train.py --name smoke --adapter general --smoke    # tiny model, a few steps
"""
import argparse
import json
import math
import random
import time
import tomllib
import traceback
from pathlib import Path

import torch

CONFIG = tomllib.load(open("config.toml", "rb"))
END_OF_TURN = "<|im_end|>"  # Qwen's end-of-turn token; the model learns to stop after my text
LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load_rows(path, smoke, limit):
    rows = [json.loads(line) for line in Path(path).open()]
    if smoke:
        random.Random(0).shuffle(rows)
        rows = rows[:limit]
    return rows


def encode(row, tokenizer, max_len):
    """Prompt tokens are masked (-100) so the loss only counts my text."""
    system, user, answer = row["messages"]
    prompt = tokenizer.apply_chat_template(
        [system, user], tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    answer_ids = tokenizer(answer["content"] + END_OF_TURN, add_special_tokens=False)["input_ids"]
    ids = prompt_ids + answer_ids
    if len(ids) > max_len:
        return None
    return {"input_ids": ids, "attention_mask": [1] * len(ids), "labels": [-100] * len(prompt_ids) + answer_ids}


def encode_all(rows, tokenizer, max_len, use_weights):
    examples, too_long = [], 0
    for row in rows:
        example = encode(row, tokenizer, max_len)
        if example is None:
            too_long += 1
            continue
        examples += [example] * (row["weight"] if use_weights else 1)
    return examples, too_long


def train(args, run):
    from unsloth import FastLanguageModel  # unsloth has to be imported before transformers
    from datasets import Dataset
    from transformers import DataCollatorForSeq2Seq, Trainer, TrainingArguments

    t = CONFIG["train"]
    model_name = CONFIG["model"]["smoke" if args.smoke else "base"]
    print(f"loading {model_name}")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=model_name,
        max_seq_length=t["max_seq_length"],
        load_in_4bit=False,  # QLoRA is not recommended for Qwen3.5
        load_in_16bit=True,
        full_finetuning=False,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=t["lora_rank"],
        lora_alpha=t["lora_alpha_factor"] * t["lora_rank"],
        lora_dropout=t["lora_dropout"],
        target_modules=LORA_TARGETS,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=3407,
    )
    text_tokenizer = getattr(tokenizer, "tokenizer", tokenizer)  # a processor for multimodal models
    assert text_tokenizer.convert_tokens_to_ids(END_OF_TURN) != text_tokenizer.unk_token_id

    train_rows = load_rows(f"data/{args.adapter}/train.jsonl", args.smoke, 200)
    valid_rows = load_rows(f"data/{args.adapter}/valid.jsonl", args.smoke, 20)
    train_set, long_train = encode_all(train_rows, text_tokenizer, t["max_seq_length"], use_weights=True)
    valid_set, long_valid = encode_all(valid_rows, text_tokenizer, t["max_seq_length"], use_weights=False)
    print(f"{len(train_set)} training examples, {len(valid_set)} for checking "
          f"({long_train + long_valid} pairs too long, left out)")
    print("first example as the model sees it:\n" + text_tokenizer.decode(train_set[0]["input_ids"]))

    steps_per_epoch = math.ceil(len(train_set) / (t["batch_size"] * t["grad_accum"]))
    total_steps = t["smoke_steps"] if args.smoke else steps_per_epoch * t["epochs"]
    trainer = Trainer(
        model=model,
        train_dataset=Dataset.from_list(train_set),
        eval_dataset=Dataset.from_list(valid_set),
        data_collator=DataCollatorForSeq2Seq(text_tokenizer, padding=True, label_pad_token_id=-100),
        args=TrainingArguments(
            output_dir=str(run / "checkpoints"),
            per_device_train_batch_size=t["batch_size"],
            per_device_eval_batch_size=t["batch_size"],
            gradient_accumulation_steps=t["grad_accum"],
            max_steps=total_steps,
            learning_rate=t["learning_rate"],
            lr_scheduler_type="cosine",
            warmup_steps=max(1, round(0.05 * total_steps)),
            logging_steps=5,
            eval_strategy="steps",
            eval_steps=max(5, total_steps // 6),
            save_strategy="no",
            bf16=True,
            optim="adamw_8bit",
            report_to="none",
            seed=3407,
            remove_unused_columns=False,
        ),
    )
    start = time.time()
    trainer.train()
    minutes = (time.time() - start) / 60
    print(f"training took {minutes:.0f} min")

    model.save_pretrained(str(run / "lora"))
    text_tokenizer.save_pretrained(str(run / "lora"))

    info = {
        "adapter": args.adapter,
        "model": model_name,
        "train": t,
        "train_examples": len(train_set),
        "valid_examples": len(valid_set),
        "steps": total_steps,
        "minutes": round(minutes, 1),
        "log": trainer.state.log_history,
    }
    (run / "info.json").write_text(json.dumps(info, indent=2))

    print("merging and converting to GGUF (builds llama.cpp the first time, takes a while)")
    model.save_pretrained_gguf(str(run / "gguf"), tokenizer, quantization_method=CONFIG["model"]["gguf_quant"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True, help="run name, e.g. science1; results go to runs/NAME")
    parser.add_argument("--adapter", required=True, choices=list(CONFIG["adapters"]))
    parser.add_argument("--smoke", action="store_true", help="tiny model and a few steps, to test the pipeline")
    args = parser.parse_args()

    run = Path("runs") / args.name
    run.mkdir(parents=True, exist_ok=True)
    for marker in ("DONE", "FAILED"):
        (run / marker).unlink(missing_ok=True)

    if not torch.cuda.is_available():
        raise SystemExit("No NVIDIA GPU here. Train on the rented box instead: ./cloud.sh run NAME")
    print(f"GPU: {torch.cuda.get_device_name(0)}, "
          f"{torch.cuda.get_device_properties(0).total_memory / 1e9:.0f} GB")

    try:
        train(args, run)
    except Exception:
        (run / "FAILED").write_text(traceback.format_exc())
        raise
    (run / "DONE").write_text(time.strftime("%Y-%m-%d %H:%M"))
    print(f"done: runs/{args.name}")


if __name__ == "__main__":
    main()
