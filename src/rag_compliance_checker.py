import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re

from dotenv import load_dotenv
from google import genai
from google.genai.errors import ClientError
from pypdf import PdfReader


class EmbeddingCache:
    """Simple file-backed cache for embeddings keyed by model + text hash."""

    def __init__(self, model_name: str, enabled: bool = True) -> None:
        self.enabled = enabled
        safe_model = re.sub(r"[^a-zA-Z0-9_.-]", "_", model_name)
        self.path = Path(".cache") / f"embeddings_{safe_model}.json"
        self.items: dict[str, list[float]] = {}
        self.dirty = False
        if self.enabled:
            self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            raw_items = payload.get("items", {})
            if isinstance(raw_items, dict):
                self.items = raw_items
        except (json.JSONDecodeError, OSError):
            self.items = {}

    @staticmethod
    def _key_for_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, text: str) -> list[float] | None:
        if not self.enabled:
            return None
        return self.items.get(self._key_for_text(text))

    def set(self, text: str, embedding: list[float]) -> None:
        if not self.enabled:
            return
        self.items[self._key_for_text(text)] = embedding
        self.dirty = True

    def save(self) -> None:
        if not self.enabled or not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"items": self.items}
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        self.dirty = False


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def read_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages)


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 200) -> list[str]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return []

    chunks: list[str] = []
    step = max(1, chunk_size - overlap)
    for start in range(0, len(cleaned), step):
        chunk = cleaned[start : start + chunk_size]
        if chunk:
            chunks.append(chunk)
        if start + chunk_size >= len(cleaned):
            break
    return chunks


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def get_embeddings(
    client: genai.Client,
    texts: list[str],
    embedding_model: str,
    cache: EmbeddingCache | None = None,
) -> list[list[float]]:
    embeddings: list[list[float] | None] = [None] * len(texts)
    missing_indices: list[int] = []
    missing_texts: list[str] = []

    if cache is not None:
        for i, text in enumerate(texts):
            cached = cache.get(text)
            if cached is not None:
                embeddings[i] = cached
            else:
                missing_indices.append(i)
                missing_texts.append(text)
    else:
        missing_indices = list(range(len(texts)))
        missing_texts = texts

    # Gemini batch embed endpoint accepts at most 100 requests per call.
    batch_size = 100
    consumed = 0
    for start in range(0, len(missing_texts), batch_size):
        batch = missing_texts[start : start + batch_size]
        response = client.models.embed_content(
            model=embedding_model,
            contents=batch,
        )
        for item in response.embeddings:
            target_index = missing_indices[consumed]
            values = item.values
            embeddings[target_index] = values
            if cache is not None:
                cache.set(texts[target_index], values)
            consumed += 1

    if cache is not None:
        cache.save()

    # All entries are populated either from cache or API responses.
    return [e for e in embeddings if e is not None]


def keyword_overlap_score(query: str, chunk: str) -> float:
    query_terms = set(re.findall(r"[a-zA-Z0-9]+", query.lower()))
    chunk_terms = set(re.findall(r"[a-zA-Z0-9]+", chunk.lower()))
    if not query_terms or not chunk_terms:
        return 0.0
    overlap = query_terms.intersection(chunk_terms)
    return len(overlap) / len(query_terms)


def retrieve_by_keyword(policy_chunks: list[str], query: str, top_k: int = 4) -> list[str]:
    scored = []
    for chunk in policy_chunks:
        scored.append((keyword_overlap_score(query, chunk), chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in scored[:top_k]]


def select_candidate_chunks(
    policy_chunks: list[str], query: str, max_candidates: int
) -> list[str]:
    """Prefilter chunks using cheap keyword matching to reduce embedding quota usage."""
    if not policy_chunks:
        return []
    scored = []
    for chunk in policy_chunks:
        scored.append((keyword_overlap_score(query, chunk), chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in scored[:max_candidates]]


def retrieve_relevant_policy_chunks(
    client: genai.Client,
    policy_chunks: list[str],
    query: str,
    embedding_model: str,
    max_candidates: int,
    cache: EmbeddingCache | None,
    top_k: int = 4,
) -> tuple[list[str], str]:
    if not policy_chunks:
        return [], "none"

    candidate_chunks = select_candidate_chunks(policy_chunks, query, max_candidates)
    if not candidate_chunks:
        return [], "none"

    try:
        chunk_embeddings = get_embeddings(
            client, candidate_chunks, embedding_model, cache=cache
        )
        query_embedding = get_embeddings(client, [query], embedding_model, cache=cache)[0]
    except ClientError as exc:
        # Fallback retrieval keeps the RAG path usable for model compatibility/quota issues.
        exc_text = str(exc).lower()
        if (
            "not found" in exc_text
            or "not supported" in exc_text
            or "resource_exhausted" in exc_text
            or "quota exceeded" in exc_text
            or "429" in exc_text
        ):
            return retrieve_by_keyword(candidate_chunks, query, top_k=top_k), "keyword_fallback"
        raise

    scored = []
    for idx, chunk_embedding in enumerate(chunk_embeddings):
        score = cosine_similarity(query_embedding, chunk_embedding)
        scored.append((score, candidate_chunks[idx]))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in scored[:top_k]], "embedding"


def analyze_with_rag(
    client: genai.Client,
    policy_path: Path,
    submission_text: str,
    embedding_model: str,
    generation_model: str,
    max_embedding_candidates: int,
    use_embedding_cache: bool,
) -> dict:
    policy_text = read_pdf(policy_path)
    policy_chunks = chunk_text(policy_text)

    retrieval_query = (
        "Find policy statements relevant for deciding if this submission is compliant: "
        + submission_text
    )
    embedding_cache = EmbeddingCache(embedding_model, enabled=use_embedding_cache)
    retrieved_chunks, retrieval_method = retrieve_relevant_policy_chunks(
        client,
        policy_chunks,
        retrieval_query,
        embedding_model=embedding_model,
        max_candidates=max_embedding_candidates,
        cache=embedding_cache,
    )

    context = "\n\n".join(retrieved_chunks)
    prompt = f"""
You are a policy compliance assistant.
Use ONLY the retrieved policy context below.

Retrieved policy context:
{context}

Submission to evaluate:
{submission_text}

Return strict JSON with this schema:
{{
  "compliant": true/false,
  "risk_level": "low|medium|high",
  "violations": ["..."],
  "supporting_policy_quotes": ["..."],
  "reasoning": "short explanation"
}}
""".strip()

    response = client.models.generate_content(
        model=generation_model,
        contents=prompt,
    )

    text = response.text or "{}"

    try:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
        result = json.loads(text)
    except json.JSONDecodeError:
        result = {
            "compliant": False,
            "risk_level": "high",
            "violations": ["Model response was not valid JSON"],
            "supporting_policy_quotes": [],
            "reasoning": response.text or "No model output.",
        }

    result["retrieved_chunks_count"] = len(retrieved_chunks)
    result["retrieval_method"] = retrieval_method
    result["embedding_cache_enabled"] = use_embedding_cache
    return result


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Gemini RAG Policy Compliance Checker")
    parser.add_argument(
        "--policy-pdf",
        required=True,
        help="Path to policy PDF",
    )
    parser.add_argument(
        "--text-file",
        help="Path to text file to evaluate",
    )
    parser.add_argument(
        "--text",
        help="Raw text to evaluate",
    )
    parser.add_argument(
        "--embedding-model",
        default=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
        help="Embedding model for retrieval (default: gemini-embedding-001)",
    )
    parser.add_argument(
        "--generation-model",
        default=os.getenv("GENERATION_MODEL", "gemini-2.5-flash"),
        help="Generation model for compliance analysis",
    )
    parser.add_argument(
        "--max-embedding-candidates",
        type=int,
        default=int(os.getenv("MAX_EMBEDDING_CANDIDATES", "60")),
        help="Max policy chunks to embed after keyword prefilter (default: 60)",
    )
    parser.add_argument(
        "--disable-embedding-cache",
        action="store_true",
        help="Disable local disk cache for embeddings",
    )
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and add your key."
        )

    if not args.text and not args.text_file:
        raise SystemExit("Provide either --text or --text-file")

    if args.text:
        submission_text = args.text
    else:
        submission_text = read_text(Path(args.text_file))

    client = genai.Client(api_key=api_key)
    result = analyze_with_rag(
        client,
        Path(args.policy_pdf),
        submission_text,
        embedding_model=args.embedding_model,
        generation_model=args.generation_model,
        max_embedding_candidates=max(1, args.max_embedding_candidates),
        use_embedding_cache=not args.disable_embedding_cache,
    )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
