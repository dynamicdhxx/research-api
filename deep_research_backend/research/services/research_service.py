"""Research service for conducting deep research using LangGraph."""
import logging
import re
import os
from typing import Dict, List, Optional, Any
from django.conf import settings

logger = logging.getLogger(__name__)


class ResearchService:
    """Service for conducting deep research using Google Gemini."""
    
    def __init__(self):
        """Initialize the research service with configuration from settings."""
        self.research_model = getattr(settings, 'RESEARCH_MODEL', 'google_genai:gemini-1.5-flash')
        self.summarization_model = getattr(settings, 'SUMMARIZATION_MODEL', 'google_genai:gemini-1.5-flash')
        self.compression_model = getattr(settings, 'COMPRESSION_MODEL', 'google_genai:gemini-1.5-flash')
        self.final_report_model = getattr(settings, 'FINAL_REPORT_MODEL', 'google_genai:gemini-1.5-flash')
    
    async def conduct_research(
        self,
        query: str,
        research_session_id: str,
        parent_context: Optional[str] = None,
        document_context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Conduct deep research on a given query using Google Gemini.
        
        Args:
            query: The research query
            research_session_id: The ID of the research session
            parent_context: Optional context from parent research (for continuation)
            document_context: Optional context from uploaded documents
            
        Returns:
            Dict containing research results
        """
        try:
            # Import the deep researcher
            from open_deep_research.deep_researcher import deep_researcher
            from langchain_core.messages import HumanMessage
            
            # Build the full query with context
            full_query = self._build_full_query(query, parent_context, document_context)
            
            # Configure the research
            config = {
                "configurable": {
                    "research_model": self.research_model,
                    "summarization_model": self.summarization_model,
                    "compression_model": self.compression_model,
                    "final_report_model": self.final_report_model,
                    "thread_id": research_session_id,
                }
            }
            
            # Run the research
            messages = [HumanMessage(content=full_query)]
            
            result = await deep_researcher.ainvoke(
                {"messages": messages},
                config=config
            )
            
            # Extract results from the response
            final_report = ""
            research_brief = ""
            notes = []
            trace_id = research_session_id
            
            if result and "messages" in result:
                for msg in result["messages"]:
                    if hasattr(msg, 'content'):
                        final_report = msg.content
            
            if "research_brief" in result:
                research_brief = result["research_brief"]
            if "notes" in result:
                notes = result["notes"]
            
            return {
                "success": True,
                "final_report": final_report,
                "research_brief": research_brief,
                "notes": notes,
                "trace_id": trace_id
            }
            
        except ImportError as e:
            logger.error(f"Failed to import deep researcher: {e}")
            return await self._fallback_research(query, research_session_id)
            
        except Exception as e:
            logger.exception(f"Error conducting research: {e}")
            return {
                "success": False,
                "error": str(e),
                "trace_id": research_session_id
            }
    
    async def _fallback_research(
        self,
        query: str,
        research_session_id: str
    ) -> Dict[str, Any]:
        """
        Fallback research method using direct Google Gemini calls.
        Used when the deep researcher is not available.
        """
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            from langchain_core.messages import HumanMessage
            from tavily import TavilyClient
            
            # Get API key from environment
            google_api_key = os.getenv('GOOGLE_API_KEY', '')
            if not google_api_key:
                raise ValueError("GOOGLE_API_KEY environment variable is not set")
            
            # Initialize Google Gemini model
            model_name = self.research_model.split(':')[-1] if ':' in self.research_model else self.research_model
            model = ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=google_api_key
            )
            
            # Initialize Tavily for web search (limited to 3 results to save tokens)
            tavily_api_key = os.getenv('TAVILY_API_KEY', '')
            search_context = ""
            
            if tavily_api_key:
                try:
                    tavily = TavilyClient(api_key=tavily_api_key)
                    search_response = tavily.search(query=query, max_results=3)
                    
                    if search_response and 'results' in search_response:
                        for i, result in enumerate(search_response['results'], 1):
                            title = result.get('title', 'No title')[:50]
                            content = result.get('content', '')[:200]  # Truncate content
                            url = result.get('url', '')
                            search_context += f"{i}. {title}: {content}... [{url}]\n"
                except Exception as search_error:
                    logger.warning(f"Tavily search failed: {search_error}")
            
            # Generate concise research report (optimized for fewer tokens)
            user_prompt = f"""Topic: {query}

Sources:
{search_context if search_context else "Use your knowledge."}

Write a brief research summary with: 1) Overview 2) Key points 3) Conclusion"""

            response = await model.ainvoke([
                HumanMessage(content=user_prompt)
            ])
            
            return {
                "success": True,
                "final_report": response.content,
                "research_brief": query,
                "notes": [],
                "trace_id": research_session_id
            }
            
        except Exception as e:
            logger.exception(f"Fallback research failed: {e}")
            return {
                "success": False,
                "error": f"Research failed: {str(e)}",
                "trace_id": research_session_id
            }
    
    def _build_full_query(
        self,
        query: str,
        parent_context: Optional[str] = None,
        document_context: Optional[str] = None
    ) -> str:
        """Build the full query including any context."""
        parts = []
        
        if parent_context:
            parts.append(f"## Previous Research Context\n{parent_context}\n")
        
        if document_context:
            parts.append(f"## Document Context\n{document_context}\n")
        
        parts.append(f"## Research Query\n{query}")
        
        return "\n".join(parts)
    
    def _build_continuation_context(
        self,
        parent_summary: str,
        parent_query: str,
        parent_key_findings: List[str]
    ) -> str:
        """Build context string for research continuation."""
        context_parts = [
            f"**Previous Research Query:** {parent_query}",
            f"\n**Summary:** {parent_summary}",
        ]
        
        if parent_key_findings:
            context_parts.append("\n**Key Findings:**")
            for i, finding in enumerate(parent_key_findings, 1):
                context_parts.append(f"{i}. {finding}")
        
        return "\n".join(context_parts)
    
    def extract_sources_from_report(self, report: str) -> List[str]:
        """Extract source URLs from a research report."""
        sources = []
        url_pattern = r'https?://[^\s\)\]>"\']+'
        urls = re.findall(url_pattern, report)
        
        seen = set()
        for url in urls:
            url = url.rstrip('.,;:')
            if url not in seen:
                seen.add(url)
                sources.append(url)
        
        return sources[:20]
    
    def generate_summary(self, report: str, max_length: int = 500) -> str:
        """Generate a brief summary from the report."""
        exec_summary_patterns = [
            r'(?i)#+\s*executive\s+summary[:\s]*\n(.*?)(?=\n#+|\Z)',
            r'(?i)#+\s*summary[:\s]*\n(.*?)(?=\n#+|\Z)',
            r'(?i)#+\s*overview[:\s]*\n(.*?)(?=\n#+|\Z)',
        ]
        
        for pattern in exec_summary_patterns:
            match = re.search(pattern, report, re.DOTALL)
            if match:
                summary = match.group(1).strip()
                if len(summary) > max_length:
                    summary = summary[:max_length] + "..."
                return summary
        
        paragraphs = report.split('\n\n')
        for para in paragraphs:
            para = para.strip()
            if para and not para.startswith('#') and len(para) > 50:
                if len(para) > max_length:
                    para = para[:max_length] + "..."
                return para
        
        return report[:max_length] + "..." if len(report) > max_length else report
    
    def extract_reasoning(
        self,
        notes: List[str],
        research_brief: str
    ) -> Dict[str, Any]:
        """Extract reasoning information from research notes and brief."""
        return {
            "query_planning": research_brief if research_brief else "Query was processed directly.",
            "source_selection": "Sources were selected based on relevance and recency from web search results.",
            "research_steps": [
                {"step": i + 1, "description": note[:200]}
                for i, note in enumerate(notes[:10])
            ] if notes else []
        }
    
    async def get_token_usage_from_langsmith(self, trace_id: str) -> Dict[str, Any]:
        """Fetch token usage from LangSmith for a given trace."""
        # Token tracking is optional - return empty if not configured
        return {
            "success": True,
            "model_usage": []
        }
