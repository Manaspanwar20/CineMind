import os
import time
import pandas as pd
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document

# ── Configuration ──────────────────────────────────────────────────
CSV_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "moviess.csv"))
INDEX_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "movie_faiss_index"))
BATCH_SIZE = 500          # Documents per embedding batch
EMBED_MODEL = "all-MiniLM-L6-v2"

# Quality filters — keep only movies worth recommending
MIN_VOTE_COUNT = 5        # Minimum votes to qualify (removes obscure/spam entries)
MIN_OVERVIEW_LEN = 30     # Minimum overview length in characters


def build_vector_index():
    start = time.time()

    # ── Step 1: Load CSV ──────────────────────────────────────────
    print(f"[1/5] Reading {CSV_PATH}...")
    try:
        # Only load the columns we actually need (saves ~60% memory)
        usecols = ["title", "genres", "overview", "original_language",
                    "vote_count", "vote_average", "popularity", "release_date"]
        df = pd.read_csv(CSV_PATH, usecols=usecols)
    except Exception as e:
        print(f"  [!!] Error reading CSV: {e}")
        return

    total_raw = len(df)
    print(f"  [OK] Loaded {total_raw:,} raw rows")

    # ── Step 2: Filter to quality movies only ─────────────────────
    print("[2/5] Filtering to quality movies...")

    # Drop rows missing essential fields
    df = df.dropna(subset=["title", "overview"])

    # Remove entries with trivially short overviews
    df = df[df["overview"].str.len() >= MIN_OVERVIEW_LEN]

    # Keep only movies with enough votes (removes spam/obscure entries)
    if "vote_count" in df.columns:
        df["vote_count"] = pd.to_numeric(df["vote_count"], errors="coerce").fillna(0)
        df = df[df["vote_count"] >= MIN_VOTE_COUNT]

    # Optional: keep only English-language movies (remove if you want all languages)
    if "original_language" in df.columns:
        df = df[df["original_language"] == "en"]

    # Deduplicate by title (keep the one with highest popularity)
    if "popularity" in df.columns:
        df["popularity"] = pd.to_numeric(df["popularity"], errors="coerce").fillna(0)
        df = df.sort_values("popularity", ascending=False).drop_duplicates(subset=["title"], keep="first")

    # Fill remaining NaN values
    df["genres"] = df["genres"].fillna("")

    filtered_count = len(df)
    print(f"  [OK] {total_raw:,} → {filtered_count:,} movies after filtering ({total_raw - filtered_count:,} removed)")

    # ── Step 3: Build Document list (vectorized, no iterrows) ─────
    print("[3/5] Building document list...")

    documents = []
    for title, genres, overview in zip(df["title"], df["genres"], df["overview"]):
        title = str(title).strip()
        overview = str(overview).strip()
        genres = str(genres).strip()

        page_content = f"Title: {title}\nGenres: {genres}\nOverview: {overview}"
        documents.append(Document(
            page_content=page_content,
            metadata={"title": title}
        ))

    print(f"  [OK] Created {len(documents):,} documents")

    if not documents:
        print("  ✗ No documents to index. Check your filters.")
        return

    # ── Step 4: Embed in batches with progress ────────────────────
    print(f"[4/5] Generating embeddings in batches of {BATCH_SIZE}...")
    print(f"  Model: {EMBED_MODEL} (running on CPU)")

    embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL)

    total_batches = (len(documents) + BATCH_SIZE - 1) // BATCH_SIZE
    vectorstore = None

    for i in range(0, len(documents), BATCH_SIZE):
        batch = documents[i : i + BATCH_SIZE]
        batch_num = (i // BATCH_SIZE) + 1
        elapsed = time.time() - start
        
        # ETA calculation
        if batch_num > 1:
            avg_per_batch = elapsed / (batch_num - 1)
            remaining = avg_per_batch * (total_batches - batch_num + 1)
            eta_str = f" | ETA: {remaining/60:.1f} min"
        else:
            eta_str = ""

        print(f"  Batch {batch_num}/{total_batches} ({len(batch)} docs){eta_str}")

        if vectorstore is None:
            # First batch creates the index
            vectorstore = FAISS.from_documents(batch, embeddings)
        else:
            # Subsequent batches add to the existing index
            batch_store = FAISS.from_documents(batch, embeddings)
            vectorstore.merge_from(batch_store)

    # ── Step 5: Save the index ────────────────────────────────────
    print(f"[5/5] Saving FAISS index to '{INDEX_DIR}'...")
    vectorstore.save_local(INDEX_DIR)

    elapsed = time.time() - start
    print(f"\n{'='*50}")
    print(f"  [OK] SUCCESS! FAISS index built and saved.")
    print(f"  [OK] {len(documents):,} movies indexed")
    print(f"  [OK] Total time: {elapsed/60:.1f} minutes")
    print(f"  [OK] Saved to: {INDEX_DIR}")
    print(f"{'='*50}")


if __name__ == "__main__":
    build_vector_index()