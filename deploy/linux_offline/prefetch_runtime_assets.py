#!/usr/bin/env python3
"""Prefetch runtime assets for offline Linux bundle builds.

Run this on a machine with internet access, for example Windows. It downloads
NLTK corpora, Hugging Face model snapshots, and the spaCy model wheel needed by
the offline Linux bundle build so the Linux side does not need to fetch runtime
assets from the internet.
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path

NLTK_CORPORA = [
    "stopwords",
    "punkt",
    "punkt_tab",
    "averaged_perceptron_tagger",
    "vader_lexicon",
]

HF_MODELS = [
    {
        "label": "prompt-injection",
        "model_id": "protectai/deberta-v3-base-prompt-injection-v2",
        "revision": "89b085cd330414d3e7d9dd787870f315957e1e9f",
    },
    {
        "label": "ban-topics",
        "model_id": "MoritzLaurer/roberta-base-zeroshot-v2.0-c",
        "revision": "d825e740e0c59881cf0b0b1481ccf726b6d65341",
    },
    {
        "label": "toxicity",
        "model_id": "unitary/unbiased-toxic-roberta",
        "revision": "36295dd80b422dc49f40052021430dae76241adc",
    },
    {
        "label": "gibberish",
        "model_id": "madhurjindal/autonlp-Gibberish-Detector-492513457",
        "revision": "fddf42c3008ad61cc481f90d02dd0712ba1ee2d8",
    },
    {
        "label": "anonymize-ner",
        "model_id": "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2",
        "revision": "9ea992753ab2686be4a8f64605ccc7be197ad794",
    },
]

SPACY_MODEL = {
    "package_name": "en-core-web-sm",
    "version": "3.8.0",
    "filename": "en_core_web_sm-3.8.0-py3-none-any.whl",
    "url": "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl",
}


def setup_cache_env(cache_root: Path) -> dict[str, Path]:
    env_map = {
        "HF_HOME": cache_root / "huggingface",
        "TRANSFORMERS_CACHE": cache_root / "huggingface" / "hub",
        "HF_DATASETS_CACHE": cache_root / "huggingface" / "datasets",
        "XDG_CACHE_HOME": cache_root / "xdg",
        "NLTK_DATA": cache_root / "nltk_data",
        "TORCH_HOME": cache_root / "torch",
    }
    for key, path in env_map.items():
        path.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(path)
    return env_map


def prefetch_nltk(nltk_dir: Path) -> None:
    import nltk

    print("[prefetch] Downloading NLTK corpora ...")
    for corpus in NLTK_CORPORA:
        print(f"  [nltk] {corpus}")
        nltk.download(corpus, download_dir=str(nltk_dir), quiet=False)


def prefetch_hf_models() -> None:
    from huggingface_hub import snapshot_download

    for spec in HF_MODELS:
        model_id = spec["model_id"]
        revision = spec["revision"]
        print(f"[prefetch] Downloading Hugging Face snapshot for {model_id}@{revision} ...")
        snapshot_download(
            repo_id=model_id,
            revision=revision,
            repo_type="model",
            local_files_only=False,
        )


def prefetch_spacy_model_wheel(cache_root: Path) -> None:
    wheels_dir = cache_root / "wheels"
    wheels_dir.mkdir(parents=True, exist_ok=True)
    target = wheels_dir / SPACY_MODEL["filename"]

    if target.exists() and target.stat().st_size > 0:
        print(f"[prefetch] Reusing spaCy wheel: {target}")
        return

    print(f"[prefetch] Downloading spaCy wheel {SPACY_MODEL['package_name']}=={SPACY_MODEL['version']} ...")
    urllib.request.urlretrieve(SPACY_MODEL["url"], target)
    print(f"[prefetch] Saved spaCy wheel to {target}")


def print_summary(cache_root: Path) -> None:
    print("\n[prefetch] Cache summary:")
    for child in sorted(cache_root.iterdir()):
        if not child.exists():
            continue
        file_count = 0
        total_size = 0
        for path in child.rglob("*"):
            if path.is_file():
                file_count += 1
                total_size += path.stat().st_size
        print(f"  {child.name:15s} files={file_count:5d} size_mb={total_size / (1024 * 1024):7.1f}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prefetch runtime assets for offline builds")
    parser.add_argument(
        "--cache-root",
        default=str(Path("deploy") / "linux_offline" / "preloaded_runtime_assets"),
        help="Target directory that will store portable runtime caches",
    )
    parser.add_argument(
        "--skip-nltk",
        action="store_true",
        help="Skip downloading NLTK corpora",
    )
    parser.add_argument(
        "--skip-hf-models",
        action="store_true",
        help="Skip downloading Hugging Face model snapshots",
    )
    parser.add_argument(
        "--skip-spacy-model-wheel",
        action="store_true",
        help="Skip downloading the offline spaCy model wheel",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cache_root = Path(args.cache_root).resolve()
    cache_root.mkdir(parents=True, exist_ok=True)

    env_map = setup_cache_env(cache_root)
    print(f"[prefetch] cache_root = {cache_root}")
    for key, value in env_map.items():
        print(f"  {key} = {value}")

    try:
        if not args.skip_nltk:
            prefetch_nltk(env_map["NLTK_DATA"])
        if not args.skip_hf_models:
            prefetch_hf_models()
        if not args.skip_spacy_model_wheel:
            prefetch_spacy_model_wheel(cache_root)
    except Exception as exc:  # pragma: no cover - operational script
        print(f"[prefetch] failed: {exc}", file=sys.stderr)
        return 1

    print_summary(cache_root)
    print("\n[prefetch] Done. Keep this cache directory in the repo workspace so package_source_tree.sh can include it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
