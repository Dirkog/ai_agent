"""Web interface for AI Agent — FULLY FIXED VERSION
Complete API endpoints, streaming, file operations, IDE features.
"""
import os
import sys
import json
import threading
import time
import re
import subprocess
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_from_directory, Response
from flask_socketio import SocketIO, emit

sys.path.insert(0, str(Path(__file__).parent.parent))

from agent import Agent
from config import CONFIG

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ai-agent-secret-key'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading', ping_timeout=60, ping_interval=25)

sessions = {}

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def _get_language(ext: str) -> str:
    mapping = {
        '.py': 'python', '.js': 'javascript', '.ts': 'typescript',
        '.jsx': 'jsx', '.tsx': 'tsx', '.html': 'html', '.css': 'css',
        '.json': 'json', '.md': 'markdown', '.yml': 'yaml', '.yaml': 'yaml',
        '.rs': 'rust', '.go': 'go', '.java': 'java', '.cpp': 'cpp',
        '.c': 'c', '.h': 'c', '.hpp': 'cpp', '.sh': 'shell',
        '.dockerfile': 'dockerfile', '.sql': 'sql', '.toml': 'toml',
        '.txt': 'plaintext', '.xml': 'xml', '.vue': 'vue', '.svelte': 'svelte'
    }
    return mapping.get(ext, ext.lstrip('.') or 'plaintext')

def _safe_path(path: str) -> Path:
    """Validate and return safe path within working directory"""
    full_path = Path(CONFIG.working_directory) / path
    full_path = full_path.resolve()
    root = Path(CONFIG.working_directory).resolve()
    if not str(full_path).startswith(str(root)):
        raise PermissionError("Access denied: path outside working directory")
    return full_path

def _build_tree(path: Path, rel_path: str = "") -> dict:
    """Build tree structure for file browser"""
    result = {
        "name": path.name or path.parent.name,
        "path": rel_path,
        "type": "directory" if path.is_dir() else "file",
        "children": []
    }
    if path.is_dir():
        try:
            for item in sorted(path.iterdir()):
                if item.name.startswith('.') and item.name not in ('.env', '.gitignore', '.cursorrules'):
                    continue
                child_rel = f"{rel_path}/{item.name}" if rel_path else item.name
                if item.is_dir():
                    result["children"].append(_build_tree(item, child_rel))
                else:
                    result["children"].append({
                        "name": item.name,
                        "path": child_rel,
                        "type": "file",
                        "size": item.stat().st_size,
                        "modified": item.stat().st_mtime,
                        "language": _get_language(item.suffix)
                    })
        except PermissionError:
            pass
    return result

# ============================================================================
# STATIC FILES
# ============================================================================

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

# ============================================================================
# MAIN PAGE
# ============================================================================

@app.route('/')
def index():
    return render_template('index.html')

# ============================================================================
# API: PROJECT STRUCTURE
# ============================================================================

@app.route('/api/project')
def get_project():
    """Get full project structure"""
    try:
        root = Path(CONFIG.working_directory).resolve()
        return jsonify(_build_tree(root))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/file_tree')
def get_file_tree():
    """Get file tree (alias for /api/project)"""
    return get_project()

# ============================================================================
# API: FILE OPERATIONS
# ============================================================================

@app.route('/api/file')
def get_file():
    """Read file content"""
    path = request.args.get('path', '')
    if not path:
        return jsonify({"error": "No path provided"}), 400

    try:
        full_path = _safe_path(path)
        if not full_path.exists():
            return jsonify({"error": "File not found"}), 404

        content = full_path.read_text(encoding='utf-8', errors='replace')
        return jsonify({
            "path": path,
            "content": content,
            "language": _get_language(full_path.suffix),
            "size": len(content),
            "lines": content.count('\n') + 1
        })
    except PermissionError:
        return jsonify({"error": "Access denied"}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/file', methods=['POST'])
def save_file():
    """Save file content"""
    data = request.json
    path = data.get('path', '')
    content = data.get('content', '')

    if not path:
        return jsonify({"error": "No path provided"}), 400

    try:
        full_path = _safe_path(path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding='utf-8')
        return jsonify({"success": True, "path": path, "size": len(content)})
    except PermissionError:
        return jsonify({"error": "Access denied"}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/file', methods=['DELETE'])
def delete_file():
    """Delete file or directory"""
    path = request.args.get('path', '')
    if not path:
        return jsonify({"error": "No path provided"}), 400

    try:
        full_path = _safe_path(path)
        if full_path.is_file():
            full_path.unlink()
        elif full_path.is_dir():
            import shutil
            shutil.rmtree(full_path)
        return jsonify({"success": True})
    except PermissionError:
        return jsonify({"error": "Access denied"}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/file', methods=['PUT'])
def create_file():
    """Create new file"""
    data = request.json
    path = data.get('path', '')
    content = data.get('content', '')

    if not path:
        return jsonify({"error": "No path provided"}), 400

    try:
        full_path = _safe_path(path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding='utf-8')
        return jsonify({"success": True, "path": path})
    except PermissionError:
        return jsonify({"error": "Access denied"}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================================
# API: SEARCH
# ============================================================================

@app.route('/api/search')
def search_files():
    """Search in files"""
    query = request.args.get('q', '')
    path = request.args.get('path', '.')
    file_pattern = request.args.get('pattern', '*')
    case_sensitive = request.args.get('case', 'false').lower() == 'true'

    if not query:
        return jsonify({"results": [], "total": 0})

    try:
        base = Path(CONFIG.working_directory) / path
        results = []
        flags = 0 if case_sensitive else re.IGNORECASE

        for file_path in base.rglob('*'):
            if not file_path.is_file():
                continue
            if file_path.name.startswith('.'):
                continue
            if file_pattern != '*' and not file_path.match(file_pattern):
                continue

            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    for i, line in enumerate(f, 1):
                        if re.search(query, line, flags):
                            rel = str(file_path.relative_to(base))
                            results.append({
                                "file": rel,
                                "line": i,
                                "content": line.strip()[:200]
                            })
            except Exception:
                continue

            if len(results) >= 100:
                break

        return jsonify({"results": results, "total": len(results)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/replace', methods=['POST'])
def replace_in_files():
    """Find and replace in files"""
    data = request.json
    query = data.get('query', '')
    replacement = data.get('replacement', '')
    path = data.get('path', '.')
    file_pattern = data.get('pattern', '*')
    case_sensitive = data.get('case', False)

    if not query:
        return jsonify({"error": "No query provided"}), 400

    try:
        base = Path(CONFIG.working_directory) / path
        results = []
        flags = 0 if case_sensitive else re.IGNORECASE
        pattern = re.compile(query, flags)

        for file_path in base.rglob('*'):
            if not file_path.is_file():
                continue
            if file_path.name.startswith('.'):
                continue
            if file_pattern != '*' and not file_path.match(file_pattern):
                continue

            try:
                content = file_path.read_text(encoding='utf-8', errors='ignore')
                new_content, count = pattern.subn(replacement, content)
                if count > 0:
                    file_path.write_text(new_content, encoding='utf-8')
                    results.append({"file": str(file_path.relative_to(base)), "replacements": count})
            except Exception:
                continue

        return jsonify({"success": True, "files_modified": len(results), "results": results})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================================
# API: GIT OPERATIONS
# ============================================================================

@app.route('/api/git/status')
def git_status():
    """Get git status"""
    try:
        result = subprocess.run(
            ['git', 'status', '--porcelain'],
            cwd=CONFIG.working_directory,
            capture_output=True,
            text=True,
            timeout=10
        )
        files = []
        for line in result.stdout.strip().split('\n'):
            if line:
                status = line[:2]
                filepath = line[3:]
                files.append({"status": status, "file": filepath})
        return jsonify({"files": files, "branch": _get_git_branch()})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/git/diff')
def git_diff():
    """Get git diff"""
    file_path = request.args.get('path', '')
    try:
        args = ['git', 'diff']
        if file_path:
            args.append('--', file_path)
        result = subprocess.run(
            args,
            cwd=CONFIG.working_directory,
            capture_output=True,
            text=True,
            timeout=30
        )
        return jsonify({"diff": result.stdout, "error": result.stderr if result.stderr else None})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/git/log')
def git_log():
    """Get git log"""
    limit = int(request.args.get('limit', 20))
    try:
        result = subprocess.run(
            ['git', 'log', f'--max-count={limit}', '--pretty=format:%h|%s|%an|%ad', '--date=short'],
            cwd=CONFIG.working_directory,
            capture_output=True,
            text=True,
            timeout=10
        )
        commits = []
        for line in result.stdout.strip().split('\n'):
            if '|' in line:
                parts = line.split('|')
                if len(parts) == 4:
                    commits.append({
                        "hash": parts[0],
                        "message": parts[1],
                        "author": parts[2],
                        "date": parts[3]
                    })
        return jsonify({"commits": commits})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/git/commit', methods=['POST'])
def git_commit():
    """Create git commit"""
    data = request.json
    message = data.get('message', '')
    if not message:
        return jsonify({"error": "No commit message"}), 400
    try:
        subprocess.run(['git', 'add', '-A'], cwd=CONFIG.working_directory, check=True)
        result = subprocess.run(
            ['git', 'commit', '-m', message],
            cwd=CONFIG.working_directory,
            capture_output=True,
            text=True,
            timeout=30
        )
        return jsonify({"success": True, "output": result.stdout})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def _get_git_branch() -> str:
    try:
        result = subprocess.run(
            ['git', 'branch', '--show-current'],
            cwd=CONFIG.working_directory,
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.stdout.strip() or "main"
    except:
        return "main"

# ============================================================================
# API: TERMINAL
# ============================================================================

@app.route('/api/terminal', methods=['POST'])
def execute_terminal():
    """Execute terminal command"""
    data = request.json
    command = data.get('command', '')
    cwd = data.get('cwd', CONFIG.working_directory)

    if not command:
        return jsonify({"error": "No command provided"}), 400

    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=60
        )
        return jsonify({
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode
        })
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Command timed out"}), 408
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================================
# API: PROVIDERS & MODES
# ============================================================================

@app.route('/api/providers')
def get_providers():
    """Get available LLM providers"""
    try:
        from provider_manager import ProviderManager
        pm = ProviderManager()
        providers = pm.get_available_providers()
        return jsonify({"providers": providers, "status": "ok"})
    except Exception as e:
        return jsonify({"providers": [], "error": str(e)}), 500

@app.route('/api/mode', methods=['POST'])
def set_mode():
    """Set agent mode"""
    data = request.json
    mode = data.get('mode', 'interactive')
    return jsonify({"mode": mode, "status": "ok"})

@app.route('/api/config')
def get_config():
    """Get current configuration"""
    return jsonify({
        "working_directory": CONFIG.working_directory,
        "default_model": getattr(CONFIG, 'default_model', 'mistral-large-3'),
        "max_tokens": getattr(CONFIG, 'max_tokens', 4096)
    })

# ============================================================================
# API: TOOLS
# ============================================================================

@app.route('/api/tools/list')
def list_tools():
    """List all available tools"""
    try:
        from tools.tool_picker import get_all_tools
        tools = get_all_tools()
        return jsonify({"tools": [t.name for t in tools]})
    except Exception as e:
        return jsonify({"tools": [], "error": str(e)}), 500

@app.route('/api/tools/execute', methods=['POST'])
def execute_tool():
    """Execute a tool"""
    data = request.json
    tool_name = data.get('tool', '')
    params = data.get('params', {})

    if not tool_name:
        return jsonify({"error": "No tool specified"}), 400

    try:
        from tools.tool_picker import get_tool
        tool = get_tool(tool_name)
        if not tool:
            return jsonify({"error": f"Tool '{tool_name}' not found"}), 404

        result = tool.execute(**params)
        return jsonify({
            "success": result.success,
            "content": result.content,
            "error": result.error,
            "metadata": result.metadata
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================================
# SOCKET.IO: REAL-TIME COMMUNICATION
# ============================================================================

@socketio.on('connect')
def handle_connect():
    print(f'Client connected: {request.sid}')
    sessions[request.sid] = {
        "agent": None,
        "mode": "interactive",
        "history": [],
        "stop_requested": False,
        "thread": None
    }
    emit('connected', {'status': 'connected', 'sid': request.sid})

@socketio.on('disconnect')
def handle_disconnect():
    print(f'Client disconnected: {request.sid}')
    session = sessions.pop(request.sid, None)
    if session and session.get('thread') and session['thread'].is_alive():
        session['stop_requested'] = True

@socketio.on('start_task')
def handle_start_task(data):
    """Start a task in specified format"""
    sid = request.sid
    task = data.get('task', '')
    format_type = data.get('mode', 'interactive')  # interactive, orchestrator, autonomous

    if not task:
        emit('error', {'message': 'No task provided'})
        return

    session = sessions.get(sid)
    if not session:
        emit('error', {'message': 'No session'})
        return

    if session.get('thread') and session['thread'].is_alive():
        session['stop_requested'] = True
        time.sleep(0.5)

    session['stop_requested'] = False
    session['mode'] = format_type

    # Log format start
    format_descriptions = {
        'interactive': 'Interactive mode (Q&A and chat)',
        'orchestrator': 'Orchestrator mode (Multi-model team with roles)',
        'autonomous': 'Autonomous mode (Full self-check, infinite iterations)'
    }
    emit('status', {'message': f'Starting: {format_descriptions.get(format_type, format_type)}'})

    try:
        agent = Agent(mode=format_type)
        sessions[sid]['agent'] = agent
    except Exception as e:
        if sid in sessions:
            sessions[sid]['agent'] = None
            sessions[sid]['error'] = str(e)
        emit('error', {'message': f'Failed to create agent: {str(e)}'})
        return

    emit('status', {'message': f'Starting task in {format_type} mode...'})
    session['history'].append({"role": "user", "content": task})

    def run_agent():
        try:
            full_response = []
            token_count = 0
            model_name = "unknown"
            
            # Get model info
            try:
                if hasattr(agent, 'provider') and agent.provider:
                    model_name = getattr(agent.provider, 'model', 'unknown')
                elif hasattr(agent, 'model'):
                    model_name = agent.model
            except:
                pass
            
            # Emit model info
            socketio.emit('model_info', {
                'model': model_name,
                'format': format_type,
                'tokens_in': 0,
                'tokens_out': 0
            }, room=sid)
            
            for chunk in agent.run(task):
                if session.get('stop_requested'):
                    socketio.emit('chunk', {'content': '\n\n[STOPPED BY USER]\n'}, room=sid)
                    break

                socketio.emit('chunk', {
                    'content': chunk,
                    'model': model_name,
                    'format': format_type
                }, room=sid)
                full_response.append(chunk)
                token_count += len(chunk.split())
                time.sleep(0.01)

            if not session.get('stop_requested'):
                response_text = ''.join(full_response)
                session['history'].append({"role": "assistant", "content": response_text})
                socketio.emit('complete', {
                    'message': 'Task completed',
                    'full_response': response_text,
                    'model': model_name,
                    'format': format_type,
                    'tokens': token_count
                }, room=sid)

        except Exception as e:
            socketio.emit('error', {'message': str(e)}, room=sid)
        finally:
            session['thread'] = None

    thread = threading.Thread(target=run_agent)
    thread.daemon = True
    session['thread'] = thread
    thread.start()

@socketio.on('stop_task')
def handle_stop_task():
    """Stop current task"""
    sid = request.sid
    session = sessions.get(sid)
    if session:
        session['stop_requested'] = True
        emit('status', {'message': 'Stopping...'})

@socketio.on('chat_message')
def handle_chat(data):
    """Handle chat message"""
    sid = request.sid
    message = data.get('message', '')

    if not message:
        emit('error', {'message': 'No message provided'})
        return

    session = sessions.get(sid)
    if not session:
        sessions[sid] = {
            "agent": None,
            "mode": "interactive",
            "history": [],
            "stop_requested": False,
            "thread": None
        }
        session = sessions[sid]

    if not session.get('agent'):
        try:
            agent = Agent(mode="interactive")
            session['agent'] = agent
        except Exception as e:
            emit('error', {'message': f'Failed to create agent: {str(e)}'})
            return

    agent = session['agent']
    session['history'].append({"role": "user", "content": message})

    def run_chat():
        try:
            full_response = []
            for chunk in agent.chat(message):
                if session.get('stop_requested'):
                    break
                socketio.emit('chunk', {'content': chunk}, room=sid)
                full_response.append(chunk)
                time.sleep(0.01)

            response_text = ''.join(full_response)
            session['history'].append({"role": "assistant", "content": response_text})
            socketio.emit('message_complete', {'content': response_text}, room=sid)
        except Exception as e:
            socketio.emit('error', {'message': str(e)}, room=sid)

    thread = threading.Thread(target=run_chat)
    thread.daemon = True
    session['thread'] = thread
    thread.start()

@socketio.on('get_history')
def handle_get_history():
    """Get chat history"""
    sid = request.sid
    session = sessions.get(sid)
    if session:
        emit('history', {'history': session.get('history', [])})
    else:
        emit('history', {'history': []})

@socketio.on('clear_history')
def handle_clear_history():
    """Clear chat history"""
    sid = request.sid
    if sid in sessions:
        sessions[sid]['history'] = []
    emit('status', {'message': 'History cleared'})

# ============================================================================
# HEALTH CHECK
# ============================================================================

@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "ok",
        "version": "1.0.0",
        "working_directory": CONFIG.working_directory
    })

# ============================================================================
# RUN SERVER
# ============================================================================

if __name__ == '__main__':
    print(f"Starting AI Agent Web Interface...")
    print(f"Working directory: {CONFIG.working_directory}")
    print(f"Open http://localhost:5000 in your browser")
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)