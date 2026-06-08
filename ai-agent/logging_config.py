"""Online logging configuration for AI Agent v6"""
import sys
import time
from datetime import datetime

class OnlineLogger:
    """Simple online logger that prints to console with timestamps"""
    
    def __init__(self):
        self.enabled = True
        
    def log(self, role: str, content: str):
        """Log interaction with timestamp"""
        if not self.enabled:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S")
        prefix = "📝" if role == "USER" else "🤖"
        
        # Print header
        sys.stdout.write(f"\n{'='*60}\n")
        sys.stdout.write(f"[{timestamp}] {prefix} {role}\n")
        sys.stdout.write(f"{'='*60}\n")
        
        # Print content (truncated if too long)
        display = content[:3000] + "..." if len(content) > 3000 else content
        sys.stdout.write(f"{display}\n")
        sys.stdout.flush()
        
    def log_tool(self, tool_name: str, params: str, result: str):
        """Log tool execution"""
        if not self.enabled:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S")
        sys.stdout.write(f"\n🔧 [{timestamp}] TOOL: {tool_name}\n")
        sys.stdout.write(f"   Params: {params[:200]}\n")
        sys.stdout.write(f"   Result: {result[:500]}\n")
        sys.stdout.flush()
        
    def log_error(self, error: str):
        """Log error"""
        if not self.enabled:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S")
        sys.stdout.write(f"\n❌ [{timestamp}] ERROR: {error}\n")
        sys.stdout.flush()

# Global logger instance
logger = OnlineLogger()

def log_interaction(role: str, content: str):
    """Log user/agent interaction online"""
    logger.log(role, content)
    
def log_tool(tool_name: str, params: str, result: str):
    """Log tool execution online"""
    logger.log_tool(tool_name, params, result)
    
def log_error(error: str):
    """Log error online"""
    logger.log_error(error)