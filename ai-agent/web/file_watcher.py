"""Real-time file watching for Web UI"""
import os
import time
import threading
from pathlib import Path
from typing import Callable, Dict, List, Set
from dataclasses import dataclass, field
from enum import Enum


class FileEvent(Enum):
    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"


@dataclass
class FileChange:
    path: str
    event: FileEvent
    timestamp: float = field(default_factory=time.time)


class FileWatcher:
    """Cross-platform file watcher with debouncing"""
    
    def __init__(self, watch_paths: List[str], extensions: Set[str] = None, debounce_ms: int = 500):
        self.watch_paths = [Path(p).resolve() for p in watch_paths]
        self.extensions = extensions or {".py", ".js", ".ts", ".html", ".css", ".json", ".md"}
        self.debounce_ms = debounce_ms
        self._callbacks: List[Callable] = []
        self._running = False
        self._thread: threading.Thread = None
        self._last_events: Dict[str, float] = {}
        self._pending_changes: Dict[str, FileChange] = {}
        self._lock = threading.Lock()
    
    def add_callback(self, callback: Callable[[FileChange], None]):
        """Add callback for file changes"""
        self._callbacks.append(callback)
    
    def start(self):
        """Start watching files"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._watch_loop, daemon=True)
        self._thread.start()
    
    def stop(self):
        """Stop watching files"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
    
    def _watch_loop(self):
        """Main watch loop using polling (cross-platform)"""
        last_states: Dict[str, float] = {}
        
        while self._running:
            try:
                current_files = self._scan_files()
                current_times = {f: os.path.getmtime(f) for f in current_files}
                
                # Check for changes
                for path, mtime in current_times.items():
                    if path not in last_states:
                        self._queue_event(path, FileEvent.CREATED)
                    elif mtime > last_states[path]:
                        self._queue_event(path, FileEvent.MODIFIED)
                
                # Check for deletions
                for path in last_states:
                    if path not in current_times:
                        self._queue_event(path, FileEvent.DELETED)
                
                last_states = current_times
                
                # Process pending events
                self._process_pending()
                
                time.sleep(0.5)  # Poll interval
                
            except Exception as e:
                print(f"[FileWatcher] Error: {e}")
                time.sleep(1)
    
    def _scan_files(self) -> List[str]:
        """Scan for files matching extensions"""
        files = []
        for base_path in self.watch_paths:
            if not base_path.exists():
                continue
            for ext in self.extensions:
                files.extend(str(f) for f in base_path.rglob(f"*{ext}"))
        return files
    
    def _queue_event(self, path: str, event: FileEvent):
        """Queue event with debouncing"""
        with self._lock:
            self._pending_changes[path] = FileChange(path, event)
    
    def _process_pending(self):
        """Process pending events after debounce"""
        with self._lock:
            now = time.time()
            to_process = []
            
            for path, change in list(self._pending_changes.items()):
                if now - change.timestamp > self.debounce_ms / 1000:
                    to_process.append(change)
                    del self._pending_changes[path]
            
        for change in to_process:
            for callback in self._callbacks:
                try:
                    callback(change)
                except Exception as e:
                    print(f"[FileWatcher] Callback error: {e}")


# WebSocket integration helper
def create_file_watcher_socketio(socketio, watch_dir: str = "."):
    """Create file watcher that emits to SocketIO"""
    watcher = FileWatcher([watch_dir])
    
    def on_change(change: FileChange):
        socketio.emit('file_change', {
            'path': change.path,
            'event': change.event.value,
            'timestamp': change.timestamp
        })
    
    watcher.add_callback(on_change)
    return watcher