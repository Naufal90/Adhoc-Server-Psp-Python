import os
import errno
from config import *
from debug_logger import setup_logger

logger = setup_logger()

class PipeManager:
    def __init__(self):
        self.pipe_enabled = False
        self.pipe_reader_connected = False

    def create_pipe(self) -> bool:
        """Create named pipe for IPC"""
        try:
            if os.path.exists(PIPE_NAME):
                try:
                    os.unlink(PIPE_NAME)
                except:
                    pass

            os.mkfifo(PIPE_NAME, 0o666)
            self.pipe_enabled = True
            logger.info(f"✅ Named pipe created: {PIPE_NAME}")
            logger.info(f"💡 Note: Start pipe reader with: cat {PIPE_NAME} (in another terminal)")
            return True

        except Exception as e:
            logger.warning(f"⚠️  Pipe creation disabled: {e}")
            self.pipe_enabled = False
            return False

    def write_pipe(self, message: str) -> int:
        """Write message to pipe — NON-BLOCKING."""
        if not self.pipe_enabled:
            return -1

        clean_message = message.strip()

        try:
            # O_NONBLOCK: langsung raise OSError(ENXIO) jika tidak ada reader
            fd = os.open(PIPE_NAME, os.O_WRONLY | os.O_NONBLOCK)
            with os.fdopen(fd, 'w') as pipe:
                pipe.write(clean_message + '\n')
                pipe.flush()

            if not self.pipe_reader_connected:
                self.pipe_reader_connected = True
                logger.info(f"✅ Pipe reader connected! Sent: {clean_message}")
            else:
                logger.info(f"📤 Pipe message: {clean_message}")

            return len(clean_message)

        except OSError as e:
            if e.errno == errno.ENXIO:
                if self.pipe_reader_connected:
                    logger.info("⚠️  Pipe reader disconnected")
                    self.pipe_reader_connected = False
                return -2
            elif e.errno == errno.EAGAIN:
                return -2
            else:
                logger.error(f"❌ Pipe write error: {e}")
                return -1
        except Exception as e:
            logger.error(f"❌ Unexpected pipe error: {e}")
            return -1

    def close_pipe(self):
        """Cleanup pipe file"""
        if self.pipe_enabled and os.path.exists(PIPE_NAME):
            try:
                os.unlink(PIPE_NAME)
                logger.info("✅ Pipe cleaned up")
            except Exception as e:
                logger.warning(f"⚠️  Error cleaning up pipe: {e}")
