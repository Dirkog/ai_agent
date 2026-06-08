"""Dual output system for AI Agent v6
- Agent window: logs what agent is doing
- User window: chat, streaming, stats
"""
import sys
import time
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

class DualLogger:
    """Manages two output streams: agent actions and user interface"""
    
    def __init__(self, agent_log_file: str = "logs/agent_actions.log"):
        self.agent_log_file = Path(agent_log_file)
        self.agent_log_file.parent.mkdir(exist_ok=True)
        
        # Agent log file
        self._agent_lock = threading.Lock()
        self._clear_agent_log()
        
        # Stats tracking
        self.current_model = "unknown"
        self.tokens_in = 0
        self.tokens_out = 0
        self.active_tools = []
        
    def _clear_agent_log(self):
        """Clear agent log on start"""
        with open(self.agent_log_file, "w", encoding="utf-8") as f:
            f.write(f"=== AI Agent Session Started {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n")
    
    def log_agent(self, message: str, level: str = "INFO"):
        """Log to agent window/file"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{timestamp}] [{level}] {message}\n"
        
        with self._agent_lock:
            with open(self.agent_log_file, "a", encoding="utf-8") as f:
                f.write(line)
    
    def log_tool_start(self, tool_name: str, params: str = ""):
        """Log tool execution start"""
        self.active_tools.append(tool_name)
        self.log_agent(f"🔧 TOOL: {tool_name} | Params: {params[:100]}")
    
    def log_tool_end(self, tool_name: str, result: str = ""):
        """Log tool execution end"""
        if tool_name in self.active_tools:
            self.active_tools.remove(tool_name)
        self.log_agent(f"✅ TOOL DONE: {tool_name} | Result: {result[:200]}")
    
    def log_model(self, model_name: str):
        """Log model change"""
        self.current_model = model_name
        self.log_agent(f"🤖 MODEL: {model_name}")
    
    def log_tokens(self, input_tok: int, output_tok: int):
        """Log token usage"""
        self.tokens_in = input_tok
        self.tokens_out = output_tok
        self.log_agent(f"📊 TOKENS: IN={input_tok} OUT={output_tok}")
    
    def log_error(self, error: str):
        """Log error"""
        self.log_agent(f"❌ ERROR: {error}", "ERROR")
    
    def get_stats(self) -> dict:
        """Get current stats for user display"""
        return {
            "model": self.current_model,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "active_tools": self.active_tools.copy(),
            "total_tokens": self.tokens_in + self.tokens_out
        }

# Global instance
dual_logger = DualLogger()

# Convenience functions
def log_agent(message: str, level: str = "INFO"):
    dual_logger.log_agent(message, level)

def log_tool(tool_name: str, params: str = ""):
    dual_logger.log_tool_start(tool_name, params)

def log_tool_done(tool_name: str, result: str = ""):
    dual_logger.log_tool_end(tool_name, result)

def log_model(model_name: str):
    dual_logger.log_model(model_name)

def log_tokens(input_tok: int, output_tok: int):
    dual_logger.log_tokens(input_tok, output_tok)

def get_stats() -> dict:
    return dual_logger.get_stats()