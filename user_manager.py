import time
import socket
from typing import Optional
from models import *
from config import *
from packet_handler import *
from utils import ip_to_string
from debug_logger import setup_logger

logger = setup_logger()

class UserManager:
    def __init__(self, database_manager=None):
        self.user_count = 0
        self.users: Optional[UserNode] = None
        self.games: Optional[GameNode] = None
        self.database = database_manager
        # Backref to network manager (set by NetworkManager.__init__)
        self.network = None

    def login_user_stream(self, sock: socket.socket, ip: int) -> Optional[UserNode]:
        """Login user with socket connection."""
        if self.user_count >= SERVER_USER_MAXIMUM:
            print("Server user maximum reached")
            sock.close()
            return None

        # Check for duplicate IP
        current = self.users
        while current:
            if current.resolver.ip == ip:
                print(f"Duplicate IP connection from {ip_to_string(ip)}")
                break
            current = current.next

        # Create new user node
        user = UserNode()
        user.stream = sock
        user.resolver.ip = ip
        user.last_recv = time.time()

        # Add to user list
        user.next = self.users
        if self.users:
            self.users.prev = user
        self.users = user

        self.user_count += 1
        print(f"New connection from {ip_to_string(ip)}")
        return user

    def login_user_data(self, user: UserNode, data: 'LoginPacketC2S') -> bool:
        """Process user login data"""
        # Validate product code
        valid_product = True
        product_str = str(data.game)

        for char in product_str:
            if not (('A' <= char <= 'Z') or ('0' <= char <= '9')):
                valid_product = False
                break

        # Validate packet data
        if (not valid_product or
            data.mac.data == b'\xFF\xFF\xFF\xFF\xFF\xFF' or
            data.mac.data == b'\x00\x00\x00\x00\x00\x00' or
            not data.name.data or data.name.data[0] == 0):

            print(f"Invalid login packet from {ip_to_string(user.resolver.ip)}")
            self.logout_user(user)
            return False

        # Game product override (cross-region linking)
        self.game_product_override(data.game)

        # Find or create game
        game = self._find_or_create_game(data.game)
        if not game:
            self.logout_user(user)
            return False

        # Update user info
        user.resolver.mac = data.mac
        user.resolver.name = data.name
        user.game = game
        game.playercount += 1

        ip_str = ip_to_string(user.resolver.ip)
        game_str = str(data.game)
        print(f"{user.resolver.name} (MAC: {user.resolver.mac} - IP: {ip_str}) started playing {game_str}")
        return True

    def logout_user(self, user: UserNode):
        """Logout user and cleanup resources"""
        # Disconnect from group if connected
        if user.group:
            self.disconnect_user(user)

        # Ensure socket unregistered from network manager if present
        if hasattr(self, 'network') and self.network:
            try:
                self.network._unregister_socket(user)
            except Exception:
                pass

        # Remove from user list
        if user.prev is None:
            self.users = user.next
        else:
            user.prev.next = user.next

        if user.next:
            user.next.prev = user.prev

        # Close socket
        if user.stream:
            try:
                user.stream.close()
            except Exception:
                pass

        # Handle game cleanup
        if user.game:
            ip_str = ip_to_string(user.resolver.ip)
            game_str = str(user.game.game)
            print(f"{user.resolver.name} (MAC: {user.resolver.mac} - IP: {ip_str}) stopped playing {game_str}")
            user.game.playercount -= 1
            if user.game.playercount == 0:
                self._remove_game(user.game)
        else:
            print(f"Dropped connection to {ip_to_string(user.resolver.ip)}")

        self.user_count -= 1

    def _get_group_founder(self, group: GroupNode) -> Optional[UserNode]:
        """Get founder of group (first player / tail of group linked list)."""
        if not group or not group.player:
            return None
        founder = group.player
        while founder.group_next:
            founder = founder.group_next
        return founder

    def connect_user(self, user: UserNode, group_name: SceNetAdhocctlGroupName):
        """Connect user to game group — FIXED BSSID logic."""
        # Validate group name
        valid_group = True
        group_str = str(group_name)

        for char in group_str:
            if char == '\0':
                break
            if not (('A' <= char <= 'Z') or
                   ('a' <= char <= 'z') or
                   ('0' <= char <= '9')):
                valid_group = False
                break

        if not valid_group:
            print(f"Invalid group name: {group_str}")
            self.logout_user(user)
            return

        if user.group:
            print(f"User already in group {user.group.group}")
            self.logout_user(user)
            return

        group = self._find_or_create_group(user.game, group_name)
        if not group:
            self.logout_user(user)
            return

        # Determine BSSID (founder MAC) BEFORE adding new user
        founder = self._get_group_founder(group)
        if founder:
            bssid_mac = founder.resolver.mac
            is_founder = False
        else:
            bssid_mac = user.resolver.mac  # User pertama jadi founder
            is_founder = True

        # Notify all existing peers about new user
        peer = group.player
        while peer:
            # Send new user to existing peer
            connect_packet = ConnectPacketS2C()
            connect_packet.name = user.resolver.name
            connect_packet.mac = user.resolver.mac
            connect_packet.ip = user.resolver.ip
            packet_bytes = connect_packet.pack()
            try:
                try:
                    peer_name = str(getattr(peer.resolver, 'name', peer.resolver))
                except Exception:
                    peer_name = "unknown"
                logger.debug(f"QUEUE Connect S2C -> peer {peer_name} len={len(packet_bytes)} opcode=0x{packet_bytes[0]:02X} name={user.resolver.name} data={packet_bytes[:64].hex()}")
                if hasattr(self, 'network') and self.network:
                    self.network.queue_user_packet(peer, packet_bytes)
                else:
                    peer.stream.send(packet_bytes)
            except Exception:
                logger.exception("Error sending connect packet to peer")
                pass

            # Send existing peer to new user
            connect_packet2 = ConnectPacketS2C()
            connect_packet2.name = peer.resolver.name
            connect_packet2.mac = peer.resolver.mac
            connect_packet2.ip = peer.resolver.ip
            packet2_bytes = connect_packet2.pack()
            try:
                logger.debug(f"QUEUE Connect S2C -> new user {user.resolver.name} len={len(packet2_bytes)} opcode=0x{packet2_bytes[0]:02X} name={peer.resolver.name} data={packet2_bytes[:64].hex()}")
                if hasattr(self, 'network') and self.network:
                    self.network.queue_user_packet(user, packet2_bytes)
                else:
                    user.stream.send(packet2_bytes)
            except Exception:
                logger.exception("Error sending connect packet to new user")
                pass

            peer = peer.group_next

        # Add user to group (insert at head)
        user.group_next = group.player
        if group.player:
            group.player.group_prev = user
        group.player = user
        user.group = group
        group.playercount += 1

        # Send BSSID to ALL members (including new user)
        bssid_packet = ConnectBSSIDPacketS2C()
        bssid_packet.mac = bssid_mac

        bssid_bytes = bssid_packet.pack()

        peer = group.player
        while peer:
            try:
                logger.debug(f"QUEUE BSSID -> {str(getattr(peer.resolver,'name',peer.resolver))} mac={bssid_mac} len={len(bssid_bytes)} data={bssid_bytes.hex()}")
                if hasattr(self, 'network') and self.network:
                    self.network.queue_user_packet(peer, bssid_bytes)
                else:
                    peer.stream.send(bssid_bytes)
            except Exception:
                logger.exception("Error sending BSSID")
                pass
            peer = peer.group_next

        ip_str = ip_to_string(user.resolver.ip)
        game_str = str(user.game.game)
        group_str = str(group_name)
        role = "(founder)" if is_founder else ""
        print(f"{user.resolver.name} joined {game_str} group {group_str} {role}")

    def disconnect_user(self, user: UserNode):
        """Disconnect user from game group"""
        if not user.group:
            print("User not in any group")
            self.logout_user(user)
            return

        # Remove from group list
        if user.group_prev is None:
            user.group.player = user.group_next
        else:
            user.group_prev.group_next = user.group_next

        if user.group_next:
            user.group_next.group_prev = user.group_prev

        user.group.playercount -= 1

        # Notify remaining peers with disconnecting user's IP
        peer = user.group.player
        while peer:
            disconnect_packet = DisconnectPacketS2C()
            disconnect_packet.ip = user.resolver.ip
            try:
                if hasattr(self, 'network') and self.network:
                    self.network.queue_user_packet(peer, disconnect_packet.pack())
                else:
                    peer.stream.send(disconnect_packet.pack())
            except Exception:
                pass
            peer = peer.group_next

        ip_str = ip_to_string(user.resolver.ip)
        game_str = str(user.game.game)
        group_str = str(user.group.group)
        print(f"{user.resolver.name} left {game_str} group {group_str}")

        if user.group.playercount == 0:
            self._remove_group(user.group)

        user.group = None
        user.group_next = None
        user.group_prev = None

    def get_user_state(self, user: UserNode) -> int:
        """Get current user state"""
        if (time.time() - user.last_recv) >= SERVER_USER_TIMEOUT:
            return USER_STATE_TIMED_OUT
        elif user.game is None:
            return USER_STATE_WAITING
        else:
            return USER_STATE_LOGGED_IN

    def _find_or_create_game(self, product_code: SceNetAdhocctlProductCode) -> Optional[GameNode]:
        current = self.games
        while current:
            if current.game.data == product_code.data:
                return current
            current = current.next

        game = GameNode()
        game.game = product_code
        game.next = self.games
        if self.games:
            self.games.prev = game
        self.games = game
        return game

    def _remove_game(self, game: GameNode):
        if game.prev is None:
            self.games = game.next
        else:
            game.prev.next = game.next
        if game.next:
            game.next.prev = game.prev

    def _find_or_create_group(self, game: GameNode, group_name: SceNetAdhocctlGroupName) -> Optional[GroupNode]:
        current = game.group
        while current:
            if current.group.data == group_name.data:
                return current
            current = current.next

        group = GroupNode()
        group.game = game
        group.group = group_name
        group.next = game.group
        if game.group:
            game.group.prev = group
        game.group = group
        game.groupcount += 1
        return group

    def _remove_group(self, group: GroupNode):
        if group.prev is None:
            group.game.group = group.next
        else:
            group.prev.next = group.next
        if group.next:
            group.next.prev = group.prev
        group.game.groupcount -= 1

    def game_product_override(self, product: SceNetAdhocctlProductCode):
        if self.database:
            self.database.game_product_override(product)
        else:
            print(f"Game product: {str(product)} (no database for cross-linking)")

    def free_database(self):
        """Cleanup all users on shutdown"""
        current = self.users
        while current:
            next_user = current.next
            self.logout_user(current)
            current = next_user
