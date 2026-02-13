"""
Test SerpAPI Configuration
Run this to verify your SerpAPI key is working
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

print("=" * 50)
print("SerpAPI Configuration Test")
print("=" * 50)
print()

# Check environment variable
api_key = os.getenv("SERPAPI_KEY")

print("1. Environment Variable:")
print(f"   SERPAPI_KEY: {'✅ Set' if api_key else '❌ Not set'}")
if api_key:
    print(f"   Value: {api_key[:15]}...{api_key[-5:]}")
print()

if not api_key:
    print("❌ Missing SerpAPI key!")
    print()
    print("   Please:")
    print("   1. Sign up at: https://serpapi.com/")
    print("   2. Get API key from dashboard")
    print("   3. Add to .env file:")
    print("      SERPAPI_KEY=your_key_here")
    exit(1)

# Try to initialize
print("2. Initializing SerpAPI Client...")
try:
    from src.utils.serpapi_search import serpapi_search
    
    if serpapi_search.is_available():
        print("   ✅ SerpAPI initialized successfully!")
        print()
        
        # Test search
        print("3. Testing search functionality...")
        print("   Query: 'Python programming'")
        results = serpapi_search.search("Python programming", num_results=3)
        
        if results:
            print(f"   ✅ Found {len(results)} results!")
            print()
            print("   Results:")
            for i, result in enumerate(results, 1):
                print(f"\n   {i}. {result['title']}")
                print(f"      {result['snippet'][:80]}...")
                print(f"      {result['link']}")
            print()
            print("=" * 50)
            print("✅ ALL TESTS PASSED!")
            print("=" * 50)
            print()
            print("Your Hybrid mode is ready to use!")
            print("Just select 'Hybrid' in the chat and ask questions!")
        else:
            print("   ⚠️ No results returned")
            print("   Possible issues:")
            print("   - Invalid API key")
            print("   - Quota exceeded (100/month free)")
            print("   - Network issue")
    else:
        print("   ❌ SerpAPI not available")
        
except Exception as e:
    print(f"   ❌ Error: {e}")
    print()
    print("   Possible issues:")
    print("   - Invalid API key")
    print("   - Network connection problem")
    print("   - Quota exceeded")
    print()
    print("   Check your API key at: https://serpapi.com/dashboard")
