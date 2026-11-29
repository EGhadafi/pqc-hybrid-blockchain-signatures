import os
import json
import pandas as pd

base_folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "summaries")

for signature_name in os.listdir(base_folder):
    signature_path = os.path.join(base_folder, signature_name)

    if not os.path.isdir(signature_path):
        continue

    for verify_mode in os.listdir(signature_path):
        verify_path = os.path.join(signature_path, verify_mode)

        if not os.path.isdir(verify_path):
            continue

        rows = []

        for filename in os.listdir(verify_path):
            if not filename.endswith(".json"):
                continue

            filepath = os.path.join(verify_path, filename)

            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            row = pd.json_normalize(data)

            row["signature_folder"] = signature_name
            row["verify_folder"] = verify_mode
            row["run_file"] = filename

            pk_dict = data.get("pk_bytes", {})

            if isinstance(pk_dict, dict):
                pk_total_per_tx = sum(pk_dict.values())
            else:
                pk_total_per_tx = 0

            row["pk_total_per_tx"] = pk_total_per_tx

            if "tx_bytes" in row.columns:
                # Each raw public-key byte is represented by two hex characters in JSON.
                row["tx_bytes_adjusted"] = row["tx_bytes"] - (2 * pk_total_per_tx)

            if "mean_tx_json_bytes" in row.columns:
                row["mean_tx_json_bytes_adjusted"] = row["mean_tx_json_bytes"] - (2 * pk_total_per_tx)

            # Adjusted ledger size, excluding hex-encoded public-key values per transaction
            # (JSON field names and punctuation are retained)
            if "chain_size_bytes_json" in row.columns and "n_txs" in row.columns:
                row["chain_size_bytes_json_adjusted"] = (
                    row["chain_size_bytes_json"] - (2 * pk_total_per_tx * row["n_txs"])
                )

            rows.append(row)

        if not rows:
            print(f"No JSON files found in {verify_path}")
            continue

        df = pd.concat(rows, ignore_index=True)

        if "algorithms" in df.columns:
            df["algorithms"] = df["algorithms"].apply(
                lambda x: ",".join(x) if isinstance(x, list) else x
            )

        output_name = f"{signature_name}_{verify_mode}"

        raw_csv_path = os.path.join(base_folder, f"{output_name}_raw.csv")
        df.to_csv(raw_csv_path, index=False)

        cols = [
            "sign_seconds_total",
            "scheme_verify_seconds_total",
            "commit_seconds_total",
            "crypto_seconds_total",
            "tps_crypto_only",
            "tps_end_to_end",
            "cpu_seconds_total",
            "rss_delta_bytes",
            "tx_bytes",
            "tx_bytes_adjusted",
            "mean_tx_json_bytes",
            "mean_tx_json_bytes_adjusted",
            "chain_size_bytes_json",
            "chain_size_bytes_json_adjusted",
            "pk_total_per_tx",
        ]

        cols = [col for col in cols if col in df.columns]

        summary_rows = []

        for col in cols:
            values = df[col].dropna()

            if len(values) == 0:
                continue

            summary_rows.append({
                "metric": col,
                "median": values.median(),
                "mean": values.mean(),
                "std": values.std(),
                "min": values.min(),
                "max": values.max()
            })

        summary_df = pd.DataFrame(summary_rows)

        summary_csv_path = os.path.join(base_folder, f"{output_name}_summary.csv")
        summary_df.to_csv(summary_csv_path, index=False)

        print(f"Created: {raw_csv_path}")
        print(f"Created: {summary_csv_path}")