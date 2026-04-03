#!/usr/bin/env python3
"""Prefetch runtime assets for offline Linux bundle builds.

Run this on a machine with internet access, for example Windows. It downloads
NLTK corpora and Hugging Face model snapshots needed by the offline Linux
bundle build so the Linux side does not need to fetch runtime assets from the
internet.

By default this script only downloads the assets required by the currently
shipped Prompt API path. Optional anonymization assets can still be fetched via
an explicit flag.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import urllib.request
from pathlib import Path

CORE_NLTK_CORPORA = [
    "punkt",
    "punkt_tab",
    "vader_lexicon",
]

ANONYMIZE_NLTK_CORPORA = [
    "stopwords",
    "averaged_perceptron_tagger",
]

CORE_MODEL_ALLOW_PATTERNS = [
    "*.json",
    "*.txt",
    "*.model",
    "pytorch_model.bin",
    "model.safetensors",
]

CORE_HF_MODELS = [
    {
        "label": "prompt-injection",
        "model_id": "protectai/deberta-v3-base-prompt-injection-v2",
        "revision": "89b085cd330414d3e7d9dd787870f315957e1e9f",
        "allow_patterns": CORE_MODEL_ALLOW_PATTERNS,
    },
    {
        "label": "ban-topics",
        "model_id": "MoritzLaurer/roberta-base-zeroshot-v2.0-c",
        "revision": "d825e740e0c59881cf0b0b1481ccf726b6d65341",
        "allow_patterns": CORE_MODEL_ALLOW_PATTERNS,
    },
    {
        "label": "toxicity",
        "model_id": "unitary/unbiased-toxic-roberta",
        "revision": "36295dd80b422dc49f40052021430dae76241adc",
        "allow_patterns": CORE_MODEL_ALLOW_PATTERNS,
    },
    {
        "label": "gibberish",
        "model_id": "madhurjindal/autonlp-Gibberish-Detector-492513457",
        "revision": "fddf42c3008ad61cc481f90d02dd0712ba1ee2d8",
        "allow_patterns": CORE_MODEL_ALLOW_PATTERNS,
    },
]

ANONYMIZE_HF_MODEL = {
    "label": "anonymize-ner",
    "model_id": "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2",
    "revision": "9ea992753ab2686be4a8f64605ccc7be197ad794",
    "allow_patterns": CORE_MODEL_ALLOW_PATTERNS,
}

SPACY_MODEL = {
    "package_name": "en-core-web-sm",
    "version": "3.8.0",
    "filename": "en_core_web_sm-3.8.0-py3-none-any.whl",
    "url": "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl",
}

OPTIONAL_NLTK_PATHS = [
    Path("corpora") / "stopwords",
    Path("corpora") / "stopwords.zip",
    Path("taggers") / "averaged_perceptron_tagger",
    Path("taggers") / "averaged_perceptron_tagger.zip",
]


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


def managed_model_cache_dir(cache_root: Path, model_id: str) -> Path:
    return cache_root / "huggingface" / "hub" / f"models--{model_id.replace('/', '--')}"


def remove_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def remove_optional_anonymize_assets(cache_root: Path) -> None:
    print("[prefetch] Removing optional anonymize assets from cache ...")
    remove_path(managed_model_cache_dir(cache_root, ANONYMIZE_HF_MODEL["model_id"]))

    wheels_dir = cache_root / "wheels"
    remove_path(wheels_dir / SPACY_MODEL["filename"])

    nltk_dir = cache_root / "nltk_data"
    for relative_path in OPTIONAL_NLTK_PATHS:
        remove_path(nltk_dir / relative_path)


def prefetch_nltk(nltk_dir: Path, corpora: list[str]) -> None:
    import nltk

    print("[prefetch] Downloading NLTK corpora ...")
    for corpus in corpora:
        print(f"  [nltk] {corpus}")
        nltk.download(corpus, download_dir=str(nltk_dir), quiet=False)


def prefetch_hf_models(cache_root: Path, model_specs: list[dict[str, object]]) -> None:
    from huggingface_hub import snapshot_download

    for spec in model_specs:
        model_id = str(spec["model_id"])
        revision = str(spec["revision"])
        allow_patterns = list(spec["allow_patterns"])
        repo_cache_dir = managed_model_cache_dir(cache_root, model_id)

        if repo_cache_dir.exists():
            print(f"[prefetch] Refreshing managed cache for {model_id} ...")
            shutil.rmtree(repo_cache_dir)

        print(f"[prefetch] Downloading filtered Hugging Face snapshot for {model_id}@{revision} ...")
        snapshot_download(
            repo_id=model_id,
            revision=revision,
            repo_type="model",
            local_files_only=False,
            allow_patterns=allow_patterns,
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
        "--include-anonymize-assets",
        action="store_true",
        help="Also download optional anonymize assets (NER model, spaCy wheel, extra NLTK corpora)",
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
    print(
        "[prefetch] asset profile = {}".format(
            "core+anonymize" if args.include_anonymize_assets else "core-only"
        )
    )
    for key, value in env_map.items():
        print(f"  {key} = {value}")

    model_specs = list(CORE_HF_MODELS)
    nltk_corpora = list(CORE_NLTK_CORPORA)

    if args.include_anonymize_assets:
        model_specs.append(ANONYMIZE_HF_MODEL)
        nltk_corpora.extend(ANONYMIZE_NLTK_CORPORA)
    else:
        remove_optional_anonymize_assets(cache_root)

    try:
        if not args.skip_nltk:
            prefetch_nltk(env_map["NLTK_DATA"], nltk_corpora)
        if not args.skip_hf_models:
            prefetch_hf_models(cache_root, model_specs)
        if args.include_anonymize_assets and not args.skip_spacy_model_wheel:
            prefetch_spacy_model_wheel(cache_root)
    except Exception as exc:  # pragma: no cover - operational script
        print(f"[prefetch] failed: {exc}", file=sys.stderr)
        return 1

    print_summary(cache_root)
    print("\n[prefetch] Done. Keep this cache directory in the repo workspace so package_source_tree.sh can include it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
