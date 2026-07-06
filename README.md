# Harness Bench

```
.
├── Modelfile              # ollama model definition (num_ctx / temperature)
├── scripts/               # bootstrap / run / extraction scripts
│   ├── pod-bootstrap.sh   # RunPod pod setup (ollama + model + harnesses + task pack)
│   ├── run-bench.sh       # runs smoke/full, writes to results/<date>-<model-slug>/
│   ├── run_env.sh         # resolves run dir, generates manifest.json
│   ├── wire-capture.sh    # captures raw HTTP body sent from harness to model
│   ├── tap_proxy.py       # TCP tap used by wire-capture
│   ├── analyze_wire.py    # splits multiple requests within a keep-alive connection
│   ├── extract_final.py, extract_raw_content.py  # extract system prompt / tool definitions
│   ├── normalize_usage.py # normalizes per-harness usage output
│   ├── cache_verify_run.sh, cache_verify_requests.py  # llama.cpp prefix-cache verification
│   └── gen_figures.py     # figure generation
├── results/               # measurement results (per campaign, split by date-model)
│   └── <date>-<model-slug>/
│       ├── manifest.json         # model, GPU, num_ctx, harness versions
│       ├── results-*.csv         # token/success-rate aggregates
│       ├── wire-capture/         # extracted system prompt / tool definitions
│       ├── cache-verify/         # prefix-cache verification results
│       ├── logs/, figures/
│       └── raw/                  # raw transcripts (gitignored, regenerable)
├── local-coding-agent-evals/  # external task pack (rasbt/local-coding-agent-evals, gitignored)
```
