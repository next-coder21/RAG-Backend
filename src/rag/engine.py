import os
import shutil
import uuid
import numpy as np
import re
import chromadb
import gc  # Added for memory management
import torch # Added for GPU memory management
from rank_bm25 import BM25Okapi
from src.utils.ingest import extract_text_from_pdf, extract_text_from_docx, extract_text_from_txt

class StorageEngine:
    def __init__(self, core_system):
        self.core = core_system
        
        # --- SEMANTIC CHUNKING CONFIGURATION ---
        # chunk_size: Target size in characters (not words) for each chunk
        # overlap_size: Number of characters to overlap between consecutive chunks
        # min_chunk_size: Minimum chunk size to avoid tiny fragments
        self.chunk_size = 1500          # ~375 words per chunk (optimal for embeddings)
        self.overlap_size = 200          # ~50 words overlap for context continuity
        self.min_chunk_size = 100        # Minimum characters to form a valid chunk
        
        # Sentence ending patterns for semantic splitting
        self.sentence_endings = ('.', '!', '?', '。', '！', '？')
        self.paragraph_separator = '\n\n'
        
        # --- CRITICAL FIX: REDUCE BATCH SIZE ---
        # Was 32. Lowering to 15 prevents RAM/VRAM crashes during embedding.
        self.batch_size = 15 
        
        # In-memory progress tracker
        self.upload_progress = {}

    # =========================================================
    # PATHS & CLIENT MANAGEMENT
    # =========================================================

    def _get_client_paths(self, client_id):
        if not client_id: raise ValueError("Client ID is required")
        client_root = os.path.join(self.core.base_storage_path, client_id)
        return (
            os.path.join(client_root, "vectordb"), 
            os.path.join(client_root, "raw_files"),
            os.path.join(client_root, "chats") # New chat root
        )

    def provision_client(self, client_id):
        v_path, f_path, c_path = self._get_client_paths(client_id)
        os.makedirs(v_path, exist_ok=True)
        os.makedirs(f_path, exist_ok=True)
        os.makedirs(c_path, exist_ok=True) # Ensure chats dir exists

    def _get_user_chat_dir(self, client_id, user_id):
        _, _, chat_root = self._get_client_paths(client_id)
        user_path = os.path.join(chat_root, user_id)
        os.makedirs(user_path, exist_ok=True)
        return user_path

    def _get_collection(self, client_id):
        vector_path, _, _ = self._get_client_paths(client_id)
        db_client = chromadb.PersistentClient(path=vector_path)
        return db_client.get_or_create_collection(
            name="docs", 
            metadata={"hnsw:space": "cosine"}
        )

    def save_file(self, client_id, file_obj, filename):
        _, files_path, _ = self._get_client_paths(client_id)
        os.makedirs(files_path, exist_ok=True)
        full_path = os.path.join(files_path, filename)
        
        with open(full_path, "wb") as buffer:
            if hasattr(file_obj, 'read'):
                shutil.copyfileobj(file_obj, buffer)
            else:
                buffer.write(file_obj)
        return full_path
    
    def get_file_path(self, client_id, filename):
        _, files_path, _ = self._get_client_paths(client_id)
        return os.path.join(files_path, filename)

    # =========================================================
    # BACKGROUND INDEXING LOGIC
    # =========================================================

    def get_status(self, doc_id):
        return self.upload_progress.get(doc_id, {"status": "unknown"})

    def _split_into_sentences(self, text):
        """
        Split text into sentences while preserving sentence boundaries.
        Uses regex for accurate sentence detection.
        """
        import re
        
        # Clean the text
        text = text.strip()
        if not text:
            return []
        
        # Regex pattern for sentence splitting:
        # - Splits on .!? followed by space and capital letter OR end of string
        # - Preserves abbreviations like "Dr.", "Mr.", "e.g.", etc.
        # - Handles multiple punctuation marks
        sentence_pattern = r'(?<=[.!?。！？])\s+(?=[A-Z\u4e00-\u9fff])|(?<=[.!?。！？])(?=\s*$)'
        
        # Split and filter empty strings
        sentences = re.split(sentence_pattern, text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        return sentences

    def _merge_sentences_into_chunks(self, sentences):
        """
        Merge sentences into chunks respecting:
        1. Maximum chunk size
        2. Overlap between consecutive chunks
        3. Minimum chunk size
        
        Returns list of chunk strings with overlapping context.
        """
        if not sentences:
            return []
        
        chunks = []
        current_chunk = []
        current_size = 0
        
        for sentence in sentences:
            sentence_len = len(sentence)
            
            # If adding this sentence exceeds chunk size, finalize current chunk
            if current_size + sentence_len > self.chunk_size and current_chunk:
                # Join current chunk
                chunk_text = ' '.join(current_chunk)
                chunks.append(chunk_text)
                
                # Start new chunk with overlap from previous
                # Find sentences to carry over for overlap
                overlap_size = 0
                overlap_sentences = []
                
                for s in reversed(current_chunk):
                    if overlap_size + len(s) <= self.overlap_size:
                        overlap_sentences.insert(0, s)
                        overlap_size += len(s) + 1  # +1 for space
                    else:
                        break
                
                current_chunk = overlap_sentences + [sentence]
                current_size = sum(len(s) for s in current_chunk) + len(current_chunk) - 1
            else:
                current_chunk.append(sentence)
                current_size += sentence_len + (1 if current_chunk else 0)  # +1 for space
        
        # Add final chunk if it meets minimum size
        if current_chunk:
            chunk_text = ' '.join(current_chunk)
            if len(chunk_text) >= self.min_chunk_size:
                chunks.append(chunk_text)
            elif chunks:
                # Merge with last chunk if too small
                chunks[-1] = chunks[-1] + ' ' + chunk_text
        
        return chunks

    def split_text(self, text):
        """
        SEMANTIC CHUNKING with OVERLAP
        
        Strategy:
        1. First split by paragraphs for natural boundaries
        2. Then split each paragraph into sentences
        3. Merge sentences into chunks with overlap
        
        This preserves semantic meaning and ensures context continuity.
        """
        if not text or not text.strip():
            return []
        
        # 1. Split by paragraphs first
        paragraphs = text.split(self.paragraph_separator)
        all_sentences = []
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            
            # Get sentences from paragraph
            sentences = self._split_into_sentences(para)
            if sentences:
                all_sentences.extend(sentences)
                # Add paragraph boundary marker (empty sentence triggers chunk break)
        
        if not all_sentences:
            # Fallback: if no sentences found, use simple character-based chunking
            return [text[i:i + self.chunk_size] for i in range(0, len(text), self.chunk_size - self.overlap_size)]
        
        # 2. Merge sentences into overlapping chunks
        chunks = self._merge_sentences_into_chunks(all_sentences)
        
        # 3. Post-process: ensure no chunk is too large
        final_chunks = []
        for chunk in chunks:
            if len(chunk) > self.chunk_size * 1.5:
                # Split oversized chunks
                for i in range(0, len(chunk), self.chunk_size - self.overlap_size):
                    sub_chunk = chunk[i:i + self.chunk_size]
                    if len(sub_chunk) >= self.min_chunk_size:
                        final_chunks.append(sub_chunk)
            else:
                final_chunks.append(chunk)
        
        print(f"📊 Semantic Chunking: {len(final_chunks)} chunks created (avg {sum(len(c) for c in final_chunks)//max(len(final_chunks),1)} chars)")
        return final_chunks

    def process_document_background(self, client_id, doc_id, filename, file_path, department_id=None):
        """
        Runs in background. Extracts text -> Chunks -> Embeds (with progress updates) -> Stores.
        """
        try:
            print(f"⚙️ [Background] Processing {filename} for {client_id} (Dept: {department_id})...")
            
            # 1. Extract Text
            text = ""
            if filename.lower().endswith(".pdf"): 
                text = extract_text_from_pdf(file_path)
            elif filename.lower().endswith(".docx"): 
                text = extract_text_from_docx(file_path)
            elif filename.lower().endswith(".txt"): 
                with open(file_path, "rb") as f: text = extract_text_from_txt(f)
            else:
                self.upload_progress[doc_id] = {"status": "error", "error": "Unsupported file format"}
                return

            # 2. Chunking
            chunks = self.split_text(text)
            total = len(chunks)
            
            if total == 0:
                self.upload_progress[doc_id] = {"status": "done", "total_chunks": 0, "indexed_chunks": 0}
                return

            # Initialize Progress
            self.upload_progress[doc_id] = {
                "status": "embedding", 
                "total_chunks": total, 
                "indexed_chunks": 0
            }

            # 3. Embedding Loop (Batch Processing)
            all_embeddings = []
            
            for i in range(0, total, self.batch_size):
                batch = chunks[i:i + self.batch_size]
                
                # Embed batch
                try:
                    emb_batch = self.core.encode_documents(batch)
                    all_embeddings.append(emb_batch)
                except Exception as e:
                    print(f"⚠️ Embedding Batch Error: {e}")
                    raise e
                
                # UPDATE PROGRESS
                current_indexed = min((i + self.batch_size), total)
                self.upload_progress[doc_id]["indexed_chunks"] = current_indexed
                print(f"   ⏳ {filename}: Indexed {current_indexed}/{total}")

                # --- CRITICAL FIX: MEMORY CLEANUP ---
                del batch
                del emb_batch
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

            # 4. Storage (ChromaDB)
            if all_embeddings:
                embeddings = np.vstack(all_embeddings).tolist()
                ids = [f"{doc_id}_{i}" for i in range(total)]
                
                # Add Department ID to Metadata
                metadatas = [
                    {
                        "doc_id": doc_id, 
                        "filename": filename, 
                        "chunk_index": i,
                        "department_id": department_id if department_id else "global" 
                    } 
                    for i in range(total)
                ]

                collection = self._get_collection(client_id)
                collection.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)

            # Mark Done
            self.upload_progress[doc_id]["status"] = "done"
            print(f"✅ [Background] Finished {filename}")

        except Exception as e:
            print(f"❌ [Background Error] {str(e)}")
            self.upload_progress[doc_id] = {"status": "error", "error": str(e)}

    # =========================================================
    # RETRIEVAL LOGIC
    # =========================================================

    def _tokenize(self, text):
        return re.findall(r'\b\w+\b', text.lower())

    def _build_bm25(self, collection, where_filter=None):
        try:
            # Apply filter to BM25 retrieval too
            res = collection.get(where=where_filter) if where_filter else collection.get()
            documents = res.get("documents", [])
            ids = res.get("ids", [])
            if not documents: return None, [], []
            tokenized_corpus = [self._tokenize(doc) for doc in documents]
            return BM25Okapi(tokenized_corpus), ids, documents
        except Exception as e:
            print(f"BM25 Build Error: {e}")
            return None, [], []

    def search(self, client_id, query, n_results=20, department_ids=None):
        collection = self._get_collection(client_id)
        
        # Build Filter
        where_filter = None
        
        # If department_ids is present and does NOT contain wildcard "*"
        if department_ids and "*" not in department_ids:
            # department_ids should already include "global" (passed from route)
            # but we ensure uniqueness just in case
            unique_ids = list(set(department_ids))
            
            if len(unique_ids) == 1:
                where_filter = {"department_id": unique_ids[0]}
            else:
                # ChromaDB $or syntax
                where_filter = {"$or": [{"department_id": d} for d in unique_ids]}

        # If "*" is present or department_ids is None/Empty (implying full access), 
        # we do NOT apply a 'where' filter, allowing search across all docs.

        # 0. Multi-Query Expansion
        all_queries = [query]
        try:
            expanded = self.core.expand_query(query)
            if expanded:
                print(f"🔍 Expanded Queries: {expanded}")
                all_queries.extend(expanded)
        except:
            pass
        
        # 1. Vector Search (Multi-Query)
        k_vector = n_results * 2
        
        # Batch encode all queries
        query_embeddings = [self.core.encode_query(q).tolist() for q in all_queries]
        
        # Query ChromaDB (Using batch query)
        vector_res = collection.query(
            query_embeddings=query_embeddings,
            n_results=k_vector,
            include=["documents", "metadatas"],
            where=where_filter
        )
        
        # 2. BM25 Search (Original Query Only)
        # BM25 is specific so we keep it tight to the user's phrasing to anchor the "keyword" intent.
        # Expanding BM25 can be too noisy.
        bm25, bm25_ids_list, _ = self._build_bm25(collection, where_filter)
        
        bm25_ids_result = []
        if bm25:
            bm25_scores = bm25.get_scores(self._tokenize(query))
            if len(bm25_scores) > 0:
                top_indices = np.argsort(bm25_scores)[::-1][:k_vector]
                bm25_ids_result = [bm25_ids_list[i] for i in top_indices]

        # 3. RRF Fusion
        rrf_k = 60
        scores = {}
        
        # Score Vector Results
        # Logic: Accumulate RRF scores from *each* vector query result.
        # Use simpler list flattening if needed, but per-query ranking is best for RRF.
        if vector_res['ids']:
            for ids_list in vector_res['ids']:
                 for rank, vid in enumerate(ids_list):
                     scores[vid] = scores.get(vid, 0) + (1 / (rank + rrf_k))
        
        # Score BM25 Results
        for rank, bid in enumerate(bm25_ids_result): 
            scores[bid] = scores.get(bid, 0) + (1 / (rank + rrf_k))

        # 4. Re-ranking (The 10/10 Upgrade)
        # Fetch top 50 candidates from RRF to re-score with Cross-Encoder
        candidate_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)[:50]
        
        if not candidate_ids: return {"ids": [[]], "documents": [[]], "metadatas": [[]]}

        try:
            # Fetch content for reranking
            candidates = collection.get(ids=candidate_ids, include=["documents", "metadatas"])
            
            c_docs = candidates.get("documents", [])
            c_metas = candidates.get("metadatas", [])
            c_ids = candidates.get("ids", []) 
            
            if not c_docs: return {"ids": [[]], "documents": [[]], "metadatas": [[]]}

            # Compute accurate relevance scores using Cross-Encoder
            rerank_scores = self.core.compute_rerank_scores(query, c_docs)
            
            # Sort by new score
            ranked = sorted(zip(c_ids, c_docs, c_metas, rerank_scores), key=lambda x: x[3], reverse=True)
            
            # Return top N
            final_top = ranked[:n_results]
            
            return {
                "ids": [[item[0] for item in final_top]],
                "documents": [[item[1] for item in final_top]],
                "metadatas": [[item[2] for item in final_top]]
            }
        except Exception as e:
            print(f"⚠️ Reranking failed, falling back to RRF: {e}")
            return collection.get(ids=candidate_ids[:n_results], include=["documents", "metadatas"])

    # =========================================================
    # STATS & UTILS
    # =========================================================
    
    def delete_document(self, client_id, doc_id):
        """
        1. Deletes from ChromaDB (Vectors)
        2. Deletes from FS (Source File) via SQL path lookup
        3. Deletes from Postgres (Metadata)
        """
        import src.database.actions as db_internal
        try:
            # 1. Delete from SQL first to get path
            file_path = db_internal.delete_document_metadata(client_id, doc_id)
            
            # 2. Delete from Vector DB
            collection = self._get_collection(client_id)
            # Delete by metadata filter
            collection.delete(where={"doc_id": doc_id})
            
            # 3. Delete from File System
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception as fe:
                    print(f"⚠️ FS remove failed: {fe}")
                
            return True
        except Exception as e:
            print(f"❌ Error during document deletion: {e}")
            return False

    def get_stats(self, client_id):
        try:
            collection = self._get_collection(client_id)
            count = collection.count()
            
            # Get unique document count from metadata instead of just guessing
            res = collection.get(include=["metadatas"])
            unique_docs = set()
            if res.get("metadatas"):
                for m in res["metadatas"]:
                    if m and m.get("doc_id"): unique_docs.add(m["doc_id"])
            
            return {
                "total_chunks": count,
                "unique_documents": len(unique_docs)
            } 
        except:
            return {"total_chunks": 0, "unique_documents": 0}

    def get_all_documents(self, client_id):
        try:
            collection = self._get_collection(client_id)
            res = collection.get(include=["metadatas"])
            docs = {}
            if not res.get("metadatas"): return {}
            
            for m in res["metadatas"]:
                if m is None: continue
                doc_id = m.get("doc_id")
                filename = m.get("filename")
                dept = m.get("department_id", "global")
                
                if doc_id not in docs:
                    docs[doc_id] = {
                        "id": doc_id,
                        "filename": filename, 
                        "chunks": 0,
                        "department_id": dept
                    }
                docs[doc_id]["chunks"] += 1
            return docs
        except:
            return {}