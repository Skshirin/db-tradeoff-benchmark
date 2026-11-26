"""Download Amazon Reviews'23 raw files (Hou et al.) for the selected categories
from the Hugging Face hub (McAuley-Lab/Amazon-Reviews-2023).

  python scripts/download_data.py [--categories All_Beauty ...]
"""
import argparse
from pathlib import Path

from huggingface_hub import hf_hub_download

DEFAULT = ["All_Beauty", "Health_and_Personal_Care", "Digital_Music", "Magazine_Subscriptions", "Gift_Cards"]

ap = argparse.ArgumentParser()
ap.add_argument("--categories", nargs="+", default=DEFAULT)
ap.add_argument("--out", type=Path, default=Path("data/raw"))
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
for c in a.categories:
    for f in (f"raw/meta_categories/meta_{c}.jsonl", f"raw/review_categories/{c}.jsonl"):
        p = hf_hub_download("McAuley-Lab/Amazon-Reviews-2023", f, repo_type="dataset", local_dir=a.out)
        print("downloaded", p, flush=True)
