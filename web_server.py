import http.server
import socketserver
import os
import threading
import logging

# FIX: Buat custom TCPServer agar allow_reuse_address = True
# Ini mencegah error "Address already in use" saat server restart
class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True
    allow_reuse_port = True

class StatusFileHandler(http.server.SimpleHTTPRequestHandler):
    """Custom handler untuk serving status.xml"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.join(os.path.dirname(__file__), 'www'), **kwargs)
    
    def log_message(self, format, *args):
        logging.getLogger(__name__).debug(f"HTTP: {format % args}")
    
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        super().end_headers()

class WebServer:
    """Web server untuk serving status file"""
    
    def __init__(self, port=8080): # FIX: Default port 8080, bukan 80 (karena ini Termux)
        self.port = port
        self.server = None
        self.thread = None
        self.running = False
        self.logger = logging.getLogger(__name__)
    
    def start(self):
        """Start web server di thread terpisah"""
        try:
            www_dir = os.path.join(os.path.dirname(__file__), 'www')
            if not os.path.exists(www_dir):
                os.makedirs(www_dir)
                self.logger.info(f"📁 Created www directory at {www_dir}")
            
            # FIX: Gunakan ReusableTCPServer agar tidak error "Address already in use"
            self.server = ReusableTCPServer(("", self.port), StatusFileHandler)
            self.running = True
            
            self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.thread.start()
            
            self.logger.info(f"🌐 Web server started on port {self.port}")
            return True
            
        except PermissionError:
            self.logger.error(f"❌ Permission denied to bind to port {self.port}.")
            return False
        except OSError as e:
            self.logger.error(f"❌ Failed to start web server on port {self.port}: {e}")
            return False
    
    def stop(self):
        """Stop web server"""
        self.running = False
        if self.server:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass