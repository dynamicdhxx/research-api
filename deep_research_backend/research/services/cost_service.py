"""Cost tracking service for monitoring LLM token usage and costs."""
import logging
from decimal import Decimal
from typing import Dict, List
from django.conf import settings

logger = logging.getLogger(__name__)


class CostService:
    """Service for tracking and calculating LLM costs."""
    
    # Google Gemini pricing per 1000 tokens
    DEFAULT_PRICING = {
        'gemini-1.5-flash': {'input': 0.000075, 'output': 0.0003},
        'gemini-1.5-pro': {'input': 0.00125, 'output': 0.005},
        'gemini-1.0-pro': {'input': 0.0005, 'output': 0.0015},
    }
    
    @classmethod
    def get_pricing(cls) -> Dict:
        """Get token pricing from settings or use defaults."""
        return getattr(settings, 'TOKEN_PRICING', cls.DEFAULT_PRICING)
    
    @classmethod
    def get_model_pricing(cls, model_name: str) -> Dict[str, float]:
        """
        Get pricing for a specific model.
        
        Args:
            model_name: The model name (can include provider prefix like 'google_genai:gemini-1.5-flash')
            
        Returns:
            Dict with 'input' and 'output' prices per 1000 tokens
        """
        # Remove provider prefix if present
        if ':' in model_name:
            model_name = model_name.split(':')[-1]
        
        pricing = cls.get_pricing()
        
        # Try exact match first
        if model_name in pricing:
            return pricing[model_name]
        
        # Try partial match
        for key in pricing:
            if key in model_name or model_name in key:
                return pricing[key]
        
        # Default to gemini-1.5-flash pricing if not found
        logger.warning(f"No pricing found for model {model_name}, using gemini-1.5-flash pricing")
        return pricing.get('gemini-1.5-flash', {'input': 0.000075, 'output': 0.0003})
    
    @classmethod
    def calculate_cost(
        cls,
        model_name: str,
        input_tokens: int,
        output_tokens: int
    ) -> Dict[str, Decimal]:
        """
        Calculate cost for token usage.
        
        Args:
            model_name: The model used
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            
        Returns:
            Dict with input_cost, output_cost, and total_cost
        """
        pricing = cls.get_model_pricing(model_name)
        
        # Calculate costs (pricing is per 1000 tokens)
        input_cost = Decimal(str(pricing['input'])) * Decimal(input_tokens) / 1000
        output_cost = Decimal(str(pricing['output'])) * Decimal(output_tokens) / 1000
        total_cost = input_cost + output_cost
        
        return {
            'input_cost': input_cost,
            'output_cost': output_cost,
            'total_cost': total_cost
        }
    
    @classmethod
    def aggregate_costs(cls, model_usage: List[Dict]) -> Dict:
        """
        Aggregate costs from multiple model usages.
        
        Args:
            model_usage: List of dicts with 'model', 'input_tokens', 'output_tokens'
            
        Returns:
            Aggregated cost information
        """
        total_input_tokens = 0
        total_output_tokens = 0
        total_input_cost = Decimal('0')
        total_output_cost = Decimal('0')
        
        for usage in model_usage:
            model = usage.get('model', 'gemini-1.5-flash')
            input_tokens = usage.get('input_tokens', 0)
            output_tokens = usage.get('output_tokens', 0)
            
            total_input_tokens += input_tokens
            total_output_tokens += output_tokens
            
            costs = cls.calculate_cost(model, input_tokens, output_tokens)
            total_input_cost += costs['input_cost']
            total_output_cost += costs['output_cost']
        
        return {
            'input_tokens': total_input_tokens,
            'output_tokens': total_output_tokens,
            'total_tokens': total_input_tokens + total_output_tokens,
            'input_cost': total_input_cost,
            'output_cost': total_output_cost,
            'total_cost': total_input_cost + total_output_cost,
            'models_used': model_usage
        }
