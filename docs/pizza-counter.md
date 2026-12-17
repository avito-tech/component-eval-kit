# Run and evaluate Pizza Counter

Pizza Counter is the Component Eval Kit demo. You can try the chat with
rules alone, run the five synthetic eval cases against a local model, and
compare a prompt edit against its Git baseline.

Run the commands from the root of your Git clone with Python 3.10 or later.

## Try the chat without a model

```sh
python3 app.py --rules-only
```

Open the [chat](http://127.0.0.1:8765/). Enter
`One small Margherita and one large Pepperoni`, followed by `Show my cart`
and `Confirm`. The chat accepts English orders of up to three pizzas.
It saves confirmed orders and chat history in a local SQLite database. Use
synthetic orders for the demo. Stop the chat before starting it with the
model on the same port.

## One-time model setup

Use an environment with Bash, `curl`, `shasum`, and symbolic links. Install
[`llama-server` from llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/install.md)
and verify that `command -v llama-server` returns its path. Allow about
2.5 GB for the
[Qwen3-4B-Instruct-2507 Q4_K_M weights](https://huggingface.co/fzhnk/qwen3-4b-instruct-2507-gguf).

Run this block once from a fresh clone. Continue only after the checksum
passes.

```sh
mkdir -p .runtime/models
ln -s "$(command -v llama-server)" .runtime/llama-server
curl --fail --location \
  --output .runtime/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
  https://huggingface.co/fzhnk/qwen3-4b-instruct-2507-gguf/resolve/main/qwen3-4b-instruct-2507-q4_K_M.gguf
echo '85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9  .runtime/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf' | shasum -a 256 -c
```

## Start the model and chat

Run this command for the first launch and later restarts. It uses the weights
already on disk.

```sh
./run-local.sh
```

The model listens on `127.0.0.1:11435` and the chat on `127.0.0.1:8765`.
If startup fails, check `.runtime/model.log` and make sure both ports are
available. Leave the script running in the first terminal while you run the
eval in a second terminal.

## Python environment

Create the virtual environment and install the
[project dependencies](../pyproject.toml) once.

```sh
python3 -m venv .runtime/eval-venv
. .runtime/eval-venv/bin/activate
python -m pip install 'litellm>=1.60' 'pydantic>=2' 'pyyaml>=6' 'pytest>=7' 'pytest-asyncio>=0.21'
```

In a new terminal, activate the existing environment with
`. .runtime/eval-venv/bin/activate`.

## Run the eval cases

```sh
python -m tests.offline.run --component local_model --case-id LM-001
python -m tests.offline.run_all
```

The first command prints `PASS` or `FAIL` for `LM-001` and writes
`tests/offline/results/local_model_eval_report.json`. The second runs
all five [synthetic cases](../tests/offline/local_model/dataset.yaml) and
writes `tests/offline/results/run_all_report.html`. The
[eval metrics](../tests/offline/local_model/METRICS.md) check the model's
structured plan. Chat handling, cart updates and SQLite persistence have
their own tests.

## Compare a prompt edit

The `LM-004` case asks for one large pepperoni and one small margherita. Its
expected plan adds both items. In `PROMPT` in
[`local_model.py`](../local_model.py), change these two rules in your working
copy.

- Replace `Handle simple requests to add or remove one kind of pizza.` with
  `Handle simple requests to add or remove one or more kinds of pizza.`
- Replace `extract the first item.` with `return one edit per item.`

Save the changes without committing them. The command compares the prompt in
the last commit (`HEAD`) with your working copy.

```sh
python -m tests.offline.compare --component local_model --ref HEAD --case-id LM-004
```

Open `tests/offline/results/local_model_compare_report.html` to inspect both
outputs and see whether the checks changed. Both prompt versions can pass
the same case. Estimating the effect over a dataset requires more cases.
All five demo cases are `stable`. To compare both prompts on the full
regression suite, replace `--case-id LM-004` with `--case-status stable`.
The [PR summary](../tests/offline/pr_summary.py) needs paired results for
every stable case. Four passes out of five clear the 75% threshold. If the
new prompt drops a pizza that the baseline kept, review the warning. The
summary can still pass unless the paired bootstrap shows a significant drop.

To add a new example, give [`eval-curate-dataset`](../skills/eval-curate-dataset/SKILL.md)
a new synthetic dialogue and use `--mode=extend`. The
[sample CSV](../examples/pizzeria/dialogs.csv) already corresponds to
`TC-001`. Review the new case's expected plan before using `--mode=promote`
with its ID. Rotation replaces candidates only.

## Run the eval tests

With the Python environment active, run these commands with or without the
local model running.

```sh
python -m pytest -q tests/offline
python -m tests.offline.run --help
python -m tests.offline.compare --help
```
