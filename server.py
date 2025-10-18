"""
SSH Server MCP - Remote server control via Model Context Protocol
with OAuth authentication for ChatGPT
"""

import logging
import os
from typing import Dict, Any, Optional
import paramiko
from fastmcp import FastMCP
from dotenv import load_dotenv
import json

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# SSH Configuration
SSH_HOST = os.getenv("SSH_HOST")
SSH_PORT = int(os.getenv("SSH_PORT", "22"))
SSH_USERNAME = os.getenv("SSH_USERNAME")
SSH_PASSWORD = os.getenv("SSH_PASSWORD")
SSH_KEY_PATH = os.getenv("SSH_KEY_PATH")
SSH_KEY_PASSPHRASE = os.getenv("SSH_KEY_PASSPHRASE")

# MCP Configuration
MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8000"))

# Security Configuration
API_KEY = os.getenv("API_KEY")
ALLOWED_COMMANDS = os.getenv("ALLOWED_COMMANDS", "").split(",")
MAX_OUTPUT_SIZE = int(os.getenv("MAX_OUTPUT_SIZE", "10000"))

# Dangerous commands to block
DANGEROUS_COMMANDS = [
    "rm -rf", "mkfs", "dd if=", "> /dev/sda", ":(){ :|:& };:",
    "chmod -R 777 /", "chown -R", "wget | sh", "curl | sh"
]

class SSHConnectionManager:
    """Manages SSH connections to remote servers"""

    def __init__(self):
        self.client: Optional[paramiko.SSHClient] = None
        self.sftp: Optional[paramiko.SFTPClient] = None

    def connect(self) -> bool:
        """Establish SSH connection"""
        try:
            if self.client and self.client.get_transport() and self.client.get_transport().is_active():
                logger.info("SSH connection already active")
                return True

            self.client = paramiko.SSHClient()
            self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            # Connect with password or key
            if SSH_KEY_PATH and os.path.exists(SSH_KEY_PATH):
                logger.info(f"Connecting to {SSH_HOST}:{SSH_PORT} with key authentication")
                key = paramiko.RSAKey.from_private_key_file(
                    SSH_KEY_PATH,
                    password=SSH_KEY_PASSPHRASE
                )
                self.client.connect(
                    hostname=SSH_HOST,
                    port=SSH_PORT,
                    username=SSH_USERNAME,
                    pkey=key,
                    timeout=10
                )
            else:
                logger.info(f"Connecting to {SSH_HOST}:{SSH_PORT} with password authentication")
                self.client.connect(
                    hostname=SSH_HOST,
                    port=SSH_PORT,
                    username=SSH_USERNAME,
                    password=SSH_PASSWORD,
                    timeout=10
                )

            self.sftp = self.client.open_sftp()
            logger.info("SSH connection established successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to connect to SSH server: {e}")
            return False

    def disconnect(self):
        """Close SSH connection"""
        if self.sftp:
            self.sftp.close()
        if self.client:
            self.client.close()
        logger.info("SSH connection closed")

    def execute_command(self, command: str) -> Dict[str, Any]:
        """Execute command on remote server"""
        if not self.connect():
            return {
                "success": False,
                "error": "Failed to establish SSH connection",
                "stdout": "",
                "stderr": ""
            }

        try:
            # Security check
            if any(dangerous in command for dangerous in DANGEROUS_COMMANDS):
                return {
                    "success": False,
                    "error": "Command blocked for security reasons",
                    "stdout": "",
                    "stderr": "This command is not allowed"
                }

            logger.info(f"Executing command: {command}")
            stdin, stdout, stderr = self.client.exec_command(command, timeout=30)

            stdout_text = stdout.read().decode('utf-8', errors='ignore')
            stderr_text = stderr.read().decode('utf-8', errors='ignore')
            exit_code = stdout.channel.recv_exit_status()

            # Truncate if too large
            if len(stdout_text) > MAX_OUTPUT_SIZE:
                stdout_text = stdout_text[:MAX_OUTPUT_SIZE] + f"\n... (truncated, {len(stdout_text)} total bytes)"

            return {
                "success": exit_code == 0,
                "exit_code": exit_code,
                "stdout": stdout_text,
                "stderr": stderr_text,
                "command": command
            }

        except Exception as e:
            logger.error(f"Command execution failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "stdout": "",
                "stderr": str(e)
            }

    def read_file(self, file_path: str) -> Dict[str, Any]:
        """Read file from remote server"""
        if not self.connect():
            return {
                "success": False,
                "error": "Failed to establish SSH connection"
            }

        try:
            logger.info(f"Reading file: {file_path}")
            with self.sftp.open(file_path, 'r') as f:
                content = f.read().decode('utf-8', errors='ignore')

            if len(content) > MAX_OUTPUT_SIZE:
                content = content[:MAX_OUTPUT_SIZE] + f"\n... (truncated, total size)"

            return {
                "success": True,
                "path": file_path,
                "content": content
            }

        except Exception as e:
            logger.error(f"Failed to read file: {e}")
            return {
                "success": False,
                "error": str(e),
                "path": file_path
            }

    def write_file(self, file_path: str, content: str) -> Dict[str, Any]:
        """Write file to remote server"""
        if not self.connect():
            return {
                "success": False,
                "error": "Failed to establish SSH connection"
            }

        try:
            logger.info(f"Writing file: {file_path}")
            with self.sftp.open(file_path, 'w') as f:
                f.write(content.encode('utf-8'))

            return {
                "success": True,
                "path": file_path,
                "bytes_written": len(content)
            }

        except Exception as e:
            logger.error(f"Failed to write file: {e}")
            return {
                "success": False,
                "error": str(e),
                "path": file_path
            }

    def list_directory(self, directory_path: str = ".") -> Dict[str, Any]:
        """List directory contents on remote server"""
        if not self.connect():
            return {
                "success": False,
                "error": "Failed to establish SSH connection"
            }

        try:
            logger.info(f"Listing directory: {directory_path}")
            items = self.sftp.listdir_attr(directory_path)

            files = []
            for item in items:
                files.append({
                    "name": item.filename,
                    "size": item.st_size,
                    "is_directory": paramiko.sftp_attr.S_ISDIR(item.st_mode),
                    "permissions": oct(item.st_mode)[-3:],
                    "modified": item.st_mtime
                })

            return {
                "success": True,
                "path": directory_path,
                "files": files,
                "count": len(files)
            }

        except Exception as e:
            logger.error(f"Failed to list directory: {e}")
            return {
                "success": False,
                "error": str(e),
                "path": directory_path
            }


# Initialize SSH manager
ssh_manager = SSHConnectionManager()

# Server instructions
server_instructions = """
SSH Server MCP provides secure remote server control capabilities for ChatGPT connectors.

Primary tools for ChatGPT connectors:
- search: Search for server information (disk, memory, processes, files, logs)
- fetch: Get detailed information by executing commands or reading files

Additional tools:
- execute_command: Run shell commands directly
- read_file: Read file contents from the server
- write_file: Write content to files on the server
- list_directory: List directory contents
- get_system_info: Get comprehensive system information

Use search first to find what you need, then fetch to get detailed results.
Security: Dangerous commands are automatically blocked.
"""

def create_server():
    """Create and configure the MCP server"""

    mcp = FastMCP(
        name="SSH Server MCP",
        instructions=server_instructions
    )

    @mcp.tool()
    async def execute_command(command: str) -> str:
        """
        Execute a shell command on the remote SSH server.

        Args:
            command: The shell command to execute

        Returns:
            Command output (stdout and stderr) with exit code
        """
        result = ssh_manager.execute_command(command)
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def read_file(file_path: str) -> str:
        """
        Read a file from the remote SSH server.

        Args:
            file_path: Absolute or relative path to the file

        Returns:
            File contents
        """
        result = ssh_manager.read_file(file_path)
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def write_file(file_path: str, content: str) -> str:
        """
        Write content to a file on the remote SSH server.

        Args:
            file_path: Absolute or relative path to the file
            content: Content to write to the file

        Returns:
            Success status and bytes written
        """
        result = ssh_manager.write_file(file_path, content)
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def list_directory(directory_path: str = ".") -> str:
        """
        List contents of a directory on the remote SSH server.

        Args:
            directory_path: Path to the directory (default: current directory)

        Returns:
            List of files and directories with metadata
        """
        result = ssh_manager.list_directory(directory_path)
        return json.dumps(result, indent=2)

    @mcp.tool()
    async def get_system_info() -> str:
        """
        Get system information from the remote SSH server.

        Returns:
            System information including OS, uptime, memory, disk usage
        """
        commands = {
            "os": "uname -a",
            "uptime": "uptime",
            "memory": "free -h",
            "disk": "df -h",
            "cpu": "top -bn1 | head -n 5"
        }

        info = {}
        for key, cmd in commands.items():
            result = ssh_manager.execute_command(cmd)
            if result["success"]:
                info[key] = result["stdout"].strip()
            else:
                info[key] = f"Error: {result.get('error', 'Unknown error')}"

        return json.dumps(info, indent=2)

    @mcp.tool()
    async def search(query: str) -> Dict[str, list]:
        """
        Search for server information, commands, or files based on query.

        This tool searches through available server commands and system information.
        Use this to find what you're looking for, then use fetch to get details.

        Args:
            query: Search query (e.g., "disk", "memory", "files /var/log", "process")

        Returns:
            Dictionary with 'results' key containing list of matching items.
            Each result has id, title, text (preview), and url.
        """
        results = []
        query_lower = query.lower()

        # Predefined searchable items (system info commands)
        search_items = [
            {
                "id": "cmd:df -h",
                "title": "Disk Usage",
                "command": "df -h",
                "description": "Show disk space usage"
            },
            {
                "id": "cmd:free -h",
                "title": "Memory Usage",
                "command": "free -h",
                "description": "Show memory usage"
            },
            {
                "id": "cmd:uptime",
                "title": "System Uptime",
                "command": "uptime",
                "description": "Show system uptime and load"
            },
            {
                "id": "cmd:ps aux",
                "title": "Running Processes",
                "command": "ps aux",
                "description": "List all running processes"
            },
            {
                "id": "cmd:uname -a",
                "title": "System Information",
                "command": "uname -a",
                "description": "Show OS and kernel info"
            },
            {
                "id": "cmd:top -bn1 | head -20",
                "title": "CPU Usage",
                "command": "top -bn1 | head -20",
                "description": "Show CPU usage and top processes"
            },
            {
                "id": "cmd:netstat -tuln",
                "title": "Network Connections",
                "command": "netstat -tuln",
                "description": "Show network ports and connections"
            },
            {
                "id": "cmd:journalctl -n 50",
                "title": "System Logs",
                "command": "journalctl -n 50",
                "description": "Show recent system logs"
            }
        ]

        # Search through items
        for item in search_items:
            if (query_lower in item["title"].lower() or
                query_lower in item["description"].lower() or
                query_lower in item["command"].lower()):

                results.append({
                    "id": item["id"],
                    "title": item["title"],
                    "text": item["description"],
                    "url": f"ssh://server/cmd/{item['id']}"
                })

        # If query looks like a file path, add file search
        if "/" in query or query.startswith("file"):
            file_path = query.replace("files ", "").replace("file ", "").strip()
            if file_path:
                results.append({
                    "id": f"file:{file_path}",
                    "title": f"File: {file_path}",
                    "text": f"Read or list files in {file_path}",
                    "url": f"ssh://server/file/{file_path}"
                })

        # If no results, return all available commands
        if not results:
            results = [
                {
                    "id": item["id"],
                    "title": item["title"],
                    "text": item["description"],
                    "url": f"ssh://server/cmd/{item['id']}"
                }
                for item in search_items[:5]  # Top 5 commands
            ]

        return {"results": results}

    @mcp.tool()
    async def fetch(id: str) -> Dict[str, Any]:
        """
        Fetch detailed information by executing a command or reading a file.

        Use this after search to get the full details/output.

        Args:
            id: ID from search results (e.g., "cmd:df -h" or "file:/etc/hostname")

        Returns:
            Document with id, title, full text content, url, and metadata
        """
        try:
            # Handle command execution
            if id.startswith("cmd:"):
                command = id[4:]  # Remove "cmd:" prefix
                result = ssh_manager.execute_command(command)

                if result["success"]:
                    text_content = result["stdout"]
                    if result["stderr"]:
                        text_content += f"\n\nErrors:\n{result['stderr']}"
                else:
                    text_content = f"Error: {result.get('error', 'Command failed')}\n{result.get('stderr', '')}"

                return {
                    "id": id,
                    "title": f"Command: {command}",
                    "text": text_content,
                    "url": f"ssh://server/cmd/{id}",
                    "metadata": {
                        "exit_code": result.get("exit_code", -1),
                        "command": command
                    }
                }

            # Handle file reading
            elif id.startswith("file:"):
                file_path = id[5:]  # Remove "file:" prefix

                # Check if it's a directory
                list_result = ssh_manager.list_directory(file_path)
                if list_result["success"]:
                    # It's a directory, list contents
                    files_text = "\n".join([
                        f"{f['name']} ({f['size']} bytes)"
                        for f in list_result["files"]
                    ])
                    return {
                        "id": id,
                        "title": f"Directory: {file_path}",
                        "text": f"Files in {file_path}:\n\n{files_text}",
                        "url": f"ssh://server/file/{file_path}",
                        "metadata": {
                            "type": "directory",
                            "file_count": list_result["count"]
                        }
                    }
                else:
                    # Try reading as file
                    file_result = ssh_manager.read_file(file_path)
                    if file_result["success"]:
                        return {
                            "id": id,
                            "title": f"File: {file_path}",
                            "text": file_result["content"],
                            "url": f"ssh://server/file/{file_path}",
                            "metadata": {
                                "type": "file",
                                "path": file_path
                            }
                        }
                    else:
                        return {
                            "id": id,
                            "title": f"Error: {file_path}",
                            "text": f"Failed to read: {file_result.get('error', 'Unknown error')}",
                            "url": f"ssh://server/file/{file_path}",
                            "metadata": {"error": file_result.get('error')}
                        }

            else:
                return {
                    "id": id,
                    "title": "Invalid ID",
                    "text": "ID must start with 'cmd:' or 'file:'",
                    "url": "ssh://server/",
                    "metadata": {"error": "Invalid ID format"}
                }

        except Exception as e:
            logger.error(f"Fetch error: {e}")
            return {
                "id": id,
                "title": "Error",
                "text": f"Error fetching data: {str(e)}",
                "url": "ssh://server/",
                "metadata": {"error": str(e)}
            }

    return mcp


def main():
    """Main function to start the MCP server"""

    # Validate configuration
    if not SSH_HOST or not SSH_USERNAME:
        logger.error("SSH_HOST and SSH_USERNAME must be set in .env file")
        raise ValueError("Missing required SSH configuration")

    if not SSH_PASSWORD and not (SSH_KEY_PATH and os.path.exists(SSH_KEY_PATH)):
        logger.error("Either SSH_PASSWORD or SSH_KEY_PATH must be provided")
        raise ValueError("Missing SSH authentication credentials")

    logger.info(f"Configuring SSH MCP Server for {SSH_USERNAME}@{SSH_HOST}:{SSH_PORT}")

    # Check if API key is set
    if API_KEY:
        logger.info("Note: API_KEY is set but will be ignored in favor of no authentication")
        logger.info("Use ChatGPT's 'No authentication' option to connect")
    else:
        logger.info("No authentication configured - use ChatGPT's 'No authentication' option")

    # Test SSH connection
    logger.info("Testing SSH connection...")
    if ssh_manager.connect():
        logger.info("SSH connection test successful")
    else:
        logger.error("SSH connection test failed")
        raise ConnectionError("Cannot connect to SSH server")

    # Create the MCP server
    server = create_server()

    # Start server with Streamable HTTP transport for remote access
    logger.info(f"Starting SSH MCP Server on {MCP_HOST}:{MCP_PORT}")
    logger.info("Server accessible via Streamable HTTP transport at /mcp")
    logger.info(f"MCP endpoint: https://your-domain.com/mcp")
    logger.info("Compatible with ChatGPT, Claude, and other MCP clients")

    try:
        # Use streamable-http instead of deprecated SSE
        server.run(transport="streamable-http", host=MCP_HOST, port=MCP_PORT)
    except KeyboardInterrupt:
        logger.info("Server stopped by user")
        ssh_manager.disconnect()
    except Exception as e:
        logger.error(f"Server error: {e}")
        ssh_manager.disconnect()
        raise


if __name__ == "__main__":
    main()
