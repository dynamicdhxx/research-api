"""Serializers for the Deep Research API."""
from rest_framework import serializers
from .models import (
    ResearchSession, 
    ResearchSummary, 
    ResearchReasoning, 
    UploadedDocument, 
    ResearchCost
)


class ResearchCostSerializer(serializers.ModelSerializer):
    """Serializer for ResearchCost model."""
    
    class Meta:
        model = ResearchCost
        fields = [
            'input_tokens',
            'output_tokens',
            'total_tokens',
            'input_cost',
            'output_cost',
            'total_cost',
            'models_used',
        ]


class ResearchSummarySerializer(serializers.ModelSerializer):
    """Serializer for ResearchSummary model."""
    
    class Meta:
        model = ResearchSummary
        fields = [
            'summary',
            'key_findings',
            'sources',
        ]


class ResearchReasoningSerializer(serializers.ModelSerializer):
    """Serializer for ResearchReasoning model."""
    
    class Meta:
        model = ResearchReasoning
        fields = [
            'query_planning',
            'source_selection',
            'research_steps',
        ]


class UploadedDocumentSerializer(serializers.ModelSerializer):
    """Serializer for UploadedDocument model."""
    
    class Meta:
        model = UploadedDocument
        fields = [
            'id',
            'original_filename',
            'file_type',
            'file_size',
            'text_summary',
            'is_processed',
            'created_at',
        ]
        read_only_fields = ['id', 'file_size', 'is_processed', 'created_at']


class UploadedDocumentCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating UploadedDocument."""
    
    class Meta:
        model = UploadedDocument
        fields = ['file']
    
    def validate_file(self, value):
        """Validate uploaded file type and size."""
        allowed_extensions = ['.pdf', '.txt']
        max_size = 10 * 1024 * 1024  # 10 MB
        
        # Check file extension
        ext = '.' + value.name.split('.')[-1].lower()
        if ext not in allowed_extensions:
            raise serializers.ValidationError(
                f"File type not allowed. Allowed types: {', '.join(allowed_extensions)}"
            )
        
        # Check file size
        if value.size > max_size:
            raise serializers.ValidationError(
                f"File too large. Maximum size is {max_size / (1024*1024)} MB"
            )
        
        return value


class ResearchSessionListSerializer(serializers.ModelSerializer):
    """Serializer for listing research sessions."""
    
    is_continuation = serializers.BooleanField(read_only=True)
    document_count = serializers.SerializerMethodField()
    
    class Meta:
        model = ResearchSession
        fields = [
            'id',
            'query',
            'status',
            'is_continuation',
            'parent_research',
            'document_count',
            'created_at',
            'completed_at',
        ]
    
    def get_document_count(self, obj):
        return obj.documents.count()


class ResearchSessionDetailSerializer(serializers.ModelSerializer):
    """Detailed serializer for research session with all related data."""
    
    summary = ResearchSummarySerializer(read_only=True)
    reasoning = ResearchReasoningSerializer(read_only=True)
    cost = ResearchCostSerializer(read_only=True)
    documents = UploadedDocumentSerializer(many=True, read_only=True)
    is_continuation = serializers.BooleanField(read_only=True)
    parent_query = serializers.SerializerMethodField()
    child_count = serializers.SerializerMethodField()
    
    class Meta:
        model = ResearchSession
        fields = [
            'id',
            'query',
            'research_brief',
            'final_report',
            'status',
            'error_message',
            'is_continuation',
            'parent_research',
            'parent_query',
            'child_count',
            'trace_id',
            'summary',
            'reasoning',
            'cost',
            'documents',
            'created_at',
            'updated_at',
            'completed_at',
        ]
    
    def get_parent_query(self, obj):
        if obj.parent_research:
            return obj.parent_research.query
        return None
    
    def get_child_count(self, obj):
        return obj.child_researches.count()


class StartResearchSerializer(serializers.Serializer):
    """Serializer for starting a new research session."""
    
    query = serializers.CharField(
        max_length=5000,
        help_text="The research query to investigate"
    )
    parent_research_id = serializers.UUIDField(
        required=False,
        allow_null=True,
        help_text="Optional parent research ID for continuation"
    )
    
    def validate_parent_research_id(self, value):
        """Validate that parent research exists and is completed."""
        if value:
            try:
                parent = ResearchSession.objects.get(id=value)
                if parent.status != ResearchSession.Status.COMPLETED:
                    raise serializers.ValidationError(
                        "Cannot continue from a research that is not completed"
                    )
            except ResearchSession.DoesNotExist:
                raise serializers.ValidationError(
                    "Parent research session not found"
                )
        return value


class ContinueResearchSerializer(serializers.Serializer):
    """Serializer for continuing a research session."""
    
    query = serializers.CharField(
        max_length=5000,
        help_text="Additional query to extend the research"
    )


class ResearchResponseSerializer(serializers.Serializer):
    """Serializer for research start/continue response."""
    
    research_id = serializers.UUIDField()
    status = serializers.CharField()
    message = serializers.CharField()



