"""Admin configuration for research app."""
from django.contrib import admin
from .models import (
    ResearchSession, 
    ResearchSummary, 
    ResearchReasoning, 
    UploadedDocument, 
    ResearchCost
)


class ResearchSummaryInline(admin.StackedInline):
    model = ResearchSummary
    extra = 0


class ResearchReasoningInline(admin.StackedInline):
    model = ResearchReasoning
    extra = 0


class ResearchCostInline(admin.StackedInline):
    model = ResearchCost
    extra = 0


class UploadedDocumentInline(admin.TabularInline):
    model = UploadedDocument
    extra = 0
    readonly_fields = ['file_size', 'is_processed']


@admin.register(ResearchSession)
class ResearchSessionAdmin(admin.ModelAdmin):
    list_display = ['id', 'query_preview', 'status', 'user', 'is_continuation', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['query', 'final_report']
    readonly_fields = ['id', 'created_at', 'updated_at', 'completed_at', 'trace_id']
    inlines = [ResearchSummaryInline, ResearchReasoningInline, ResearchCostInline, UploadedDocumentInline]
    
    def query_preview(self, obj):
        return obj.query[:50] + '...' if len(obj.query) > 50 else obj.query
    query_preview.short_description = 'Query'


@admin.register(ResearchSummary)
class ResearchSummaryAdmin(admin.ModelAdmin):
    list_display = ['id', 'research_session', 'created_at']
    search_fields = ['summary']


@admin.register(ResearchReasoning)
class ResearchReasoningAdmin(admin.ModelAdmin):
    list_display = ['id', 'research_session', 'created_at']
    search_fields = ['query_planning', 'source_selection']


@admin.register(UploadedDocument)
class UploadedDocumentAdmin(admin.ModelAdmin):
    list_display = ['original_filename', 'file_type', 'research_session', 'is_processed', 'created_at']
    list_filter = ['file_type', 'is_processed']
    search_fields = ['original_filename']


@admin.register(ResearchCost)
class ResearchCostAdmin(admin.ModelAdmin):
    list_display = ['research_session', 'total_tokens', 'total_cost', 'created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']



