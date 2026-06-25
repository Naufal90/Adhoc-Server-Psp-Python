import socket
import struct
import time
from typing import Tuple
from debug_logger import setup_logger

logger = setup_logger()

def enable_address_reuse(sock: socket.socket):
    """Enable SO_REUSEADDR on socket"""
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

def change_blocking_mode(sock: socket.socket, nonblocking: bool):
    """Change socket blocking mode"""
    sock.setblocking(not nonblocking)

def ip_to_string(ip: int) -> str:
    """Convert network byte order IP to string"""
    return socket.inet_ntoa(struct.pack('>I', ip))

def create_listen_socket(port: int) -> socket.socket:
    """Create listening socket bound to specified port"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        enable_address_reuse(sock)
        change_blocking_mode(sock, True)

        sock.bind(('0.0.0.0', port))
        sock.listen(128)

        return sock
    except Exception as e:
        logger.error(f"Failed to create listen socket: {e}")
        return None

def strcpyxml(out: str, in_str: str, size: int) -> str:
    """Escape XML sequences to avoid malformed XML"""
    if not out or not in_str or size <= 0:
        return None

    result = ""
    for char in in_str:
        if len(result) >= size - 1:
            break

        if char == '"':
            if len(result) + 6 < size:
                result += "&quot;"
        elif char == '<':
            if len(result) + 4 < size:
                result += "&lt;"
        elif char == '>':
            if len(result) + 4 < size:
                result += "&gt;"
        elif char == '&':
            if len(result) + 5 < size:
                result += "&amp;"
        else:
            result += char

    return result
    
def find_available_port(base_port: int, max_tries: int = 100) -> int:
    """Mencari port TCP yang tersedia mulai dari base_port."""
    for offset in range(max_tries):
        port = base_port + offset
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(('0.0.0.0', port))
            return port # Berhasil bind, port ini free
        except OSError:
            continue
            
    return base_port # Fallback ke port awal jika semua penuh (sangat jarang terjadi)