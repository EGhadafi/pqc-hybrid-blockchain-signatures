# Blockchain signature benchmark

Code for [Evaluating Post-Quantum and Hybrid Signatures for Blockchains: Performance, Storage and Ledger Growth](https://arxiv.org/abs/2611.34229).

The benchmark simulates signing transactions, verifying signatures, and committing blocks for 13 signature configurations. Each run saves its measurements in a separate folder. Use the data-processing script to compare runs and the scaling workbook to reproduce the projections for public blockchains.

## Files

| File or folder                            | Purpose                                                                    |
|-------------------------------------------|----------------------------------------------------------------------------|
| `code/runner_main.py`                     | Runs the simulated blockchain and records timing, throughput, and storage. |
| `code/Blockchain/`                        | Implements transactions, blocks, and the simulated ledger.                 |
| `code/Signatures/` and `code/keystore.py` | Implement the signature configurations and manage their keys.              |
| `code/requirements.txt`                   | Lists the Python packages and their versions.                              |
| `code/data_processing_script.py` | Converts run summaries into CSV tables. |

## Data and Dune queries

The `data/` folder contains the spreadsheets and supporting PDF. The `queries/` folder contains the Dune SQL files.

| File in `data/` | What it contains |
| --- | --- |
| `benchmark_metrics_13_configurations_10k_100k.xlsx` | Benchmark measurements and summaries by signature configuration, verification mode, and workload. |
| `benchmark_sizes_with_duplicate_ids.xlsx` | Signature, public-key, transaction, and ledger size results, including the ledger representation that stores transaction IDs in two places. |
| `storage_and_performance_scaling.xlsx` | Public-chain inputs and the calculations for the paper's storage and performance projections. See the `Data Sources`, `Storage & Ledger`, and `Performance Scaling` tabs. |
| `blockchain_ledger_statistics.pdf` | Supporting reference for public blockchain statistics. |

| SQL file in `queries/` | What it calculates |
| --- | --- |
| `ethereum_avg_transactions_per_block.sql` | Ethereum's average transactions per non-empty block using `ethereum.transactions`. |
| `tron_avg_transactions_per_block.sql` | TRON's average transactions per non-empty block using `tron.transactions`. |

## Setup

We used Windows 11, Python 3.13.0, liboqs 0.16.0, liboqs-python 0.16.0, coincurve 21.0.0, and psutil 7.2.2. We built liboqs with GCC 13.2.0. The data-processing script uses pandas 3.0.2.

Open PowerShell in the folder containing this README and the `code` folder.

```powershell
python -m pip install -r code/requirements.txt
```

### Windows liboqs DLL

We built liboqs 0.16.0 with GCC 13.2.0 and MinGW Makefiles on Windows. Make sure `cmake`, `gcc`, and `mingw32-make` are available in PowerShell. Put the [liboqs 0.16.0 source](https://github.com/open-quantum-safe/liboqs/tree/0.16.0) in a folder named `liboqs`. Run the commands below from the parent folder.

```powershell
cmake -S liboqs -B liboqs/build -G "MinGW Makefiles" `
  -DCMAKE_MAKE_PROGRAM=mingw32-make -DCMAKE_C_COMPILER=gcc -DCMAKE_ASM_COMPILER=gcc `
  -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=OFF `
  -DOQS_DIST_BUILD=OFF -DOQS_OPT_TARGET=native -DOQS_USE_AVX2_INSTRUCTIONS=ON `
  '-DCMAKE_SHARED_LINKER_FLAGS=-Wl,--export-all-symbols'
cmake --build liboqs/build --target oqs -- -j8
```

The build produces `liboqs/build/bin/liboqs.dll`. Rename it to `oqs.dll`. In `code/Signatures/dilithium.py`, `falcon.py`, and `sphincs.py`, replace `REPLACE_WITH_LIBOQS_BIN_FOLDER` with the path to the folder containing `oqs.dll`.

## Run the benchmark

```powershell
python code/runner_main.py --mode classical_ecdsa --verify_mode scheme --n_txs 10000 --block_size 1000
```

| Argument | What it sets |
| --- | --- |
| `--mode` | Required. Choose a signature configuration from the table below. |
| `--verify_mode` | `scheme` verifies each transaction after signing and is the default. `commit` verifies during block commitment. `none` skips verification during the timed phase. |
| `--n_txs` | Number of transactions per run. Defaults to `10000`. Must be a positive multiple of the block size. |
| `--block_size` | Transactions per block. Defaults to `1000`. |
| `--out_dir` | Path for a new output folder. By default, each run gets its own folder under `runs/`. |

| Signature | Standalone `--mode` | ECDSA hybrid `--mode` |
| --- | --- | --- |
| ECDSA | `classical_ecdsa` | — |
| ML-DSA-44 | `pq_dilithium` | `hybrid_ecdsa_dilithium` |
| ML-DSA-65 | `pq_dsa65` | `hybrid_ecdsa_dsa65` |
| ML-DSA-87 | `pq_dsa87` | `hybrid_ecdsa_dsa87` |
| Falcon-512 | `pq_falcon` | `hybrid_ecdsa_falcon` |
| Falcon-1024 | `pq_falcon1024` | `hybrid_ecdsa_falcon1024` |
| SLH-DSA-SHA2-128s | `pq_sphincs` | `hybrid_ecdsa_sphincs` |

The table lists the 13 configurations used in the paper.

### Files created by each run

| File | What it contains |
| --- | --- |
| `summary.json` | Run settings, timings, throughput, CPU and memory measurements, and the unadjusted size of the compact JSON ledger. `tx_bytes` gives the first transaction's size. `mean_tx_json_bytes` gives the average size across all transactions in the run. `sig_bytes` gives the last recorded signature size for each algorithm. |
| `per_transaction.csv` | One row per transaction with payload size, signing and scheme-verification timings, and the serialized transaction size. |
| `per_signature.csv` | One row per signature with the algorithm, signature size, public-key size, and timing. A hybrid produces two signature rows per transaction. |
| `per_block.csv` | One row per committed block with the transaction count and commit time. |
| `chain.json` | The simulated ledger, including its blocks and transactions. |

## Process the summaries

`code/data_processing_script.py` converts completed runs' JSON summaries into CSV files you can open in Excel. It reads from `summaries/`, next to `README.md` and `code/`.

For each configuration, create a `scheme` folder and a `commit` folder. Put only the run summaries in those folders. Name the ten files `1.json` through `10.json` within each verification mode.

```text
README.md
code/
  data_processing_script.py
summaries/
  ecdsa/
    scheme/
      1.json
      ...
      10.json
    commit/
      1.json
      ...
      10.json
```

In PowerShell, open the folder containing this README and run the extractor.

```powershell
python code/data_processing_script.py
```

For each configuration and verification mode, the extractor creates **two CSV files** directly inside `summaries/`. For example, processing `summaries/ecdsa/scheme/` creates:

- `summaries/ecdsa_scheme_raw.csv` with one row per input JSON. It includes the unadjusted transaction and ledger sizes from `summary.json`, alongside the adjusted values. The transaction average is available when the run summary contains it.
- `summaries/ecdsa_scheme_summary.csv` with one row per selected metric. Each row gives the median, mean, sample standard deviation, minimum, and maximum across the supplied runs.

The extractor processes the JSON files you place in each folder. The numbering keeps the runs organized.

## Reproduce the experimental results

Run each configuration ten times in `scheme` mode and ten times in `commit` mode for the workload described in Section 3.2. Keep the outputs from each run.

- **Performance.** Use the totals and throughput from `summary.json`. For timings reported per transaction, divide the run total by the number of transactions and convert to the reported unit. Take the median of the run-level measurements for each configuration and verification mode. Use `per_block.csv` to inspect individual commit times.
- **Signature and public-key sizes.** Use the byte counts in `per_signature.csv`. Average signature sizes across all generated signatures. For a hybrid, add the two component sizes to obtain the total signature bytes per transaction.
- **Transaction and ledger sizes.** Use `mean_tx_json_bytes_adjusted` for the adjusted average transaction size per run and `chain_size_bytes_json_adjusted` for the adjusted size of the full ledger. The data-processing script has already subtracted the hex-encoded public-key bytes from both values.

`tx_bytes_adjusted` is the adjusted size of the first transaction. `mean_tx_json_bytes_adjusted` is the adjusted average across all transactions in the run. If a summary lacks the average, calculate it from `tx_json_bytes` in `per_transaction.csv` and subtract the hex-encoded public-key bytes per transaction.

## Reproduce the storage projections

The projections estimate what the signature sizes measured in the benchmark would mean at the transaction volumes of Bitcoin, Ethereum, Solana, BNB Smart Chain, and TRON. Use the original transaction counts and ledger baselines from `data/storage_and_performance_scaling.xlsx` and Sections 3.6 and 4.4 of the paper. Use the measured mean signature size for each configuration. For hybrids, add the component sizes.

| Paper result | How to calculate it |
| --- | --- |
| Annual signature storage (Table 6) | Multiply the 90-day average daily transaction count by 365 and by the configuration's signature size. |
| Lifetime signature storage (Table 7) | Multiply the historical transaction count by the configuration's signature size. |
| Historical ledger size (Table 8) | Subtract the chain's native signature size from the configuration's signature size, multiply that difference by the historical transaction count, and add it to the original ledger size. |
