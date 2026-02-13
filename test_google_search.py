"""
Test Google Search API Configuration
Run this to verify your API keys are working
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

print("=" * 50)
print("Google Search API Configuration Test")
print("=" * 50)
print()

# Check environment variables
api_key = os.getenv("GOOGLE_API_KEY")
cse_id = os.getenv("GOOGLE_CSE_ID")

print("1. Environment Variables:")
print(f"   GOOGLE_API_KEY: {'✅ Set' if api_key else '❌ Not set'}")
if api_key:
    print(f"   Value: {api_key[:20]}...{api_key[-5:]}")
print(f"   GOOGLE_CSE_ID: {'✅ Set' if cse_id else '❌ Not set'}")
if cse_id:
    print(f"   Value: {cse_id}")
print()

if not api_key or not cse_id:
    print("❌ Missing credentials!")
    print("   Please add to .env file:")
    print("   GOOGLE_API_KEY=your_key_here")
    print("   GOOGLE_CSE_ID=your_cse_id_here")
    exit(1)

# Try to initialize
print("2. Initializing Google Search Client...")
try:
    from src.utils.google_search import google_search
    
    if google_search.is_available():
        print("   ✅ Google Search API initialized successfully!")
        print()
        
        # Test search
        print("3. Testing search functionality...")
        print("   Query: 'Python programming'")
        results = google_search.search("Python programming", num_results=3)
        
        if results:
            print(f"   ✅ Found {len(results)} results!")
            print()
            print("   Sample result:")
            print(f"   Title: {results[0]['title']}")
            print(f"   Snippet: {results[0]['snippet'][:100]}...")
            print(f"   Link: {results[0]['link']}")
            print()
            print("=" * 50)
            print("✅ ALL TESTS PASSED!")
            print("=" * 50)
        else:
            print("   ⚠️ No results returned (might be quota issue)")
    else:
        print("   ❌ Google Search API not available")
        
except Exception as e:
    print(f"   ❌ Error: {e}")
    print()
    print("   Possible issues:")
    print("   - Invalid API key")
    print("   - Invalid CSE ID")
    print("   - API not enabled in Google Cloud")
    print("   - Quota exceeded")
