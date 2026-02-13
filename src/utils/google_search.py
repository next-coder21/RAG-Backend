"""
Google Custom Search API Integration
Provides web search functionality for Hybrid mode
"""

import os
from typing import List, Dict, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

class GoogleSearchClient:
    """
    Client for Google Custom Search API
    Requires:
    - GOOGLE_API_KEY environment variable
    - GOOGLE_CSE_ID (Custom Search Engine ID) environment variable
    """
    
    def __init__(self):
        self.api_key = os.getenv("GOOGLE_API_KEY")
        self.cse_id = os.getenv("GOOGLE_CSE_ID")
        
        if not self.api_key or not self.cse_id:
            print("⚠️ Warning: Google Search API credentials not configured")
            print("   Set GOOGLE_API_KEY and GOOGLE_CSE_ID environment variables")
            self.enabled = False
        else:
            self.enabled = True
            try:
                self.service = build("customsearch", "v1", developerKey=self.api_key)
                print("✅ Google Search API initialized")
            except Exception as e:
                print(f"❌ Failed to initialize Google Search API: {e}")
                self.enabled = False
    
    def search(self, query: str, num_results: int = 5) -> List[Dict[str, str]]:
        """
        Perform a Google search and return results
        
        Args:
            query: Search query string
            num_results: Number of results to return (max 10)
        
        Returns:
            List of dictionaries with 'title', 'snippet', 'link'
        """
        if not self.enabled:
            return []
        
        try:
            # Perform search
            result = self.service.cse().list(
                q=query,
                cx=self.cse_id,
                num=min(num_results, 10)  # API limit is 10
            ).execute()
            
            # Extract relevant information
            search_results = []
            if 'items' in result:
                for item in result['items']:
                    search_results.append({
                        'title': item.get('title', ''),
                        'snippet': item.get('snippet', ''),
                        'link': item.get('link', '')
                    })
            
            print(f"🔍 Google Search: Found {len(search_results)} results for '{query}'")
            return search_results
            
        except HttpError as e:
            print(f"❌ Google Search API error: {e}")
            return []
        except Exception as e:
            print(f"❌ Unexpected error in Google Search: {e}")
            return []
    
    def format_results_for_context(self, results: List[Dict[str, str]]) -> str:
        """
        Format search results into a context string for the LLM
        
        Args:
            results: List of search result dictionaries
        
        Returns:
            Formatted string with search results
        """
        if not results:
            return ""
        
        context = "WEB SEARCH RESULTS:\n\n"
        for i, result in enumerate(results, 1):
            context += f"{i}. {result['title']}\n"
            context += f"   {result['snippet']}\n"
            context += f"   Source: {result['link']}\n\n"
        
        return context
    
    def is_available(self) -> bool:
        """Check if Google Search is available"""
        return self.enabled


# Global instance
google_search = GoogleSearchClient()
