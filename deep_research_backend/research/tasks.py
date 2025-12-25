"""Celery tasks for async research execution."""
import logging
import asyncio
from celery import shared_task
from django.utils import timezone
from django.db import transaction

logger = logging.getLogger(__name__)


def run_async(coro):
    """Helper to run async code in sync context."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def conduct_research_task(self, research_session_id: str):
    """
    Celery task to conduct deep research asynchronously.
    
    Args:
        research_session_id: The UUID of the ResearchSession
    """
    from .models import ResearchSession, ResearchSummary, ResearchReasoning, ResearchCost
    from .services import ResearchService, CostService
    
    logger.info(f"Starting research task for session: {research_session_id}")
    
    try:
        # Get the research session
        research_session = ResearchSession.objects.get(id=research_session_id)
        
        # Update status to in_progress
        research_session.status = ResearchSession.Status.IN_PROGRESS
        research_session.save()
        
        # Initialize research service
        service = ResearchService()
        
        # Build parent context if this is a continuation
        parent_context = None
        if research_session.parent_research:
            parent = research_session.parent_research
            parent_summary = ""
            parent_key_findings = []
            
            if hasattr(parent, 'summary') and parent.summary:
                parent_summary = parent.summary.summary
                parent_key_findings = parent.summary.key_findings
            
            parent_context = service._build_continuation_context(
                parent_summary=parent_summary or "Previous research completed.",
                parent_query=parent.query,
                parent_key_findings=parent_key_findings
            )
        
        # Build document context if files are uploaded
        document_context = None
        documents = research_session.documents.filter(is_processed=True)
        if documents.exists():
            doc_summaries = []
            for doc in documents:
                if doc.text_summary:
                    doc_summaries.append(f"### {doc.original_filename}\n{doc.text_summary}")
            if doc_summaries:
                document_context = "\n\n".join(doc_summaries)
        
        # Conduct the research
        result = run_async(service.conduct_research(
            query=research_session.query,
            research_session_id=str(research_session.id),
            parent_context=parent_context,
            document_context=document_context
        ))
        
        if result["success"]:
            # Update research session with results
            research_session.final_report = result["final_report"]
            research_session.research_brief = result["research_brief"]
            research_session.trace_id = result["trace_id"]
            research_session.status = ResearchSession.Status.COMPLETED
            research_session.completed_at = timezone.now()
            research_session.save()
            
            # Create summary
            sources = service.extract_sources_from_report(result["final_report"])
            summary_text = service.generate_summary(result["final_report"])
            
            # Extract key findings (from notes or report)
            key_findings = []
            for note in result.get("notes", [])[:5]:
                if note and len(note) > 10:
                    finding = note[:200] + "..." if len(note) > 200 else note
                    key_findings.append(finding)
            
            ResearchSummary.objects.create(
                research_session=research_session,
                summary=summary_text,
                key_findings=key_findings,
                sources=sources
            )
            
            # Create reasoning
            reasoning_data = service.extract_reasoning(
                notes=result.get("notes", []),
                research_brief=result.get("research_brief", "")
            )
            
            ResearchReasoning.objects.create(
                research_session=research_session,
                query_planning=reasoning_data["query_planning"],
                source_selection=reasoning_data["source_selection"],
                research_steps=reasoning_data["research_steps"]
            )
            
            # Fetch and store cost information
            token_result = run_async(service.get_token_usage_from_langsmith(result["trace_id"]))
            
            if token_result["success"] and token_result["model_usage"]:
                cost_data = CostService.aggregate_costs(token_result["model_usage"])
                
                ResearchCost.objects.create(
                    research_session=research_session,
                    input_tokens=cost_data["input_tokens"],
                    output_tokens=cost_data["output_tokens"],
                    total_tokens=cost_data["total_tokens"],
                    input_cost=cost_data["input_cost"],
                    output_cost=cost_data["output_cost"],
                    total_cost=cost_data["total_cost"],
                    models_used=cost_data["models_used"]
                )
            else:
                # Create cost record with zero values if we couldn't get usage
                ResearchCost.objects.create(
                    research_session=research_session,
                    input_tokens=0,
                    output_tokens=0,
                    total_tokens=0,
                    models_used=[]
                )
            
            logger.info(f"Research completed successfully for session: {research_session_id}")
            return {"status": "completed", "research_session_id": research_session_id}
            
        else:
            # Research failed
            research_session.status = ResearchSession.Status.FAILED
            research_session.error_message = result.get("error", "Unknown error occurred")
            research_session.trace_id = result.get("trace_id", "")
            research_session.save()
            
            logger.error(f"Research failed for session {research_session_id}: {result.get('error')}")
            return {"status": "failed", "error": result.get("error")}
            
    except ResearchSession.DoesNotExist:
        logger.error(f"Research session not found: {research_session_id}")
        return {"status": "error", "error": "Research session not found"}
        
    except Exception as e:
        logger.exception(f"Error in research task: {e}")
        
        # Update session status
        try:
            research_session = ResearchSession.objects.get(id=research_session_id)
            research_session.status = ResearchSession.Status.FAILED
            research_session.error_message = str(e)
            research_session.save()
        except:
            pass
        
        # Retry the task
        raise self.retry(exc=e)


@shared_task
def process_uploaded_document(document_id: str):
    """
    Celery task to process an uploaded document.
    
    Args:
        document_id: The UUID of the UploadedDocument
    """
    from .models import UploadedDocument
    from .services import FileService
    
    logger.info(f"Processing document: {document_id}")
    
    try:
        document = UploadedDocument.objects.get(id=document_id)
        
        # Extract text from the document
        document.file.seek(0)
        extracted_text, error = FileService.extract_text(
            document.file,
            document.file_type
        )
        
        if error:
            document.processing_error = error
            document.save()
            logger.error(f"Error extracting text from document {document_id}: {error}")
            return {"status": "error", "error": error}
        
        document.extracted_text = extracted_text
        
        # Summarize the text
        if extracted_text:
            summary = run_async(FileService.summarize_text(extracted_text))
            document.text_summary = summary
        
        document.is_processed = True
        document.save()
        
        logger.info(f"Document processed successfully: {document_id}")
        return {"status": "completed", "document_id": document_id}
        
    except UploadedDocument.DoesNotExist:
        logger.error(f"Document not found: {document_id}")
        return {"status": "error", "error": "Document not found"}
        
    except Exception as e:
        logger.exception(f"Error processing document: {e}")
        
        try:
            document = UploadedDocument.objects.get(id=document_id)
            document.processing_error = str(e)
            document.save()
        except:
            pass
        
        return {"status": "error", "error": str(e)}


@shared_task
def cleanup_old_research_sessions(days_old: int = 30):
    """
    Celery task to clean up old research sessions.
    
    Args:
        days_old: Number of days after which to clean up sessions
    """
    from .models import ResearchSession
    from datetime import timedelta
    
    cutoff_date = timezone.now() - timedelta(days=days_old)
    
    # Get old sessions
    old_sessions = ResearchSession.objects.filter(
        created_at__lt=cutoff_date,
        status__in=[ResearchSession.Status.FAILED, ResearchSession.Status.CANCELLED]
    )
    
    count = old_sessions.count()
    old_sessions.delete()
    
    logger.info(f"Cleaned up {count} old research sessions")
    return {"deleted_count": count}



