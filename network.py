import socket
import select
import time
import struct
import logging
from typing import Dict, Optional
from config import *
from models import *
from user_manager import UserManager
from packet_handler import (PacketFactory, LoginPacketC2S, ConnectPacketC2S,
                            ChatPacketC2S, ConnectPacketS2C, ConnectBSSIDPacketS2C,
                            ScanPacketS2C, DisconnectPacketS2C, ChatPacketS2C)
from utils import ip_to_string
from debug_logger import setup_logger

logger = setup_logger()

class NetworkManager:
    def __init__(self, user_manager: UserManager, status_manager):
        self.user_manager = user_manager
        self.status_manager = status_manager
        self.running = False
        self.server_socket: Optional[socket.socket] = None
        # FIX: Dict untuk O(1) lookup socket → user (menggantikan linear scan)
        self._socket_to_user: Dict[socket.socket, UserNode] = {}
        # Backref ke UserManager untuk pemanggilan queue send
        try:
            self.user_manager.network = self
        except Exception:
            pass

    def start_server(self, port: int) -> bool:
        """Start the network server"""
        self.server_socket = self._create_listen_socket(port)
        if not self.server_socket:
            return False

        self.running = True
        logger.info(f"Listening for connections on TCP Port {port}")
        self.status_manager.update_status()
        return True

    def stop_server(self):
        """Stop the network server"""
        self.running = False
        if self.server_socket:
            self.server_socket.close()
            self.server_socket = None

    def server_loop(self):
        """Main server event loop."""
        while self.running:
            try:
                # Build lists of sockets to monitor (snapshot for safety)
                read_sockets = []
                if self.server_socket:
                    read_sockets.append(self.server_socket)
                read_sockets.extend(list(self._socket_to_user.keys()))

                # Write sockets: those with pending tx data
                write_sockets = [s for s, u in self._socket_to_user.items() if getattr(u, 'tx_pos', 0) < len(getattr(u, 'tx_buffer', b''))]

                if not (read_sockets or write_sockets):
                    time.sleep(0.1)
                    continue

                # Block until event or timeout
                try:
                    readable, writable, _ = select.select(read_sockets, write_sockets, [], 1.0)
                except (select.error, ValueError):
                    # Socket list berubah di tengah jalan (user baru/keluar), ulang
                    continue

                # Handle writable sockets first (flush TX queues)
                for sock in writable:
                    user = self._socket_to_user.get(sock)
                    if not user:
                        continue
                    try:
                        if user.tx_pos < len(user.tx_buffer):
                            mv = memoryview(user.tx_buffer)[user.tx_pos:]
                            sent = sock.send(mv)
                            if sent > 0:
                                user.tx_pos += sent
                                if user.tx_pos >= len(user.tx_buffer):
                                    # buffer drained
                                    user.tx_buffer = bytearray()
                                    user.tx_pos = 0
                    except BlockingIOError:
                        pass
                    except ConnectionError as e:
                        logger.info(f"🔌 Connection lost for {user.resolver.name}: {e}")
                        self._disconnect_user(user)
                    except Exception as e:
                        logger.error(f"Error sending to {getattr(user, 'resolver', '')}: {e}", exc_info=True)
                        self._disconnect_user(user)

                # Then handle readable sockets
                for sock in readable:
                    if sock is self.server_socket:
                        self._accept_connections()
                    else:
                        user = self._socket_to_user.get(sock)
                        if user:
                            try:
                                self._process_user_data(user)
                            except Exception as e:
                                logger.error(f"Error processing user {user.resolver.name}: {e}",
                                             exc_info=True)
                                self._disconnect_user(user)

                # Cek timeout user setiap ~1 detik (karena select timeout = 1s)
                self._check_timeouts()

                # Tulis status ke disk jika perlu (throttled, max 1x per 5 detik)
                self.status_manager.update_status_if_needed()

            except Exception as e:
                logger.error(f"Server loop error: {e}", exc_info=True)
                break

        # Cleanup
        self.user_manager.free_database()
        if self.server_socket:
            self.server_socket.close()

    def _create_listen_socket(self, port: int) -> Optional[socket.socket]:
        """Create listening socket"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setblocking(False)
            sock.bind(('0.0.0.0', port))
            sock.listen(SERVER_LISTEN_BACKLOG)
            logger.info(f"✅ Server socket created and bound to port {port}")
            return sock
        except Exception as e:
            logger.error(f"Failed to create listen socket: {e}")
            return None

    def queue_user_packet(self, user: UserNode, data: bytes) -> int:
        """Enqueue bytes to a user's transmit queue (non-blocking).

        Returns number of bytes queued.
        """
        if not user or not user.stream:
            return 0
        try:
            if not isinstance(data, (bytes, bytearray)):
                data = bytes(data)

            # Try to extract opcode and a possible nickname for logging
            opcode = data[0] if len(data) > 0 else 0
            name = ""
            try:
                start = 1
                end = start + ADHOCCTL_NICKNAME_LEN
                if len(data) >= end:
                    name_bytes = data[start:end]
                elif len(data) > start:
                    name_bytes = data[start:]
                else:
                    name_bytes = b''
                name = name_bytes.split(b'\x00', 1)[0].decode('utf-8', errors='ignore')
            except Exception:
                name = ""

            # Ensure tx buffer exists
            if not hasattr(user, 'tx_buffer'):
                user.tx_buffer = bytearray()
                user.tx_pos = 0
            user.tx_buffer.extend(data)

            try:
                user_display = str(getattr(user.resolver, 'name', user.resolver))
            except Exception:
                user_display = "unknown"
            logger.debug(f"Queued {len(data)} bytes to {user_display} (opcode=0x{opcode:02X}, name={name})")
            return len(data)
        except Exception as e:
            logger.error(f"Error queueing packet for {getattr(user, 'resolver', '')}: {e}")
            return 0

    def _disconnect_user(self, user: UserNode):
        """Helper: hapus dari socket map lalu logout."""
        self._unregister_socket(user)
        self.user_manager.logout_user(user)
        self.status_manager.mark_dirty()

    def _unregister_socket(self, user: UserNode):
        """Hapus socket user dari lookup dict."""
        if user.stream and user.stream in self._socket_to_user:
            del self._socket_to_user[user.stream]
        # Clear any pending TX data to free memory
        try:
            user.tx_buffer = bytearray()
            user.tx_pos = 0
        except Exception:
            pass

    def _accept_connections(self):
        """Accept semua koneksi pending"""
        try:
            while True:
                client_sock, client_addr = self.server_socket.accept()
                client_sock.setblocking(False)
                ip_bytes = socket.inet_aton(client_addr[0])
                ip = struct.unpack('<I', ip_bytes)[0]
                logger.info(f"🔗 New connection from {client_addr[0]}:{client_addr[1]}")

                user = self.user_manager.login_user_stream(client_sock, ip)
                if user:
                    self._socket_to_user[client_sock] = user
                    self.status_manager.mark_dirty()
        except BlockingIOError:
            pass  # Tidak ada koneksi pending lagi
        except Exception as e:
            logger.error(f"Accept error: {e}", exc_info=True)

    def _check_timeouts(self):
        """Cek semua user, logout yang timeout."""
        current = self.user_manager.users
        while current:
            next_user = current.next
            if self.user_manager.get_user_state(current) == USER_STATE_TIMED_OUT:
                logger.info(f"⏰ User {current.resolver.name} timed out")
                self._disconnect_user(current)
            current = next_user

    def _process_user_data(self, user: UserNode):
        """Process data untuk satu user"""
        # FIX: Cek buffer overflow sebelum recv
        available = 1024 - user.rx_pos
        if available <= 0:
            logger.warning(f"⚠️ RX buffer full for {user.resolver.name}, disconnecting")
            self._disconnect_user(user)
            return

        try:
            data = user.stream.recv(available)
            if data:
                logger.debug(f"Recv {len(data)} bytes from {user.resolver.name}")
                user.rx_buffer[user.rx_pos:user.rx_pos + len(data)] = data
                user.rx_pos += len(data)
                user.last_recv = time.time()
            else:
                # Empty recv = koneksi ditutup oleh client
                logger.info(f"🔌 Connection closed by {user.resolver.name}")
                self._disconnect_user(user)
                return
        except BlockingIOError:
            pass  # Tidak ada data, normal
        except ConnectionError as e:
            logger.info(f"🔌 Connection lost for {user.resolver.name}: {e}")
            self._disconnect_user(user)
            return

        if user.rx_pos > 0:
            self._handle_user_packets(user)

    def _handle_user_packets(self, user: UserNode):
        """Route paket berdasarkan state user"""
        state = self.user_manager.get_user_state(user)

        if state == USER_STATE_WAITING:
            self._handle_waiting_state(user)
        elif state == USER_STATE_LOGGED_IN:
            self._handle_logged_in_state(user)

    def _handle_waiting_state(self, user: UserNode):
        """Handle paket untuk user yang belum login"""
        if user.rx_pos < 1:
            return

        opcode = user.rx_buffer[0]

        if opcode == OPCODE_LOGIN:
            if user.rx_pos >= 144:
                packet_data = bytes(user.rx_buffer[:144])
                logger.info(f"RAW LOGIN: {packet_data[:20]}")

                packet = PacketFactory.create_packet(packet_data)
                logger.info(f"PARSED: {packet}")

                if packet and isinstance(packet, LoginPacketC2S):
                    logger.info(f"✅ LOGIN from {ip_to_string(user.resolver.ip)}")

                    user.clear_rx_buffer(144)

                    if self.user_manager.login_user_data(user, packet):
                        self.status_manager.mark_dirty()
                    else:
                        self._unregister_socket(user)
                else:
                    logger.info(f"❌ Invalid login packet from {ip_to_string(user.resolver.ip)}")
                    self._disconnect_user(user)
            else:
                logger.debug(f"Waiting for LOGIN: {user.rx_pos}/144 bytes")
        else:
            logger.info(f"❌ Unexpected opcode 0x{opcode:02X} in WAITING state from {ip_to_string(user.resolver.ip)}")
            self._disconnect_user(user)

    def _handle_logged_in_state(self, user: UserNode):
        """Handle paket untuk user yang sudah login"""
        if user.rx_pos < 1:
            return

        opcode = user.rx_buffer[0]

        if opcode == OPCODE_PING:
            user.clear_rx_buffer(1)
            logger.debug(f"PING from {user.resolver.name}")

        elif opcode == OPCODE_CONNECT:
            if user.rx_pos >= 9:
                packet_data = bytes(user.rx_buffer[:9])
                packet = PacketFactory.create_packet(packet_data)

                if packet and isinstance(packet, ConnectPacketC2S):
                    user.clear_rx_buffer(9)
                    logger.info(f"🔗 CONNECT from {user.resolver.name} → group: {packet.group}")

                    # FIX: Semua logic broadcast connect & BSSID sekarang di user_manager.connect_user()
                    self.user_manager.connect_user(user, packet.group)
                    self.status_manager.mark_dirty()
                else:
                    logger.info(f"❌ Invalid CONNECT packet from {user.resolver.name}")
            else:
                logger.debug(f"Waiting for CONNECT: {user.rx_pos}/9 bytes")

        elif opcode == OPCODE_DISCONNECT:
            user.clear_rx_buffer(1)
            logger.info(f"🔌 DISCONNECT from {user.resolver.name}")
            self.user_manager.disconnect_user(user)
            self.status_manager.mark_dirty()

        elif opcode == OPCODE_SCAN:
            user.clear_rx_buffer(1)
            logger.info(f"🔍 SCAN from {user.resolver.name}")
            self._send_scan_results(user)

        elif opcode == OPCODE_CHAT:
            if user.rx_pos >= 65:
                packet_data = bytes(user.rx_buffer[:65])
                packet = PacketFactory.create_packet(packet_data)

                if packet and isinstance(packet, ChatPacketC2S):
                    user.clear_rx_buffer(65)
                    logger.debug(f"💬 CHAT from {user.resolver.name}: {packet.message}")
                    self._spread_message(user, packet.message)
                else:
                    logger.info(f"❌ Invalid CHAT packet from {user.resolver.name}")
            else:
                logger.debug(f"Waiting for CHAT: {user.rx_pos}/65 bytes")

        else:
            logger.info(f"❌ Unknown opcode 0x{opcode:02X} from {user.resolver.name}")
            self._disconnect_user(user)

    def _send_scan_results(self, user: UserNode):
        """Kirim hasil scan group ke user"""
        if user.group:
            logger.info(f"❌ {user.resolver.name} scan saat sudah dalam group")
            self._disconnect_user(user)
            return

        if not user.game:
            logger.debug(f"❌ {user.resolver.name} tidak punya game")
            return

        groups_sent = 0
        group_node = user.game.group
        while group_node:
            founder = self.user_manager._get_group_founder(group_node)

            if founder:
                scan_packet = ScanPacketS2C()
                scan_packet.group = group_node.group
                scan_packet.mac = founder.resolver.mac
                try:
                    if self.queue_user_packet(user, scan_packet.pack()) > 0:
                        groups_sent += 1
                except Exception as e:
                    logger.error(f"Error queueing scan result: {e}")

            group_node = group_node.next

        try:
            self.queue_user_packet(user, bytes([OPCODE_SCAN_COMPLETE]))
            logger.info(f"✅ Scan: {groups_sent} groups → {user.resolver.name}")
        except Exception as e:
            logger.error(f"Error queueing scan complete: {e}")

    def _spread_message(self, user: UserNode, message: str):
        """Broadcast chat ke semua member group"""
        if not user.group:
            logger.info(f"❌ {user.resolver.name} chat tanpa group")
            self._disconnect_user(user)
            return

        counter = 0
        peer = user.group.player
        while peer:
            if peer != user:
                chat_packet = ChatPacketS2C()
                chat_packet.message = message
                chat_packet.name.data = user.resolver.name.data
                try:
                    if self.queue_user_packet(peer, chat_packet.pack()) > 0:
                        counter += 1
                except Exception as e:
                    logger.error(f"Error queueing chat to {peer.resolver.name}: {e}")
            peer = peer.group_next

        if counter > 0:
            game_str = str(user.game.game) if user.game else "unknown"
            group_str = str(user.group.group) if user.group else "unknown"
            logger.info(f"💬 {user.resolver.name} → {counter} players in {game_str}/{group_str}")
