# my_voice_cloud

The second version of myvoice: models that rewrite Claude's text so it sounds like me.
Training runs on a rented GPU; the trained model then runs on the Mac mini.

```
Claude writes a draft  ->  Qwen3.5-9B + my adapter rewrites it (on the Mac)  ->  Claude checks the facts
```

The first version (`../myvoice`) trained Qwen3-4B on the Mac with MLX. This one trains a
bigger model (Qwen3.5-9B) at full precision in the cloud and brings the result back as one
4-bit GGUF file (~6 GB) that llama.cpp runs locally. Qwen4-35B-A3B would not fit: it needs
about 20 GB even at 4 bits, and the Mac has 16 GB.

## Two adapters

| Adapter     | Learns from                                                                                | For                                  | Pairs now            |
| ----------- | ------------------------------------------------------------------------------------------ | ------------------------------------ | -------------------- |
| `general` | my hand-edited blocks in `pairs/day*.md`, a few more every day                           | messages, notes, posts, explanations | 28 train / 2 valid   |
| `science` | my dissertation: each paragraph, with Claude's version of it (`data/thesis_pairs.jsonl`) | scientific articles                  | 129 train / 15 valid |

`config.toml` lists the sources for each adapter under `[adapters]`.

## Files

| File                                            | What it does                                                                                                              | Where it runs |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- | ------------- |
| `config.toml`                                 | all settings: models, adapters, weights, LoRA, pairs per day                                                              | —            |
| `new_day.py`                                  | makes the next `pairs/dayNN.md` to edit                                                                                 | Mac           |
| `pairs_md.py`                                 | reads and writes the day files                                                                                            | Mac           |
| `build_dataset.py`                            | one adapter's pairs → `data/ADAPTER/train.jsonl`, `valid.jsonl`                                                      | Mac           |
| `cloud.sh`                                    | push, set up, train, wait and pull, over SSH                                                                              | Mac           |
| `remote_setup.sh`, `requirements-cloud.txt` | Python packages on the GPU box                                                                                            | GPU box       |
| `train.py`                                    | LoRA training with Unsloth, then the GGUF export                                                                          | GPU box       |
| `serve.sh`                                    | runs a trained model on port 8080                                                                                         | Mac           |
| `voice_client.py`                             | talks to the server; splits long text into pieces of ~300 words                                                           | Mac           |
| `rewrite.py`                                  | rewrites any text; with `--claude`, Claude fixes facts the rewrite changed                                              | Mac           |
| `compare.py`                                  | Claude / model / me on the held-back pairs → `runs/NAME/compare.md`                                                    | Mac           |
| `my_voice_mcp.py`                             | the rewrite as a tool for Claude Code                                                                                     | Mac           |
| `plot_losses.py`                              | training and validation loss of one or more runs → `losses.png`                                                        | Mac           |
| `score.py`                                    | meaning and style similarity for every run with a `compare.md` (work in progress)                                       | Mac           |
| `extract_thesis.py`                           | cuts dissertation chapters 1–9 (LaTeX) into passages, leaving out ones with equations, → `data/thesis_passages.jsonl` | Mac           |
| `thesis_claude/chapNN.txt`                    | Claude's version of each passage                                                                                          | —            |
| `make_thesis_pairs.py`                        | checks that both versions keep the same citations, refs, units and maths → `data/thesis_pairs.jsonl`                   | Mac           |
| `pairs/day*.md`                               | the blocks I edit by hand                                                                                                 | —            |
| `runs/NAME/`                                  | one training run, see below                                                                                               | —            |

### What a run folder holds

| Path                                                      | What                                                           | Size   | Needed on the Mac? |
| --------------------------------------------------------- | -------------------------------------------------------------- | ------ | ------------------ |
| `lora/`                                                 | the adapter itself (safetensors): the actual training result   | ~75 MB | keep it            |
| `gguf_gguf/*.Q4_K_M.gguf`                               | base model + adapter, merged and 4-bit, what `serve.sh` runs | ~6 GB  | yes                |
| `gguf_gguf/*mmproj*.gguf`, `Modelfile`                | vision part of Qwen3.5 (not used) and an Ollama Modelfile      | —     | no                 |
| `gguf/`                                                 | the merged model at 16 bit, a step on the way to the GGUF      | ~18 GB | no                 |
| `info.json`, `train.log`                              | settings, data counts, losses / the full log                   | small  | yes                |
| `compare.md`, `losses.png`, `similarity_scores.png` | checks made on the Mac                                         | small  | yes                |
| `DONE` / `FAILED`, `pid`                            | markers for `cloud.sh`                                       | —     | —                 |

`gguf/` makes up most of the space (all runs together are ~270 GB now). Once the GGUF works,
`gguf/` can go. `serve.sh` only uses the Q4_K_M file and skips the mmproj file.

## One-time setup on the Mac

```bash
cd /Volumes/nvme_kavi/claude_projects/my_voice_cloud
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -r requirements-mac.txt
uv pip install matplotlib sentence-transformers scikit-learn markdown   # plot_losses.py, score.py
brew install llama.cpp
export ANTHROPIC_API_KEY=...        # for new_day.py and rewrite.py --claude
cp cloud.env.example cloud.env      # fill in once you have rented a box
```

## Every day: edit a few blocks (~15 minutes)

```bash
python new_day.py                   # writes the next pairs/dayNN.md with 5 blocks
```

Open the file and edit the text under `### Kavi` in each block. When you are through, change
`Status: editing` at the top to `Status: done`. Only finished days go into training.

Once a general model exists, start the next days from its rewrite instead of Claude's draft:

```bash
./serve.sh general1                 # in a second terminal
python new_day.py --from-model
```

Then you only fix what the model still gets wrong, and those fixes are the most useful pairs.

## Training in the cloud

1. Rent a Linux box with an NVIDIA GPU with **at least 24 GB, better 40–48 GB** (A100 40/80 GB,
   L40S, RTX 6000 Ada). Bf16 LoRA on the 9B model needs about 22 GB. Give it **60 GB of disk**
   (the model, the merged copy and the GGUF). Any provider with SSH works.
2. Put its SSH address in `cloud.env` and check it: `./cloud.sh check`
3. First a smoke run (0.8B model, 20 steps, a few minutes). This checks every step, including
   the GGUF export, before the real run:
   ```bash
   ./cloud.sh run smoke science --smoke
   ```
4. The real run:
   ```bash
   ./cloud.sh run science1 science
   ```

   This builds the adapter's data, pushes it, installs the packages the first time, trains,
   waits and copies `runs/science1/` back. A run on the science data takes 4–12 minutes of
   training, plus the GGUF export.
5. `./cloud.sh wipe`, then stop or delete the box. My own texts are in the training data,
   so don't leave them on a rented machine.

The settings of a run are saved in its `info.json`, so change `[train]` in `config.toml`
freely between runs. `lora_alpha` is `lora_alpha_factor × lora_rank` (older runs stored
`lora_alpha` directly).

## Using and checking a model

```bash
./serve.sh science1                 # keep it running; one model at a time
python compare.py science1          # writes runs/science1/compare.md: Claude / model / me
python plot_losses.py science1      # runs/science1/losses.png
python plot_losses.py science_r08 science_lr_3em4_6epo   # several runs → runs/losses.png
python score.py                     # similarity scores for all runs with a compare.md
pbpaste | python rewrite.py | pbcopy
pbpaste | python rewrite.py --claude | pbcopy   # plus Claude's fact fixes (shown in the terminal)
claude mcp add my-voice -- "$PWD/.venv/bin/python" "$PWD/my_voice_mcp.py"
```

`rewrite.py --claude` never lets Claude rewrite the text. Claude only lists small fact fixes
(numbers, names, references, dropped points); they are applied, and the style stays the model's.

## Science adapter: what the runs so far show

All runs: Qwen3.5-9B, 129 training pairs, 15 held back, batch 4 × grad accum 2.
Valid loss is on the held-back pairs; lower is better.

| Run                                 | LR   | Epochs | Rank / alpha | Lowest valid loss | Last valid loss | Note                   |
| ----------------------------------- | ---- | ------ | ------------ | ----------------- | --------------- | ---------------------- |
| `science_lr_1em5`                 | 1e-5 | 2      | 16 / 32      | 0.577             | 0.577           | learns too slowly      |
| `science-v01`                     | 1e-4 | 3      | 16 / 32      | 0.456             | 0.456           | first real run         |
| `science_r08`                     | 1e-4 | 3      | 8 / 32       | 0.455             | 0.455           | same as rank 16        |
| `science_r32`                     | 1e-4 | 3      | 32 / 32      | 0.456             | 0.456           | same as rank 16        |
| `science_lr_2em4`                 | 2e-4 | 2      | 32 / 32      | 0.454             | 0.454           | best so far            |
| `science_lr_3em4`                 | 3e-4 | 2      | 32 / 32      | 0.454             | 0.456           | as good                |
| `science_lr_1em3` (= `science`) | 1e-3 | 3      | 16 / 32      | 0.463             | 0.598           | overfits after epoch 1 |
| `science_lr_3em4_6epo`            | 3e-4 | 6      | 32 / 32      | 0.460             | 0.802           | overfits after epoch 1 |
| `science_lr_6em4_6epo`            | 6e-4 | 6      | 32 / 32      | 0.460             | 0.837           | overfits after epoch 1 |
| `science_lr_1em3_6epo`            | 1e-3 | 6      | 32 / 32      | 0.467             | 0.826           | overfits after epoch 1 |

What this says:

- With 129 pairs, the valid loss stops at about 0.455, whatever the rank or learning rate
  between 1e-4 and 3e-4. Rank 8 is as good as rank 32.
- More epochs or a higher learning rate only push the training loss towards 0 while the
  valid loss goes up: the model learns the 129 paragraphs by heart. 2–3 epochs is enough.
- The loss alone doesn't say if it sounds like me. That is what `compare.md` and `score.py`
  are for. The next gain will more likely come from more pairs than from settings.

## How many days for the general adapter?

There's no fixed date set as target. The plan is to achieve a target of 150 pairs:

- Blocks I edited count 3 times (`edited_weight`); blocks I left unchanged count once.
- With only day files as data, train first at around 60–80 edited blocks, then again at
  ~150. Each run costs a few euros.
- Stop when `new_day.py --from-model` gives you blocks you mostly leave alone. When most blocks
  need no edit, the model writes like you.
