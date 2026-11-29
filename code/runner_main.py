import argparse
import os
import platform
from datetime import datetime
from importlib.metadata import version
import csv
import json
import time
import hashlib
import psutil

from Signatures.scheme_registry import scheme_registry
import oqs
from Signatures.ecdsa import ECDSASignature
from Signatures.dilithium import DilithiumSignature
from Signatures.falcon import FalconSignature

from Blockchain.blockchain import Blockchain
from Blockchain.transaction import Transaction
from Signatures.sphincs import SPHINCSSignature
from keystore import KeyStore

ECDSA_KEY       = ECDSASignature.NAME    # "ECDSA-secp256k1-SHA256"
DILITHIUM_KEY   = DilithiumSignature.NAME  # "ML-DSA-44"
FALCON_KEY      = FalconSignature.NAME   # "Falcon-512"
SPHINCS_KEY     = SPHINCSSignature.NAME


# These are the 13 configurations evaluated in the paper.
BENCHMARK_MODES = {
    "classical_ecdsa": (ECDSA_KEY,),
    "pq_dilithium": (DILITHIUM_KEY,),
    "pq_dsa65": ("ML-DSA-65",),
    "pq_dsa87": ("ML-DSA-87",),
    "pq_falcon": (FALCON_KEY,),
    "pq_falcon1024": ("Falcon-1024",),
    "pq_sphincs": (SPHINCS_KEY,),
    "hybrid_ecdsa_dilithium": (ECDSA_KEY, DILITHIUM_KEY),
    "hybrid_ecdsa_dsa65": (ECDSA_KEY, "ML-DSA-65"),
    "hybrid_ecdsa_dsa87": (ECDSA_KEY, "ML-DSA-87"),
    "hybrid_ecdsa_falcon": (ECDSA_KEY, FALCON_KEY),
    "hybrid_ecdsa_falcon1024": (ECDSA_KEY, "Falcon-1024"),
    "hybrid_ecdsa_sphincs": (ECDSA_KEY, SPHINCS_KEY),
}
AVAILABLE_MODES = {**BENCHMARK_MODES, "pq_all": (DILITHIUM_KEY, FALCON_KEY)}


def now_run_id():
    return datetime.now().strftime("%d%m%Y_%H%M%S_%f")


def make_payload(i, size):
    seed = (str(i) + ":" + str(size)).encode("utf-8")
    out = b""
    counter = 0
    while len(out) < size:
        out += hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
        counter += 1
    return out[:size]


def get_process():
    return psutil.Process(os.getpid())


def rss_bytes(proc):
    return int(proc.memory_info().rss)


def cpu_time_seconds(proc):
    t = proc.cpu_times()
    return float(t.user + t.system)


def scheme_sign(scheme, sk_bytes, msg_bytes):
    t0 = time.perf_counter_ns()
    sig = scheme.sign(sk_bytes, msg_bytes)
    t1 = time.perf_counter_ns()
    return sig, (t1 - t0)


def scheme_verify(scheme, pk_bytes, msg_bytes, sig_bytes):
    t0 = time.perf_counter_ns()
    ok = scheme.verify(pk_bytes, msg_bytes, sig_bytes)
    t1 = time.perf_counter_ns()
    return ok, (t1 - t0)


def run_experiment(mode, n_txs, block_size, verify_mode="scheme", out_dir=None):
    try:
        algo_list = AVAILABLE_MODES[mode]
    except KeyError:
        raise ValueError(f"Unknown mode: {mode}") from None
    if verify_mode not in ("scheme", "commit", "none"):
        raise ValueError("verify_mode must be: scheme, commit, none")
    if n_txs <= 0 or block_size <= 0 or n_txs % block_size:
        raise ValueError("n_txs and block_size must be positive and n_txs must be a multiple of block_size")
    if out_dir is None:
        name = f"{now_run_id()}_{mode}_verify-{verify_mode}_n{n_txs}_bs{block_size}"
        out_dir = os.path.join("runs", name)
    os.makedirs(out_dir, exist_ok=False)

    keystore = KeyStore(scheme_registry)
    bc = Blockchain(scheme_registry=scheme_registry, block_size=block_size)

    senders = ["Alice", "Bob", "Charlie", "Dave", "Eve", "Frank"]
    nonces = {s: 0 for s in senders}
    payload_sizes = [16, 32, 64, 128, 256]

    raw_sig_results = []
    raw_tx_results = []
    raw_block_results = []

    total_sign_ns = 0
    total_scheme_verify_ns = 0
    total_commit_ns = 0

    batch = []
    transactions = {}
    block_index = 0

    payloads = [make_payload(i, payload_sizes[i % len(payload_sizes)]) for i in range(n_txs)]

    # Key gen outside timed section
    for sender in senders:
        keystore.ensure_sender_keys(sender, algo_list)

    do_scheme_verify = (verify_mode == "scheme")
    do_commit_verify = (verify_mode == "commit")

    # TIMER START
    proc = get_process()
    rss_start = rss_bytes(proc)
    cpu_start = cpu_time_seconds(proc)
    elapsed_start = time.perf_counter()

    for i in range(n_txs):
        sender = senders[i % len(senders)]
        nonce = nonces[sender]
        nonces[sender] += 1

        payload = payloads[i]
        msg = Transaction.canonical_unsigned_bytes(sender, nonce, payload)

        signatures = []
        public_keys = []
        algorithms = []

        tx_sign_ns = 0
        tx_scheme_verify_ns = 0

        for algo in algo_list:
            scheme = scheme_registry.get(algo)
            sk = keystore.get_sk(sender, algo)
            pk = keystore.get_pk(sender, algo)

            sig, sign_ns = scheme_sign(scheme, sk, msg)
            tx_sign_ns += sign_ns

            scheme_verify_ns = 0

            if do_scheme_verify:
                ok, scheme_verify_ns = scheme_verify(scheme, pk, msg, sig)
                if not ok:
                    raise RuntimeError("signature verify failed during run: algo=" + algo + " i=" + str(i))
                tx_scheme_verify_ns += scheme_verify_ns

            signatures.append(sig)
            public_keys.append(pk)
            algorithms.append(algo)

            raw_sig_results.append((
                mode, verify_mode, i, sender, nonce,
                len(payload), algo, sign_ns, scheme_verify_ns,
                len(sig), len(pk),
            ))

        total_sign_ns += tx_sign_ns
        total_scheme_verify_ns += tx_scheme_verify_ns

        tx = Transaction(sender, nonce, payload, signatures, public_keys, algorithms)
        tx_crypto_overhead = sum(len(s) for s in signatures) + sum(len(pk) for pk in public_keys)

        raw_tx_results.append((
            mode, verify_mode, i, tx.tx_id, sender, nonce,
            len(payload), len(signatures), tx_sign_ns,
            tx_scheme_verify_ns, tx_crypto_overhead,
        ))

        batch.append(tx)
        transactions[tx.tx_id] = tx

        if len(batch) == block_size:
            t0 = time.perf_counter_ns()
            bc.commit_block(
                batch,
                enforce_block_size=True,
                verify_signatures=do_commit_verify,
            )
            t1 = time.perf_counter_ns()

            commit_ns = t1 - t0
            total_commit_ns += commit_ns

            raw_block_results.append((
                mode, verify_mode, block_index, block_size, commit_ns, do_commit_verify,
            ))

            block_index += 1
            batch = []

    elapsed_end = time.perf_counter()
    cpu_end = cpu_time_seconds(proc)
    rss_end = rss_bytes(proc)
    # TIMER STOP

    chain_ok = bc.validate_chain()

    elapsed_total = elapsed_end - elapsed_start
    cpu_total = cpu_end - cpu_start
    crypto_seconds_total = (total_sign_ns + total_scheme_verify_ns) / 1e9

    per_tx_rows = [
        {
            "mode": r[0],
            "verify_mode": r[1],
            "i": r[2],
            "tx_id": r[3],
            "sender_id": r[4],
            "nonce": r[5],
            "payload_bytes": r[6],
            "num_signatures": r[7],
            "sign_time_ns_total": r[8],
            "scheme_verify_time_ns_total": r[9],
            "crypto_overhead_bytes": r[10],
            "tx_json_bytes": len(
                json.dumps(
                    transactions[r[3]].to_dict(),
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ),
        }
        for r in raw_tx_results
    ]

    summary = {
        "mode": mode,
        "verify_mode": verify_mode,
        "verify_mode_description": (
            "isolated scheme verification in transaction loop; commit signature verification disabled" if verify_mode == "scheme"
            else "signature verification during block commit" if verify_mode == "commit"
            else "signature verification disabled during timed section"
        ),
        "algorithms": algo_list,
        "n_txs": n_txs,
        "block_size": block_size,
        "blocks_total_including_genesis": len(bc.chain),
        "validate_chain_result": bool(chain_ok),
        "commit_verification_enabled": bool(do_commit_verify),
        "scheme_verification_enabled": bool(do_scheme_verify),
        "elapsed_seconds_total": elapsed_total,
        "sign_seconds_total": total_sign_ns / 1e9,
        "scheme_verify_seconds_total": total_scheme_verify_ns / 1e9,
        "commit_seconds_total": total_commit_ns / 1e9,
        "crypto_seconds_total": crypto_seconds_total,
        "tps_end_to_end": (n_txs / elapsed_total) if elapsed_total > 0 else None,
        "tps_crypto_only": (n_txs / crypto_seconds_total) if crypto_seconds_total > 0 else None,
        "rss_start_bytes": rss_start,
        "rss_end_bytes": rss_end,
        "rss_delta_bytes": rss_end - rss_start,
        "cpu_start_seconds": cpu_start,
        "cpu_end_seconds": cpu_end,
        "cpu_seconds_total": cpu_total,
        "chain_size_bytes_json": bc.chain_size_bytes(include_transactions=True),
        "sig_bytes": {r[6]: r[9]  for r in raw_sig_results},
        "pk_bytes":  {r[6]: r[10] for r in raw_sig_results},
        "tx_bytes":  per_tx_rows[0]["tx_json_bytes"],
        "mean_tx_json_bytes": sum(row["tx_json_bytes"] for row in per_tx_rows) / n_txs,
        "runtime_versions": {
            "python": platform.python_version(),
            "liboqs": oqs.oqs_version(),
            "liboqs_python": version("liboqs-python"),
            "coincurve": version("coincurve"),
            "psutil": version("psutil"),
        },
        "notes": {},
    }

    per_sig_rows = [
        {
            "mode": r[0],
            "verify_mode": r[1],
            "i": r[2],
            "sender_id": r[3],
            "nonce": r[4],
            "payload_bytes": r[5],
            "algorithm": r[6],
            "sign_time_ns": r[7],
            "scheme_verify_time_ns": r[8],
            "signature_bytes": r[9],
            "public_key_bytes": r[10],
        }
        for r in raw_sig_results
    ]

    per_block_rows = [
        {
            "mode": r[0],
            "verify_mode": r[1],
            "block_index": r[2],
            "block_size": r[3],
            "commit_time_ns": r[4],
            "commit_verification_enabled": r[5],
        }
        for r in raw_block_results
    ]

    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True)

    with open(os.path.join(out_dir, "chain.json"), "w", encoding="utf-8") as f:
        json.dump(bc.to_dict(include_transactions=True), f, indent=2, sort_keys=True)

    if per_sig_rows:
        with open(os.path.join(out_dir, "per_signature.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(per_sig_rows[0].keys()))
            w.writeheader()
            w.writerows(per_sig_rows)

    if per_tx_rows:
        with open(os.path.join(out_dir, "per_transaction.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(per_tx_rows[0].keys()))
            w.writeheader()
            w.writerows(per_tx_rows)

    if per_block_rows:
        with open(os.path.join(out_dir, "per_block.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(per_block_rows[0].keys()))
            w.writeheader()
            w.writerows(per_block_rows)

    print("saved:", out_dir)
    print("summary:", cpu_total)

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=AVAILABLE_MODES)
    parser.add_argument("--n_txs", type=int, default=10000)
    parser.add_argument("--block_size", type=int, default=1000)
    parser.add_argument("--verify_mode", choices=["scheme", "commit", "none"], default="scheme")
    parser.add_argument("--out_dir", help="new output directory; defaults to a unique directory in runs/")
    args = parser.parse_args()
    run_experiment(
        mode=args.mode,
        n_txs=args.n_txs,
        block_size=args.block_size,
        verify_mode=args.verify_mode,
        out_dir=args.out_dir,
    )
