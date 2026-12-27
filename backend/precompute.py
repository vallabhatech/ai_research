import numpy as np
import pandas as pd
import faiss
import logging
from datasets import load_dataset
from sentence_transformers import SentenceTransformer
from bertopic import BERTopic

if __package__:
    from .logging_config import configure_logging
else:
    from logging_config import configure_logging

configure_logging()
logger = logging.getLogger(__name__)

OUT_DIR = "data"
import os
os.makedirs(OUT_DIR, exist_ok=True)

logger.info("Loading paper dataset", extra={"event": "dataset_loading"})
dataset = load_dataset("CShorten/ML-ArXiv-Papers", split="train")
df = pd.DataFrame(dataset)[["title", "abstract"]].head(15000)
df["paper_text"] = (df["title"] + " " + df["abstract"]).str.replace("\n", "", regex=False).str.strip()

logger.info("Encoding paper embeddings", extra={"event": "embeddings_encoding", "context": {"paper_count": len(df)}})
model = SentenceTransformer("all-MiniLM-L6-v2")
embeddings = model.encode(df["paper_text"].to_list(), batch_size=32, show_progress_bar=True)
np.save(f"{OUT_DIR}/paper_embeddings.npy", embeddings)

logger.info("Building FAISS index", extra={"event": "index_building"})
embeddings_norm = embeddings.copy()
faiss.normalize_L2(embeddings_norm)
index = faiss.IndexFlatIP(embeddings_norm.shape[1])
index.add(embeddings_norm)
faiss.write_index(index, f"{OUT_DIR}/paper_faiss.index")

logger.info("Fitting BERTopic", extra={"event": "topic_model_training"})
topic_model = BERTopic(embedding_model=model, verbose=True)
topics, _ = topic_model.fit_transform(df["paper_text"].to_list(), embeddings)
df["topic"] = topics
df["topic_label"] = df["topic"].map(
    lambda t: topic_model.get_topic_info().set_index("Topic")["Name"].get(t, "Outlier")
)
topic_model.save(f"{OUT_DIR}/bertopic_model", serialization="pickle")

logger.info("Saving paper dataframe", extra={"event": "dataframe_saving"})
df.to_parquet(f"{OUT_DIR}/papers.parquet")

logger.info(
    "Precomputation complete",
    extra={"event": "precomputation_completed", "context": {"output_dir": OUT_DIR, "files": os.listdir(OUT_DIR)}},
)
