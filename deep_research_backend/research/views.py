"""API Views for the Deep Research system."""
import logging
from django.shortcuts import get_object_or_404
from django.db.models import Sum, Count
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import (
    ResearchSession,
    ResearchSummary,
    ResearchReasoning,
    UploadedDocument,
    ResearchCost
)
from .serializers import (
    ResearchSessionListSerializer,
    ResearchSessionDetailSerializer,
    StartResearchSerializer,
    ContinueResearchSerializer,
    ResearchResponseSerializer,
    UploadedDocumentSerializer,
    UploadedDocumentCreateSerializer,
    ResearchCostSerializer,
)
from .tasks import conduct_research_task, process_uploaded_document
from .services import FileService

logger = logging.getLogger(__name__)


class ResearchSessionViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing research sessions.
    
    Provides CRUD operations and custom actions for research workflow.
    """
    queryset = ResearchSession.objects.all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['status', 'user']
    search_fields = ['query', 'final_report']
    ordering_fields = ['created_at', 'updated_at', 'completed_at']
    ordering = ['-created_at']
    
    def get_serializer_class(self):
        if self.action == 'list':
            return ResearchSessionListSerializer
        return ResearchSessionDetailSerializer
    
    def get_queryset(self):
        queryset = super().get_queryset()
        # Optionally filter by user if authenticated
        if self.request.user.is_authenticated:
            user_only = self.request.query_params.get('user_only', 'false').lower() == 'true'
            if user_only:
                queryset = queryset.filter(user=self.request.user)
        return queryset
    
    @action(detail=False, methods=['post'])
    def start(self, request):
        """
        Start a new research session.
        
        Accepts a query and optionally a parent_research_id for continuation.
        Returns the research session ID and status.
        """
        serializer = StartResearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        query = serializer.validated_data['query']
        parent_research_id = serializer.validated_data.get('parent_research_id')
        
        # Create the research session
        research_session = ResearchSession.objects.create(
            query=query,
            user=request.user if request.user.is_authenticated else None,
            parent_research=ResearchSession.objects.get(id=parent_research_id) if parent_research_id else None,
            status=ResearchSession.Status.PENDING
        )
        
        # Trigger the async research task
        conduct_research_task.delay(str(research_session.id))
        
        response_data = {
            'research_id': research_session.id,
            'status': research_session.status,
            'message': 'Research started successfully. Check status for updates.'
        }
        
        return Response(
            ResearchResponseSerializer(response_data).data,
            status=status.HTTP_202_ACCEPTED
        )
    
    @action(detail=True, methods=['post'])
    def continue_research(self, request, pk=None):
        """
        Continue an existing research session with a follow-up query.
        
        Creates a new research session linked to the parent.
        """
        parent_research = self.get_object()
        
        if parent_research.status != ResearchSession.Status.COMPLETED:
            return Response(
                {'error': 'Cannot continue from a research that is not completed'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = ContinueResearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        query = serializer.validated_data['query']
        
        # Create continuation research session
        research_session = ResearchSession.objects.create(
            query=query,
            user=request.user if request.user.is_authenticated else None,
            parent_research=parent_research,
            status=ResearchSession.Status.PENDING
        )
        
        # Trigger the async research task
        conduct_research_task.delay(str(research_session.id))
        
        response_data = {
            'research_id': research_session.id,
            'status': research_session.status,
            'message': f'Continuation research started from {parent_research.id}'
        }
        
        return Response(
            ResearchResponseSerializer(response_data).data,
            status=status.HTTP_202_ACCEPTED
        )
    
    @action(detail=True, methods=['get'])
    def status(self, request, pk=None):
        """Get the current status of a research session."""
        research = self.get_object()
        return Response({
            'id': research.id,
            'status': research.status,
            'error_message': research.error_message if research.status == 'failed' else None,
            'created_at': research.created_at,
            'completed_at': research.completed_at,
        })
    
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Cancel a pending or in-progress research session."""
        research = self.get_object()
        
        if research.status in [ResearchSession.Status.COMPLETED, ResearchSession.Status.CANCELLED]:
            return Response(
                {'error': f'Cannot cancel research with status: {research.status}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        research.status = ResearchSession.Status.CANCELLED
        research.save()
        
        return Response({
            'id': research.id,
            'status': research.status,
            'message': 'Research cancelled successfully'
        })
    
    @action(detail=True, methods=['get'])
    def lineage(self, request, pk=None):
        """
        Get the full lineage (ancestry and descendants) of a research session.
        """
        research = self.get_object()
        
        # Get ancestors
        ancestors = []
        current = research.parent_research
        while current:
            ancestors.append({
                'id': current.id,
                'query': current.query[:100],
                'status': current.status,
                'created_at': current.created_at
            })
            current = current.parent_research
        ancestors.reverse()
        
        # Get descendants
        def get_descendants(session):
            children = []
            for child in session.child_researches.all():
                children.append({
                    'id': child.id,
                    'query': child.query[:100],
                    'status': child.status,
                    'created_at': child.created_at,
                    'children': get_descendants(child)
                })
            return children
        
        descendants = get_descendants(research)
        
        return Response({
            'current': {
                'id': research.id,
                'query': research.query[:100],
                'status': research.status,
                'created_at': research.created_at
            },
            'ancestors': ancestors,
            'descendants': descendants
        })
    
    @action(detail=True, methods=['get'])
    def report(self, request, pk=None):
        """Get just the final report of a research session."""
        research = self.get_object()
        
        if research.status != ResearchSession.Status.COMPLETED:
            return Response(
                {'error': 'Research is not completed yet'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        return Response({
            'id': research.id,
            'query': research.query,
            'final_report': research.final_report,
            'completed_at': research.completed_at
        })


class DocumentUploadView(APIView):
    """
    API view for uploading documents to a research session.
    """
    parser_classes = [MultiPartParser, FormParser]
    
    def post(self, request, research_id):
        """
        Upload a document to a research session.
        
        The document will be processed asynchronously to extract text.
        """
        research_session = get_object_or_404(ResearchSession, id=research_id)
        
        # Check if research is still pending
        if research_session.status != ResearchSession.Status.PENDING:
            return Response(
                {'error': 'Can only upload documents to pending research sessions'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = UploadedDocumentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        uploaded_file = serializer.validated_data['file']
        
        # Determine file type
        file_type = FileService.get_file_type(uploaded_file.name)
        if file_type == 'unknown':
            return Response(
                {'error': 'Unsupported file type. Only PDF and TXT files are allowed.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Create the document record
        document = UploadedDocument.objects.create(
            research_session=research_session,
            file=uploaded_file,
            original_filename=uploaded_file.name,
            file_type=file_type,
            file_size=uploaded_file.size
        )
        
        # Trigger async processing
        process_uploaded_document.delay(str(document.id))
        
        return Response(
            UploadedDocumentSerializer(document).data,
            status=status.HTTP_201_CREATED
        )
    
    def get(self, request, research_id):
        """List all documents for a research session."""
        research_session = get_object_or_404(ResearchSession, id=research_id)
        documents = research_session.documents.all()
        serializer = UploadedDocumentSerializer(documents, many=True)
        return Response(serializer.data)


class DocumentDetailView(APIView):
    """API view for managing individual documents."""
    
    def get(self, request, research_id, document_id):
        """Get details of a specific document."""
        document = get_object_or_404(
            UploadedDocument,
            id=document_id,
            research_session_id=research_id
        )
        return Response(UploadedDocumentSerializer(document).data)
    
    def delete(self, request, research_id, document_id):
        """Delete a document from a research session."""
        document = get_object_or_404(
            UploadedDocument,
            id=document_id,
            research_session_id=research_id
        )
        
        # Check if research is still pending
        if document.research_session.status != ResearchSession.Status.PENDING:
            return Response(
                {'error': 'Can only delete documents from pending research sessions'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        document.file.delete()  # Delete the actual file
        document.delete()
        
        return Response(status=status.HTTP_204_NO_CONTENT)


class ResearchStatsView(APIView):
    """API view for research statistics and analytics."""
    
    def get(self, request):
        """
        Get aggregate statistics about research sessions.
        
        Optionally filter by user with ?user_only=true
        """
        queryset = ResearchSession.objects.all()
        
        if request.user.is_authenticated:
            user_only = request.query_params.get('user_only', 'false').lower() == 'true'
            if user_only:
                queryset = queryset.filter(user=request.user)
        
        # Calculate stats
        total_sessions = queryset.count()
        completed_sessions = queryset.filter(status=ResearchSession.Status.COMPLETED).count()
        failed_sessions = queryset.filter(status=ResearchSession.Status.FAILED).count()
        in_progress_sessions = queryset.filter(status=ResearchSession.Status.IN_PROGRESS).count()
        
        # Cost stats
        cost_stats = ResearchCost.objects.filter(
            research_session__in=queryset
        ).aggregate(
            total_tokens=Sum('total_tokens'),
            total_cost=Sum('total_cost'),
            total_input_tokens=Sum('input_tokens'),
            total_output_tokens=Sum('output_tokens')
        )
        
        # Continuation stats
        continuation_count = queryset.filter(parent_research__isnull=False).count()
        
        return Response({
            'total_sessions': total_sessions,
            'completed_sessions': completed_sessions,
            'failed_sessions': failed_sessions,
            'in_progress_sessions': in_progress_sessions,
            'continuation_sessions': continuation_count,
            'success_rate': (completed_sessions / total_sessions * 100) if total_sessions > 0 else 0,
            'cost_stats': {
                'total_tokens': cost_stats['total_tokens'] or 0,
                'total_input_tokens': cost_stats['total_input_tokens'] or 0,
                'total_output_tokens': cost_stats['total_output_tokens'] or 0,
                'total_cost_usd': float(cost_stats['total_cost'] or 0)
            }
        })


class HealthCheckView(APIView):
    """Health check endpoint for the API."""
    
    def get(self, request):
        """Return health status of the API."""
        return Response({
            'status': 'healthy',
            'service': 'deep-research-backend',
            'version': '1.0.0'
        })
