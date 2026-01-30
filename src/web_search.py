"""
Web Search
==========
DuckDuckGo-based web search with smart query detection.
"""

import httpx
import re
from urllib.parse import quote_plus
from .config import Config


class WebSearcher:
    """Web search using DuckDuckGo HTML."""
    
    SEARCH_TRIGGERS = {
        "latest", "recent", "current", "today", "yesterday", "this week",
        "this month", "this year", "2024", "2025", "2026", "new", "update",
        "news", "happened", "happening", "event", "released", "launched",
        "price", "cost", "stock", "weather", "score", "result",
        "who is", "what is", "where is", "when did", "how to",
    }
    
    NO_SEARCH_PATTERNS = [
        r'^(hi|hello|hey|thanks|thank you)',
        r'^(write|create|generate|make).*code',
        r'^(explain|summarize|translate)',
        r'(the document|the file|attached|uploaded)',
    ]
    
    def __init__(self, config: Config):
        self.config = config
    
    def needs_search(self, query: str, has_attachment: bool = False) -> tuple[bool, str]:
        """Determine if web search would help."""
        if has_attachment:
            return False, ""
        
        query_lower = query.lower().strip()
        
        for pattern in self.NO_SEARCH_PATTERNS:
            if re.match(pattern, query_lower):
                return False, ""
        
        for trigger in self.SEARCH_TRIGGERS:
            if trigger in query_lower:
                return True, f"Searching for: {trigger}..."
        
        if "?" in query and len(query.split()) > 3:
            factual_words = ["who", "what", "when", "where", "how many", "which"]
            if any(w in query_lower for w in factual_words):
                return True, "Searching for factual info..."
        
        return False, ""
    
    async def search(self, query: str, max_results: int = None) -> list[dict]:
        """Search DuckDuckGo and return results."""
        max_results = max_results or self.config.max_search_results
        
        try:
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, headers=headers, follow_redirects=True)
                
                if response.status_code != 200:
                    return []
                
                html = response.text
                results = []
                
                # Parse results
                pattern = r'<a class="result__a"[^>]*href="([^"]*)"[^>]*>([^<]*)</a>'
                matches = re.findall(pattern, html)
                
                for href, title in matches[:max_results]:
                    if href.startswith("//duckduckgo.com/l/"):
                        url_match = re.search(r'uddg=([^&]+)', href)
                        if url_match:
                            from urllib.parse import unquote
                            href = unquote(url_match.group(1))
                    
                    if title.strip():
                        results.append({
                            "title": title.strip(),
                            "url": href,
                            "snippet": ""
                        })
                
                return results
        except Exception as e:
            return [{"title": "Search Error", "url": "", "snippet": str(e)[:100]}]
    
    async def fetch_page(self, url: str, max_chars: int = 2000) -> str:
        """Fetch page content for context."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                headers = {"User-Agent": "Mozilla/5.0"}
                response = await client.get(url, headers=headers, follow_redirects=True)
                
                if response.status_code != 200:
                    return ""
                
                html = response.text
                
                # Strip tags
                text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL)
                text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL)
                text = re.sub(r'<[^>]+>', ' ', text)
                text = re.sub(r'\s+', ' ', text)
                text = text.strip()
                
                return text[:max_chars]
        except:
            return ""
    
    def format_results_for_context(self, results: list[dict], 
                                  page_contents: list[str] = None) -> str:
        """Format search results for LLM context."""
        if not results:
            return ""
        
        lines = ["[Web Search Results]"]
        for i, r in enumerate(results):
            lines.append(f"{i+1}. {r['title']}")
            lines.append(f"   URL: {r['url']}")
            if page_contents and i < len(page_contents) and page_contents[i]:
                lines.append(f"   Content: {page_contents[i][:300]}...")
        
        return "\n".join(lines)
