#!/usr/bin/env python3

import signal
import sys
import logging
import socket
from config import *
from user_manager import UserManager
from network import NetworkManager
from pipe_manager import PipeManager
from status_manager import StatusManager
from database import DatabaseManager
from debug_logger import setup_logger
from web_server import WebServer
from utils import ip_to_string, find_available_port

# FIX: Gunakan logging module — bisa diatur levelnya tanpa ubah kode
# Set ke DEBUG saat testing, INFO untuk production
#logging.basicConfig(
    #level=logging.INFO,
    #format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
#logger = logging.getLogger(__name__)
logger = setup_logger()

def get_local_ip():
    """Mendapatkan IP Lokal aktif (bukan 127.0.0.1)"""
    try:
        # Trik membuat koneksi dummy untuk melihat IP interface yang dipakai
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "IP_Lokal"
        
class PrometheusServer:
    def __init__(self):
        self.running = False
        self.database = DatabaseManager()
        self.user_manager = UserManager(self.database)
        # FIX: Pass database yang sama ke StatusManager (bukan buat koneksi ke-2)
        self.status_manager = StatusManager(self.user_manager, self.database)
        self.network_manager = NetworkManager(self.user_manager, self.status_manager)
        self.pipe_manager = PipeManager()
        # Default web server port (try privileged 80 first, fallback handled at start)
        self.web_server = WebServer(port=80)
    
    def start(self):
        """Start the Prometheus server"""
        logger.info("🚀 Starting Prometheus Server...")
        
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        if not self.database.initialize_database():
            logger.warning("⚠️  Database initialization failed, continuing without database...")
        
        # ==========================================
        # LOGIKA AUTO PORT UNTUK HTTP
        # ==========================================
        if AUTO_FIND_HTTP_PORT:
            http_port = find_available_port(SERVER_HTTP_PORT, AUTO_PORT_MAX_TRIES)
            if http_port != SERVER_HTTP_PORT:
                logger.warning(f"⚠️ Port HTTP {SERVER_HTTP_PORT} terpakai, auto-switch ke port {http_port}")
            self.web_server = WebServer(port=http_port)
            if not self.web_server.start():
                logger.warning("⚠️ Gagal menjalankan web server, melanjutkan tanpa dashboard web...")
        else:
            # Logika Manual Fallback (Default)
            self.web_server = WebServer(port=80)
            if not self.web_server.start():
                logger.warning("⚠️ Web server failed to start on port 80, attempting fallback to 8081...")
                self.web_server = WebServer(port=8081)
                if not self.web_server.start():
                    logger.warning("⚠️ Web server failed to start on fallback port 8081; status still written to www/")
        
        # Pipe non-critical, jangan stop server jika gagal
        self.pipe_manager.create_pipe()
        logger.info("STEP 1")
        
        # ==========================================
        # LOGIKA AUTO PORT UNTUK TCP GAME
        # ==========================================
        tcp_port = SERVER_PORT
        if AUTO_FIND_TCP_PORT:
            tcp_port = find_available_port(SERVER_PORT, AUTO_PORT_MAX_TRIES)
            if tcp_port != SERVER_PORT:
                logger.warning(f"⚠️ Port TCP {SERVER_PORT} terpakai, auto-switch ke port {tcp_port}")
                logger.warning("👉 GUNAKAN PORT INI DI PPSSPP ADHOC SERVER SETTING! 👈")
        
        if not self.network_manager.start_server(tcp_port):
            logger.error("❌ Failed to start network server")
            return 1
        
        # FIX: write_pipe sekarang non-blocking — tidak akan hang server
        self.pipe_manager.write_pipe(PIPE_START)
        logger.info("STEP 2")
        
        logger.info("✅ Server started successfully!")
        logger.info(f"📍 Listening for TCP Game on port: {tcp_port}")
        logger.info(f"📊 Status file: www/")
        
        if self.web_server and self.web_server.running:
            local_ip = get_local_ip()
            logger.info(f"📁 Status page: http://{local_ip}:{self.web_server.port}/")
        else:
            logger.info("📁 Web server tidak berjalan.")
            
        logger.info("⏹️  Press Ctrl+C to shutdown...")
        
        self.running = True
        try:
            self.network_manager.server_loop()
            logger.info("STEP 3")
        except KeyboardInterrupt:
            logger.info("\n🛑 Server interrupted by user")
        except Exception as e:
            logger.error(f"Server error: {e}", exc_info=True)
        
        self.pipe_manager.write_pipe(PIPE_STOP)
        self.pipe_manager.close_pipe()
        self.database.close()
        self.web_server.stop()
        
        logger.info("✅ Shutdown complete.")
        return 0
    
    def signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        logger.info(f"\n🛑 Received signal {signum}, shutting down...")
        self.running = False
        self.network_manager.stop_server()


def main():
    server = PrometheusServer()
    return server.start()


if __name__ == "__main__":
    sys.exit(main())
