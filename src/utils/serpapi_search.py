"""
SerpAPI Integration for Web Search
Alternative to Google Custom Search API
"""

import os
import requests
from typing import List, Dict

class SerpAPIClient:
    """
    Client for SerpAPI (Google Search Results)
    Requires SERPAPI_KEY environment variable
    Free tier: 100 searches/month
    """
    
    def __init__(self):
        self.api_key = os.getenv("SERPAPI_KEY")
        self.base_url = "https://serpapi.com/search"
        
        if not self.api_key:
            print("⚠️ Warning: SerpAPI key not configured")
            print("   Sign up at https://serpapi.com/ and set SERPAPI_KEY")
            self.enabled = False
        else:
            self.enabled = True
            print("✅ SerpAPI initialized")
    
    def search(self, query: str, num_results: int = 5) -> List[Dict[str, str]]:
        """
        Perform a Google search via SerpAPI
        
        Args:
            query: Search query string
            num_results: Number of results to return
        
        Returns:
            List of dictionaries with 'title', 'snippet', 'link'
        """
        if not self.enabled:
            return []
        
        try:
            params = {
                "q": query,
                "api_key": self.api_key,
                "num": num_results,
                "engine": "google"
            }
            
            response = requests.get(self.base_url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            search_results = []
            if "organic_results" in data:
                for item in data["organic_results"][:num_results]:
                    search_results.append({
                        'title': item.get('title', ''),
                        'snippet': item.get('snippet', ''),
                        'link': item.get('link', '')
                    })
            
            print(f"🔍 SerpAPI: Found {len(search_results)} results for '{query}'")
            return search_results
            
        except requests.exceptions.RequestException as e:
            print(f"❌ SerpAPI error: {e}")
            return []
        except Exception as e:
            print(f"❌ Unexpected error in SerpAPI: {e}")
            return []
    
    def format_results_for_context(self, results: List[Dict[str, str]]) -> str:
        """Format search results into a context string for the LLM"""
        if not results:
            return ""
        
        context = "WEB SEARCH RESULTS:\n\n"
        for i, result in enumerate(results, 1):
            context += f"{i}. {result['title']}\n"
            context += f"   {result['snippet']}\n"
            context += f"   Source: {result['link']}\n\n"
        
        return context
    
    def is_available(self) -> bool:
        """Check if SerpAPI is available"""
        return self.enabled


# Global instance
serpapi_search = SerpAPIClient()
