"""URL configuration for the Research API."""
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    ResearchSessionViewSet,
    DocumentUploadView,
    DocumentDetailView,
    ResearchStatsView,
    HealthCheckView,
)

# Create router for ViewSets
router = DefaultRouter()
router.register(r'sessions', ResearchSessionViewSet, basename='research-session')

urlpatterns = [
    # Health check
    path('health/', HealthCheckView.as_view(), name='health-check'),
    
    # Statistics
    path('stats/', ResearchStatsView.as_view(), name='research-stats'),
    
    # Document management
    path(
        'sessions/<uuid:research_id>/documents/',
        DocumentUploadView.as_view(),
        name='document-upload'
    ),
    path(
        'sessions/<uuid:research_id>/documents/<uuid:document_id>/',
        DocumentDetailView.as_view(),
        name='document-detail'
    ),
    
    # Include router URLs
    path('', include(router.urls)),
]

# API Endpoints Summary:
# ----------------------
# GET    /api/health/                                    - Health check
# GET    /api/stats/                                     - Research statistics
#
# Research Sessions:
# GET    /api/sessions/                                  - List all research sessions
# POST   /api/sessions/                                  - Create research session (not used, use /start/)
# GET    /api/sessions/{id}/                             - Get research session details
# DELETE /api/sessions/{id}/                             - Delete research session
# POST   /api/sessions/start/                            - Start new research
# POST   /api/sessions/{id}/continue_research/           - Continue existing research
# GET    /api/sessions/{id}/status/                      - Get research status
# POST   /api/sessions/{id}/cancel/                      - Cancel research
# GET    /api/sessions/{id}/lineage/                     - Get research lineage
# GET    /api/sessions/{id}/report/                      - Get final report
#
# Documents:
# GET    /api/sessions/{id}/documents/                   - List documents for session
# POST   /api/sessions/{id}/documents/                   - Upload document
# GET    /api/sessions/{id}/documents/{doc_id}/          - Get document details
# DELETE /api/sessions/{id}/documents/{doc_id}/          - Delete document
