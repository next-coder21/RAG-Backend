import asyncio
import traceback
from src.rag.generator import Generator

async def generate_auto_title(generator, session_id, user_query, assistant_response, update_callback, user_id, client_id):
    """
    Background task to generate a short, clean title for a new conversation.
    """
    try:
        print(f"🔄 Auto-Title Task Started for session {session_id}")
        
        # 1. Create prompt
        prompt = f"""
        Generate a very short (3-5 words) descriptive title for this chat.
        User: {user_query}
        AI: {assistant_response[:200]}...
        Title:"""

        # 2. Get LLM response (non-streaming, low token limit)
        # Using a lock or ensuring it's safe for background
        print(f"⏳ Auto-Title: Waiting for LLM Lock...")
        # Run in a thread to avoid blocking the main event loop
        title = await asyncio.to_thread(generator.generate_simple, prompt, max_tokens=15)
        title = title.strip()
        
        # Clean up quotes if LLM added them
        title = title.replace('"', '').replace("'", "")
        print(f"🤖 Auto-Title Generated: '{title}'")

        # 3. Update Session
        if title:
            success = update_callback(session_id, user_id, client_id, title)
            print(f"💾 Auto-Title DB Update: {'Success' if success else 'Failed'}")
            
    except Exception as e:
        print(f"⚠️ Auto-Title Failed: {e}")
        traceback.print_exc()
