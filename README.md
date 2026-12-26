# JudgeYourModel

`jym` runs your own examples through several models and shows which is most accurate, fastest and
cheapest for your task. You get one HTML report, including every failed example side by side.

`jym ui` does the same in your browser. The homepage is [docs/index.html](docs/index.html).

Open [docs/sample-report.html](docs/sample-report.html) in a browser to see a real one, or
[docs/sample-report-banking.html](docs/sample-report-banking.html) for a classification task.

## Quick start

Needs Python 3.10 or later.

```bash
pip install -e .
```

Put your examples in a CSV, with the right answers in their own columns:

```csv
text,vendor,total
"Invoice 118 from Halden Ltd. Total due: $1,204.50",Halden Ltd,1204.50
```

Describe the benchmark in `benchmark.yaml`:

```yaml
name: Invoice fields
data: invoices.csv          # relative to this file
prompt: |
  Reply with a JSON object with "vendor" and "total" for this invoice:
  {{text}}
score:
  type: field
  fields: {vendor: text, total: number}
models:                     # any LiteLLM model name
  - openai/gpt-4o-mini
  - gemini/gemini-2.5-flash
  - ollama_chat/llama3.2
```

Set the keys your providers need (`OPENAI_API_KEY`, `GEMINI_API_KEY`), then run it:

```bash
jym run benchmark.yaml
```

This writes `report.html` beside the config. Try `--limit 3` first to check the prompt cheaply.

## In the browser

```bash
jym ui path/to/folder
```

This lists every benchmark in the folder. Open one to run it, watch answers arrive, stop it, and read
the report. It listens on 127.0.0.1 only, so other machines can't connect.

**New benchmark** builds one from a CSV: mark the answer columns, write the prompt and pick models. It
saves a new folder with `examples.csv` and `benchmark.yaml`, which you can edit by hand afterwards.
Folders of files, custom scoring and model parameters need the YAML file.

## Your data

- **A CSV.** `{{column}}` in the prompt inserts that column. Answer columns can't be used in the
  prompt, so they can't leak. `id_column` picks the label shown for each row.
- **A folder.** Put `a.expected.json` or `a.expected.txt` beside each `a.txt` or `a.png`. Text goes in
  with `{{file}}`; images are attached for vision models. Convert PDFs to text or images first.

## Scoring

| Type | An example is right when |
|---|---|
| `exact` | the answer equals the `expected` column, ignoring surrounding whitespace |
| `field` | every listed field in the model's JSON matches |
| `custom` | your function returns `True` or `1` |

Field types are `text` (ignores case and spacing), `exact`, `number` (`$1,204.50` equals `1204.5`) and
`date` (`2026-03-19` equals `19 March 2026`). Dates like `03/04/2026` never match, since the day and
month can't be told apart. An empty expected value means the model should return null.

For `custom`, use `score: {type: custom, function: scorer.py:grade, expected: label}` and write:

```python
def grade(output, expected, inputs):   # return True, False, or 0 to 1 for partial credit
    return expected.lower() in output.lower()
```

## Reading the report

- **The range beside each accuracy** is a 95% interval. With 30 examples it is wide.
- **"Too close to call"** means the leader's gap over another model could be chance, judged on the same
  examples (exact McNemar test).
- **Failed calls and timeouts count as wrong**, and are listed separately.
- **Cost** comes from the price list in your installed LiteLLM version. Update LiteLLM for newer prices,
  or set your own per million tokens: `price: {input: 0.15, output: 0.60}`. Models with no known price
  say so. Local models show $0; hardware isn't counted.
- **Latency** is what your machine saw, one call at a time unless you raise `concurrency`.

Answers are saved, so changing the scoring is free: `jym report benchmark.yaml` re-scores without calling
any model. `--refresh` asks again.

## What stays private

Keys are read from environment variables and never saved. Results stay in `.jym/answers.db` and
`report.html` beside your config. Both contain your data, so don't commit them. The report loads nothing
from the internet.

**Hosted models still receive your examples.** `jym run` prints where each model's examples go. To keep
everything on your machine, use only local models: Ollama, or any OpenAI-compatible server through
`api_base`.

## All settings

```yaml
name: Invoice fields
data: invoices.csv
id_column: id
prompt: "..."
score: {type: exact, expected: label}
params: {temperature: 0, max_tokens: 200}   # sent to every model
timeout: 120                                # seconds per call
concurrency: 1                              # calls at once, per model
models:
  - model: openai/my-model
    name: My model                          # label in the report
    api_base: http://localhost:8000/v1
    api_key_env: MY_SERVER_KEY              # if the server needs a key
    params: {temperature: null}             # change or drop a shared setting
    price: {input: 0.15, output: 0.60}      # USD per million tokens
```

## Examples

- [`examples/invoices`](examples/invoices): 30 made-up invoices in six layouts, six fields each.
- [`examples/banking`](examples/banking): 40 customer questions in eight categories, sampled from
  [BANKING77](https://github.com/PolyAI-LDN/task-specific-datasets) by PolyAI (CC BY 4.0).

Both configs expect four small local models on ports 8101 to 8104. Swap in your own under `models`.

## Development

```bash
pip install -e '.[dev]'
```

```bash
pytest
```

`docs/` is the homepage, ready for any static host such as GitHub Pages. After changing
`judgeyourmodel/static` or a sample report, run `python scripts/build_docs.py`.

## Next

- Edit benchmarks in the browser
- Try it on private datasets from other teams
- PDF input without converting first
- Repeat runs, to show how much each model's answers vary
