import os
import torch
import threading
from sentence_transformers import SentenceTransformer, CrossEncoder
from llama_cpp import Llama

class RAGCore:
    def __init__(
        self,
        llm_path,
        # CHANGED: Switch to Nomic for 8k context (crucial for tables/OCR)
        embed_model="nomic-ai/nomic-embed-text-v1.5", 
        base_storage_path="./client_storage"
    ):
        print("\n===== INIT RAG CORE RESOURCES =====")
        self.base_storage_path = base_storage_path
        os.makedirs(self.base_storage_path, exist_ok=True)
        
        # --- THREAD SAFETY ---
        # Crucial: Llama.cpp is not thread-safe for parallel generation
        self.llm_lock = threading.Lock()

        # --- DEVICE CONFIG ---
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"🔹 Compute Device: {self.device}")

        # --- LOAD EMBEDDER ---
        print(f"🔹 Loading Shared Embedding Model: {embed_model}")
        # trust_remote_code=True is required for Nomic architectures
        self.embedder = SentenceTransformer(embed_model, trust_remote_code=True, device=self.device)

        # --- LOAD RERANKER ---
        print(f"🔹 Loading Reranker: cross-encoder/ms-marco-MiniLM-L-6-v2")
        self.reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device=self.device)

        # --- LOAD LLM ---
        print(f"🔹 Loading Shared LLM: {os.path.basename(llm_path)}")
        self.llm = Llama(
            model_path=llm_path,
            n_ctx=8192,     # Reverted to 8k for stability
            n_gpu_layers=-1,  # Offload all layers to GPU
            verbose=False,
            stream=True
        )
        print("✅ Core Systems Online\n")

    def encode_documents(self, texts):
        """
        Wrapper to encode documents for storage.
        Nomic requires the prefix 'search_document: '
        """
        # Add specific Nomic prefix
        prefixed_texts = [f"search_document: {t}" for t in texts]
        return self.embedder.encode(prefixed_texts, convert_to_numpy=True)

    def encode_query(self, query):
        """
        Wrapper to encode user query for search.
        Nomic requires the prefix 'search_query: '
        """
        # Add specific Nomic prefix
        return self.embedder.encode(f"search_query: {query}", convert_to_numpy=True)

    def compute_rerank_scores(self, query, documents):
        """
        Computes relevance scores for (query, doc) pairs using CrossEncoder.
        Higher score = more relevant.
        """
        if not documents: return []
        pairs = [[query, doc] for doc in documents]
        return self.reranker.predict(pairs)

    def expand_query(self, query):
        """
        Generates 3 synonymous search queries using the LLM to improve recall.
        """
        prompt = f"""[INST] You are a helpful AI. Generate 3 different search queries based on the user's question to retrieve relevant documents. 
User Question: "{query}"

Output ONLY the 3 queries, one per line. Do not number them. [/INST]
"""
        try:
            with self.llm_lock:
                output = self.llm(
                    prompt, 
                    max_tokens=64, 
                    stop=["\n\n", "[/INST]", "User Question:"], 
                    echo=False,
                    temperature=0.7
                )
            
            text = output['choices'][0]['text'].strip()
            # Clean up result (remove numbers, bullets, empty lines)
            queries = [line.strip().lstrip('-1234567890. ') for line in text.split('\n') if line.strip()]
            return queries[:3]
        except Exception as e:
            print(f"⚠️ Query Expansion Failed: {e}")
            return [query]


# Custom

# import os
# import torch
# import threading
# from sentence_transformers import SentenceTransformer
# from llama_cpp import Llama

# class RAGCore:
#     def __init__(
#         self,
#         llm_path,
#         # Nomic is excellent for RAG. 
#         embed_model="nomic-ai/nomic-embed-text-v1.5", 
#         base_storage_path="./client_storage"
#     ):
#         print("\n===== INIT RAG CORE RESOURCES (PHI-3 CONFIG) =====")
#         self.base_storage_path = base_storage_path
#         os.makedirs(self.base_storage_path, exist_ok=True)
        
#         # --- THREAD SAFETY ---
#         self.llm_lock = threading.Lock()

#         # --- DEVICE CONFIG ---
#         self.device = "cuda" if torch.cuda.is_available() else "cpu"
#         print(f"🔹 Compute Device: {self.device}")

#         # --- LOAD EMBEDDER ---
#         print(f"🔹 Loading Shared Embedding Model: {embed_model}")
#         self.embedder = SentenceTransformer(embed_model, trust_remote_code=True, device=self.device)

#         # --- LOAD LLM (Phi-3-Mini) ---
#         print(f"🔹 Loading Shared LLM: {os.path.basename(llm_path)}")
        
#         # RTX 3050 6GB Specific Settings:
#         # Model Size (Q4_K_M): ~2.4 GB
#         # Embedder Size: ~0.5 GB
#         # System Overhead: ~1.0 GB
#         # Remaining for Context: ~2.1 GB -> Approx 8k-10k context limit.
        
#         self.llm = Llama(
#             model_path=llm_path,
#             n_ctx=10000,       # MATCHING NOMIC LIMIT. Going higher (e.g. 128k) will OOM on 6GB VRAM.
#             n_gpu_layers=-1,  # -1 = Offload ALL layers to GPU (Phi-3 fits easily)
#             verbose=False,
#             n_batch=512,      # Lower batch size slightly for stability
#             stream=True
#         )
#         print("✅ Core Systems Online\n")

#     def encode_documents(self, texts):
#         # Nomic prefix for indexing
#         prefixed_texts = [f"search_document: {t}" for t in texts]
#         return self.embedder.encode(prefixed_texts, convert_to_numpy=True)

#     def encode_query(self, query):
#         # Nomic prefix for searching
#         return self.embedder.encode(f"search_query: {query}", convert_to_numpy=True)

# import os
# import torch
# import threading
# from sentence_transformers import SentenceTransformer
# from llama_cpp import Llama

# class RAGCore:
#     def __init__(
#         self,
#         llm_path,
#         # CHANGED: Switched to BGE Small v1.5 (High performance, very low VRAM usage)
#         embed_model="BAAI/bge-small-en-v1.5", 
#         base_storage_path="./client_storage"
#     ):
#         print("\n===== INIT RAG CORE RESOURCES (PHI-3 + BGE) =====")
#         self.base_storage_path = base_storage_path
#         os.makedirs(self.base_storage_path, exist_ok=True)
        
#         # --- THREAD SAFETY ---
#         self.llm_lock = threading.Lock()

#         # --- DEVICE CONFIG ---
#         self.device = "cuda" if torch.cuda.is_available() else "cpu"
#         print(f"🔹 Compute Device: {self.device}")

#         # --- LOAD EMBEDDER ---
#         print(f"🔹 Loading Shared Embedding Model: {embed_model}")
#         # BGE-small is very light (~130MB) and fast on RTX 3050
#         self.embedder = SentenceTransformer(embed_model, device=self.device)

#         # --- LOAD LLM (Phi-3-Mini) ---
#         print(f"🔹 Loading Shared LLM: {os.path.basename(llm_path)}")
        
#         # BGE Small (384 dim) takes much less VRAM than Nomic (768 dim), 
#         # so we have slightly more room for context, but we keep it safe at 8192.
#         self.llm = Llama(
#             model_path=llm_path,
#             n_ctx=8192,       
#             n_gpu_layers=-1,  
#             verbose=False,
#             n_batch=512,      
#             stream=True
#         )
#         print("✅ Core Systems Online\n")

#     def encode_documents(self, texts):
#         """
#         Wrapper to encode documents for storage.
#         BGE v1.5 does NOT need a prefix for documents.
#         """
#         # No prefix needed for BGE documents
#         return self.embedder.encode(texts, convert_to_numpy=True)

#     def encode_query(self, query):
#         """
#         Wrapper to encode user query for search.
#         BGE v1.5 REQUIRE specific instruction for retrieval tasks.
#         """
#         # Specific BGE instruction prefix
#         instruction = "Represent this sentence for searching relevant passages: "
#         return self.embedder.encode(f"{instruction}{query}", convert_to_numpy=True)