import threading
from src.utils.serpapi_search import serpapi_search

class Generator:
    def __init__(self, core_system, storage_engine):
        """
        :param core_system: Instance of RAGCore
        :param storage_engine: Instance of StorageEngine
        """
        self.core = core_system
        self.storage = storage_engine
        
        # Context window limits (Mistral 7B has 8192 total)
        self.max_context_window = 8192
        self.max_generation_tokens = 2048  # Reasonable for responses
        self.reserved_for_prompt = self.max_context_window - self.max_generation_tokens  # 6144 tokens

    def _count_tokens(self, text):
        """
        Calculates exact token count using the LLM's own tokenizer.
        Falls back to character approximation if core is unavailable.
        """
        try:
            if not text: return 0
            if hasattr(self.core, 'llm') and self.core.llm:
                # encode returns a list of tokens
                tokens = self.core.llm.tokenize(text.encode('utf-8'))
                return len(tokens)
        except Exception as e:
            print(f"⚠️ Tokenization error: {e}")
            
        # Fallback to rough estimate (1 token ≈ 4 chars)
        return len(text) // 4

    def _truncate_context(self, context, max_tokens):
        """
        Truncate context to fit within token limit while preserving the 
        most relevant/recent parts of the retrieved documents.
        """
        current_tokens = self._count_tokens(context)
        if current_tokens <= max_tokens:
            return context
        
        # Binary search for exact truncation point to maximize content
        low = 0
        high = len(context)
        best_context = ""
        
        # Optimize: Start from the end as we want to keep recent/relevant stuff
        # but documents are usually ranked by relevance, so keeping top is better.
        # However, for long blobs, we chop from the end.
        while low <= high:
            mid = (low + high) // 2
            candidate = context[:mid]
            if self._count_tokens(candidate) <= max_tokens:
                best_context = candidate
                low = mid + 1
            else:
                high = mid - 1
                
        return best_context + "... [Truncated for Context Window]"

    def _truncate_history(self, history, max_tokens):
        """
        Advanced history management:
        1. Keeps the most recent messages fully.
        2. Drops oldest messages until within budget.
        
        :param history: List of message dicts
        :param max_tokens: Token budget for history
        """
        if not history:
            return ""
            
        formatted_history = []
        total_tokens = 0
        
        # Process from newest to oldest
        for msg in reversed(history):
            text = f"{'User' if msg['role']=='user' else 'AI'}: {msg['content']}\n"
            msg_tokens = self._count_tokens(text)
            
            if total_tokens + msg_tokens > max_tokens:
                break
                
            formatted_history.insert(0, text)
            total_tokens += msg_tokens
            
        if not formatted_history:
            return ""
            
        prefix = "PREVIOUS CHAT:\n"
        if len(formatted_history) < len(history):
            # 10/10 Logic: Summarize what we lost
            lost_messages = history[:len(history) - len(formatted_history)]
            summary = self._summarize_history_segment(lost_messages)
            prefix = f"PREVIOUS CHAT (Condensed Context: {summary}):\n"
            
        return prefix + "".join(formatted_history)

    def _summarize_history_segment(self, messages):
        """
        Generates a one-line summary of older messages to preserve memory.
        """
        try:
            if not messages: return "None"
            
            text_to_summarize = "\n".join([f"{m['role']}: {m['content']}" for m in messages])
            prompt = f"Summarize the following chat history in exactly one short sentence, focusing on the main topics discussed: \n\n{text_to_summarize}"
            
            summary = self.generate_simple(prompt, max_tokens=60)
            return summary.replace('\n', ' ').strip()
        except Exception as e:
            print(f"⚠️ Summarization error: {e}")
            return "Early topics of conversation"

    def generate_stream(self, client_id, query, history=None, *, n_results=10, aImode='normal', department_ids=None):
        print(f"\n🔎 [Client: {client_id} (Scope: {department_ids})] Searching: {query}")

        # 1. Retrieve Context from Documents
        res = self.storage.search(client_id, query, n_results, department_ids=department_ids)
        
        chunks = res["documents"]
        # Normalize ChromaDB output (it sometimes returns list of lists)
        if chunks and isinstance(chunks, list) and len(chunks) > 0 and isinstance(chunks[0], list): 
            chunks = chunks[0]
        
        # 2. For Hybrid Mode: Add Web Search if documents are insufficient
        web_context = ""
        if aImode == 'hybrid':
            # Check if we have enough document context
            if not chunks or len(chunks) < 2:  # Less than 2 chunks = insufficient
                print("📡 Hybrid Mode: Documents insufficient, performing web search...")
                if serpapi_search.is_available():
                    search_results = serpapi_search.search(query, num_results=5)
                    if search_results:
                        web_context = "\n\n" + serpapi_search.format_results_for_context(search_results)
                        print(f"✅ Added {len(search_results)} web search results to context")
                else:
                    print("⚠️ Web search not available (API key not configured)")
        
        # Handle no context at all
        if not chunks and not web_context:
            yield "I checked your organization's documents but couldn't find relevant information."
            return

        context = "\n\n".join(chunks) if chunks else ""
        context += web_context  # Append web results if any

        # 2. Format History (DynaMemory: Recursive Summarization)
        # We no longer pre-format here; _truncate_history handles everything.

        # 3. Context Window Management (EXACT TOKEN BUDGETING)
        query_tokens = self._count_tokens(query)
        
        # Reserve tokens: query + fixed prompt overhead (~300) + generation (2048)
        available_for_context_and_history = self.reserved_for_prompt - query_tokens - 300
        
        if available_for_context_and_history < 500:
            # Query too long!
            yield "⚠️ Your query is too long for the current context window. Please try a shorter question."
            return

        # Split: 70% context, 30% history (Dynamic)
        max_context_tokens = int(available_for_context_and_history * 0.7)
        max_history_tokens = int(available_for_context_and_history * 0.3)
        
        # Manage History (Intelligent Drop)
        history_text = self._truncate_history(history, max_history_tokens)
        
        # Truncate Context
        context = self._truncate_context(context, max_context_tokens)
        
        # Log exact usage
        total_prompt_tokens = self._count_tokens(context) + self._count_tokens(history_text) + query_tokens + 300
        print(f"📊 Precise Token Budget: Prompt {total_prompt_tokens}, Generation {self.max_generation_tokens}, Total {total_prompt_tokens + self.max_generation_tokens}")

        # 4. Build Prompt
        print(f"🤖 AI Mode: {aImode}")
        prompt = self._build_prompt(aImode, history_text, context, query)

        # 5. Generate (Thread Locked via Core)
        with self.core.llm_lock:
            stream = self.core.llm(
                prompt,
                max_tokens=self.max_generation_tokens,  # FIXED: Was 10000, now 2048
                temperature=0.2,
                stream=True,
                stop=["</s>", "[/INST]"]
            )
            for output in stream:
                yield output["choices"][0]["text"]

    def generate_simple(self, prompt, max_tokens=50, temperature=0.1):
        """
        Non-streaming generation for short responses (e.g., auto-title generation).
        Used when you need a quick, short completion without streaming overhead.
        
        :param prompt: The prompt to send to the LLM
        :param max_tokens: Maximum tokens to generate (default: 50)
        :param temperature: Sampling temperature (default: 0.1 for more deterministic)
        :return: Generated text as a string
        """
        # Wrap with Mistral instruction tags
        formatted_prompt = f"<s>[INST]{prompt}[/INST]"
        
        with self.core.llm_lock:
            result = self.core.llm(
                formatted_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                stream=False,  # Non-streaming for simplicity
                stop=["</s>", "\n\n", "[/INST]"]
            )
            return result["choices"][0]["text"].strip()

    def _build_prompt(self, mode, history, context, query):
        """Build concise prompts to minimize token usage."""
        
        if mode == 'reasoning':
            return f"""[INST]
You are an AI analyst. Answer using the context and history provided.

{history}

CONTEXT:
{context}

QUESTION: {query}

INSTRUCTIONS:
1. Think step-by-step and provide detailed analysis.
2. Cite sources when possible and admit if information is missing.
3. **Use rich Markdown formatting**:
   - Use ### Headers for sections
   - Use **bold** for key findings and important terms
   - Use bullet points or numbered lists for steps and analysis points
   - Use tables for comparisons or structured data
   - Use > blockquotes for important conclusions or warnings
   - **CRITICAL**: Enclose ANY code, commands, or configuration in triple backticks (```language ... ```).
4. Make your response clear, organized, and easy to read.
[/INST]"""
        
        elif mode == 'normal':
            return f"""[INST]
You are a helpful and precise assistant. Answer based ONLY on the context below. 

{history}

CONTEXT:
{context}

QUESTION: {query}

INSTRUCTIONS:
1. Answer strictly what is asked. Do not include information about other topics unless specifically requested.
2. **ALWAYS use rich Markdown formatting** for better readability:
   - Use **bold** for important terms, UI elements, and emphasis
   - Use *italics* for subtle emphasis or notes
   - Use `inline code` for short technical terms
   - **CRITICAL**: Use triple backticks (```language ... ```) for ALL code blocks, scripts, and commands.
   - Use ### Headers to organize sections
   - Use bullet points (-) or numbered lists (1.) for steps and items
   - Use tables (| Header | Header |) for structured data like schedules, comparisons, or lists
   - Use > blockquotes for important notes or warnings
   - Add emojis where appropriate for visual appeal (e.g., 🎉 for celebrations, 📅 for dates, ✅ for confirmations)
3. For lists, schedules, or structured data, prefer **tables** over plain text for clarity.
4. If the answer isn't in the context, say "I cannot find that information in the documents."
[/INST]"""
        
        elif mode == 'hybrid':
            return f"""[INST]
You are an intelligent hybrid assistant with access to both internal documents and general knowledge.

{history}

INTERNAL DOCUMENTS CONTEXT:
{context}

QUESTION: {query}

INSTRUCTIONS:
1. **Analyze the internal documents first**:
   - If the documents contain sufficient information, use them as the primary source
   - If documents are incomplete or missing key information, note what's missing
2. **Use your general knowledge to supplement**:
   - Fill in gaps with accurate, up-to-date information
   - Provide broader context or recent developments
   - Add relevant examples or comparisons
3. **Clearly indicate sources**:
   - Use "According to your documents..." for internal information
   - Use "Based on general knowledge..." or "From recent developments..." for external information
   - Be transparent about which information comes from where
4. **ALWAYS use rich Markdown formatting**:
   - Use ### Headers to organize sections
   - Use **bold** for important terms and key findings
   - Use tables for structured data and comparisons
   - Use bullet points for lists and features
   - Use > blockquotes for important notes or citations
   - **CRITICAL**: Use triple backticks (```language ... ```) for ALL code blocks, definitions, and scripts.
   - Add emojis for visual appeal (🔍 for search, 📊 for data, ✅ for confirmations)
5. **Provide comprehensive answers**:
   - Combine document information with broader context
   - Include recent trends or developments if relevant
   - Offer practical examples and use cases
   - Mention related topics or considerations

Make your response informative, accurate, and well-sourced.
[/INST]"""
        
        elif mode == 'coding':
            return f"""[INST]
You are a senior software engineer. Generate production-ready code based on the context.

{history}

CONTEXT:
{context}

REQUEST: {query}

INSTRUCTIONS:
1. **Understand the request scope**:
   - If user says "inside the function/class/brace" or "just the function body", provide ONLY that part
   - If user provides a template/skeleton, fill in ONLY the requested section
   - Otherwise, provide complete implementation with all necessary imports and setup
2. **Provide complete, working code** - No placeholders or TODO comments.
3. **Include error handling** - Use try/catch, validation, and proper error messages.
4. **Add helpful comments** - Explain complex logic and key sections.
5. **Use markdown formatting**:
   - Use ### Headers to organize sections (e.g., "### Solution")
   - Wrap ALL code in proper code blocks with language tags (```cpp, ```python, ```javascript, etc.)
   - Use **bold** for important notes or warnings
   - Use bullet points for feature lists or explanations
   - Add inline `code` for function names or variables in explanations
6. **Follow best practices**:
   - Use modern syntax and patterns
   - Include type hints/types where applicable
   - Make code readable and maintainable
   - Optimize for the requested time/space complexity
7. **Structure your response**:
   - Brief explanation of the approach and complexity
   - Complete code implementation (or just the requested part)
   - Explanation of the algorithm/logic
   - Time and space complexity analysis (if applicable)
   - Important notes or edge cases

Make the code production-ready, efficient, and easy to understand.
[/INST]"""



# Custom

# import threading

# class Generator:
#     def __init__(self, core_system, storage_engine):
#         self.core = core_system
#         self.storage = storage_engine

#     def generate_stream(self, client_id, query, history=[], aImode="standard", department_ids=None):
#         print(f"\n🔎 [Client: {client_id}] Searching: {query}")

#         # 1. Retrieve Context
#         # Pass department_ids to search
#         res = self.storage.search(client_id, query, n_results=4, department_ids=department_ids)
#         chunks = res["documents"]
        
#         if chunks and isinstance(chunks, list) and len(chunks) > 0 and isinstance(chunks[0], list): 
#             chunks = chunks[0]
        
#         if not chunks:
#             yield "I checked your organization's documents but couldn't find relevant information."
#             return

#         context = "\n\n".join(chunks)

#         # 2. Format History (Phi-3 Style)
#         # Phi-3 works best when history is integrated into the flow
#         history_text = ""
#         if history:
#             for m in history:
#                 role = "<|user|>" if m['role'] == 'user' else "<|assistant|>"
#                 history_text += f"{role}\n{m['content']}<|end|>\n"

#         # 3. Build Prompt
#         prompt = self._build_prompt(aImode, history_text, context, query)

#         # 4. Generate
#         with self.core.llm_lock:
#             stream = self.core.llm(
#                 prompt,
#                 max_tokens=2000,   # Reasonable generation limit
#                 temperature=0.1,   # Phi-3 is smarter at lower temps
#                 stream=True,
#                 stop=["<|end|>", "<|user|>", "<|assistant|>"] # Phi-3 Stop tokens
#             )
#             for output in stream:
#                 yield output["choices"][0]["text"]

#     def _build_prompt(self, mode, history, context, query):
#         # --- PHI-3 PROMPT TEMPLATES ---
        
#         if mode == 'reasoning':
#             return f"""<|system|>
# You are a highly intelligent AI Analyst capable of complex reasoning.
# Use the provided CONTEXT to answer the USER QUESTION.

# CONTEXT DATA:
# {context}

# INSTRUCTIONS:
# 1. Analyze the relationship between the QUESTION and the CONTEXT.
# 2. If the context is missing the answer, state that clearly.
# 3. Think step-by-step.<|end|>
# {history}
# <|user|>
# {query}<|end|>
# <|assistant|>"""

#         elif mode == 'normal':
#             return f"""<|system|>
# You are a helpful and precise AI Assistant.
# Answer the user's question clearly based ONLY on the provided CONTEXT.

# CONTEXT DATA:
# {context}

# GUIDELINES:
# 1. Use the context as your primary source of truth.
# 2. If the answer is not in the documents, say "I cannot find that information."
# 3. Keep answers concise.<|end|>
# {history}
# <|user|>
# {query}<|end|>
# <|assistant|>"""

#         else: # Coding Mode
#             return f"""<|system|>
# You are a Principal Software Engineer.
# Generate production-grade code based on the user's request and the provided context.

# TECHNICAL CONTEXT:
# {context}

# RULES:
# 1. If the context contains API docs or schemas, strictly adhere to them.
# 2. Write the FULL, working code. No placeholders.
# 3. Include error handling.<|end|>
# {history}
# <|user|>
# {query}<|end|>
# <|assistant|>"""