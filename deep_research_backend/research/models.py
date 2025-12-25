"""Models for the Deep Research system."""
import uuid
from django.db import models
from django.contrib.auth.models import User


class ResearchSession(models.Model):
    """Model for storing research sessions."""
    
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        IN_PROGRESS = 'in_progress', 'In Progress'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='research_sessions',
        null=True,
        blank=True
    )
    
    # Research query and result
    query = models.TextField(help_text="Original research query from user")
    research_brief = models.TextField(blank=True, help_text="Transformed research brief")
    final_report = models.TextField(blank=True, help_text="Final research report")
    
    # Status tracking
    status = models.CharField(
        max_length=20, 
        choices=Status.choices, 
        default=Status.PENDING
    )
    error_message = models.TextField(blank=True, help_text="Error message if research failed")
    
    # Research lineage (for continuation)
    parent_research = models.ForeignKey(
        'self', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='child_researches',
        help_text="Parent research session for continuation"
    )
    
    # LangSmith tracing
    trace_id = models.CharField(max_length=255, blank=True, help_text="LangSmith trace ID")
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status']),
            models.Index(fields=['trace_id']),
        ]
    
    def __str__(self):
        return f"Research: {self.query[:50]}... ({self.status})"
    
    @property
    def is_continuation(self):
        """Check if this research is a continuation of a previous one."""
        return self.parent_research is not None


class ResearchSummary(models.Model):
    """Model for storing research summaries."""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    research_session = models.OneToOneField(
        ResearchSession, 
        on_delete=models.CASCADE,
        related_name='summary'
    )
    
    # Summary content
    summary = models.TextField(help_text="High-level summary of research findings")
    key_findings = models.JSONField(
        default=list, 
        help_text="List of key findings from research"
    )
    sources = models.JSONField(
        default=list, 
        help_text="List of sources used in research"
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name_plural = "Research summaries"
    
    def __str__(self):
        return f"Summary for: {self.research_session.query[:50]}..."


class ResearchReasoning(models.Model):
    """Model for storing research reasoning/methodology."""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    research_session = models.OneToOneField(
        ResearchSession,
        on_delete=models.CASCADE,
        related_name='reasoning'
    )
    
    # Reasoning content
    query_planning = models.TextField(
        blank=True, 
        help_text="How the query was planned and broken down"
    )
    source_selection = models.TextField(
        blank=True, 
        help_text="How sources were selected and evaluated"
    )
    research_steps = models.JSONField(
        default=list, 
        help_text="List of research steps taken"
    )
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name_plural = "Research reasoning"
    
    def __str__(self):
        return f"Reasoning for: {self.research_session.query[:50]}..."


class UploadedDocument(models.Model):
    """Model for storing uploaded documents used as research context."""
    
    class FileType(models.TextChoices):
        PDF = 'pdf', 'PDF'
        TXT = 'txt', 'Text'
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    research_session = models.ForeignKey(
        ResearchSession,
        on_delete=models.CASCADE,
        related_name='documents'
    )
    
    # File information
    file = models.FileField(upload_to='research_documents/%Y/%m/%d/')
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, choices=FileType.choices)
    file_size = models.PositiveIntegerField(help_text="File size in bytes")
    
    # Extracted content
    extracted_text = models.TextField(blank=True, help_text="Text extracted from document")
    text_summary = models.TextField(blank=True, help_text="Summary of extracted text")
    
    # Processing status
    is_processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.original_filename} ({self.file_type})"


class ResearchCost(models.Model):
    """Model for tracking research cost and token usage."""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    research_session = models.OneToOneField(
        ResearchSession,
        on_delete=models.CASCADE,
        related_name='cost'
    )
    
    # Token usage
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    
    # Cost breakdown (in USD)
    input_cost = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    output_cost = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    total_cost = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    
    # Model information
    models_used = models.JSONField(
        default=list,
        help_text="List of models used with their token counts"
    )
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name_plural = "Research costs"
    
    def __str__(self):
        return f"Cost for research {self.research_session.id}: ${self.total_cost}"
    
    def calculate_totals(self):
        """Calculate total tokens and costs."""
        self.total_tokens = self.input_tokens + self.output_tokens
        self.total_cost = self.input_cost + self.output_cost
        self.save()



