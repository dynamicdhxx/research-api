"""File processing service for extracting and summarizing document content."""
import logging
import os
from typing import Tuple, Optional
from django.conf import settings

logger = logging.getLogger(__name__)


class FileService:
    """Service for processing uploaded documents."""
    
    @staticmethod
    def extract_text_from_pdf(file) -> Tuple[str, Optional[str]]:
        """
        Extract text content from a PDF file.
        
        Args:
            file: The uploaded PDF file
            
        Returns:
            Tuple of (extracted_text, error_message)
        """
        try:
            import PyPDF2
            
            reader = PyPDF2.PdfReader(file)
            text_parts = []
            
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    text_parts.append(text)
            
            extracted_text = "\n\n".join(text_parts)
            return extracted_text, None
            
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {e}")
            return "", str(e)
    
    @staticmethod
    def extract_text_from_txt(file) -> Tuple[str, Optional[str]]:
        """
        Extract text content from a TXT file.
        
        Args:
            file: The uploaded TXT file
            
        Returns:
            Tuple of (extracted_text, error_message)
        """
        try:
            content = file.read()
            
            for encoding in ['utf-8', 'latin-1', 'cp1252']:
                try:
                    if isinstance(content, bytes):
                        return content.decode(encoding), None
                    return content, None
                except UnicodeDecodeError:
                    continue
            
            return "", "Could not decode file with any known encoding"
            
        except Exception as e:
            logger.error(f"Error extracting text from TXT: {e}")
            return "", str(e)
    
    @staticmethod
    def extract_text(file, file_type: str) -> Tuple[str, Optional[str]]:
        """
        Extract text from a file based on its type.
        
        Args:
            file: The uploaded file
            file_type: The file type ('pdf' or 'txt')
            
        Returns:
            Tuple of (extracted_text, error_message)
        """
        if file_type == 'pdf':
            return FileService.extract_text_from_pdf(file)
        elif file_type == 'txt':
            return FileService.extract_text_from_txt(file)
        else:
            return "", f"Unsupported file type: {file_type}"
    
    @staticmethod
    async def summarize_text(text: str, max_length: int = 2000) -> str:
        """
        Summarize extracted text using Google Gemini.
        
        Args:
            text: The text to summarize
            max_length: Maximum length of the summary
            
        Returns:
            Summarized text
        """
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            from langchain_core.messages import HumanMessage
            
            # Truncate text if too long
            if len(text) > 50000:
                text = text[:50000] + "...[truncated]"
            
            # Get API key and model from settings
            google_api_key = os.getenv('GOOGLE_API_KEY', '')
            if not google_api_key:
                return text[:max_length] + "...[truncated]" if len(text) > max_length else text
            
            summarization_model = getattr(settings, 'SUMMARIZATION_MODEL', 'google_genai:gemini-1.5-flash')
            model_name = summarization_model.split(':')[-1] if ':' in summarization_model else summarization_model
            
            model = ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=google_api_key
            )
            
            prompt = f"""Summarize the following document content in a clear and concise manner. 
Focus on the key points, main arguments, and important facts. 
The summary should be useful as context for research purposes.

Document content:
{text}

Summary:"""
            
            response = await model.ainvoke([HumanMessage(content=prompt)])
            return response.content[:max_length]
            
        except Exception as e:
            logger.error(f"Error summarizing text: {e}")
            return text[:max_length] + "...[truncated]" if len(text) > max_length else text
    
    @staticmethod
    def get_file_type(filename: str) -> str:
        """
        Determine file type from filename.
        
        Args:
            filename: The name of the file
            
        Returns:
            File type string ('pdf' or 'txt')
        """
        ext = filename.lower().split('.')[-1]
        if ext == 'pdf':
            return 'pdf'
        elif ext in ['txt', 'text']:
            return 'txt'
        else:
            return 'unknown'
