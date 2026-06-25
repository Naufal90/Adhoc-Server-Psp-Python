import time
import socket  # FIX #1: Missing import — caused NameError at runtime
import struct
from dataclasses import dataclass
from typing import Optional, List
from config import *

@dataclass
class SceNetEtherAddr:
    data: bytes  # 6 bytes
    
    def __init__(self, data: bytes = None):
        if data is None:
            self.data = bytes(ETHER_ADDR_LEN)
        else:
            self.data = data[:ETHER_ADDR_LEN]
    
    def __str__(self):
        return ":".join(f"{b:02X}" for b in self.data)

@dataclass
class SceNetAdhocctlGroupName:
    data: bytes  # 8 bytes
    
    def __init__(self, data: bytes = None):
        if data is None:
            self.data = bytes(ADHOCCTL_GROUPNAME_LEN)
        else:
            self.data = data[:ADHOCCTL_GROUPNAME_LEN]
    
    def __str__(self):
        return self.data.decode('ascii', errors='ignore').rstrip('\x00')

@dataclass
class SceNetAdhocctlNickname:
    data: bytes  # 128 bytes
    
    def __init__(self, data: bytes = None):
        if data is None:
            self.data = bytes(ADHOCCTL_NICKNAME_LEN)
        else:
            self.data = data[:ADHOCCTL_NICKNAME_LEN]
    
    def __str__(self):
        return self.data.decode('utf-8', errors='ignore').rstrip('\x00')

@dataclass
class SceNetAdhocctlProductCode:
    data: bytes  # 9 bytes
    
    def __init__(self, data: bytes = None):
        if data is None:
            self.data = bytes(PRODUCT_CODE_LENGTH)
        else:
            self.data = data[:PRODUCT_CODE_LENGTH]
    
    def __str__(self):
        return self.data.decode('ascii', errors='ignore').rstrip('\x00')

@dataclass
class ResolverInfo:
    mac: SceNetEtherAddr
    ip: int  # network byte order
    name: SceNetAdhocctlNickname

class UserNode:
    def __init__(self):
        self.next: Optional['UserNode'] = None
        self.prev: Optional['UserNode'] = None
        self.group_next: Optional['UserNode'] = None
        self.group_prev: Optional['UserNode'] = None
        self.resolver: ResolverInfo = ResolverInfo(
            SceNetEtherAddr(),
            0,
            SceNetAdhocctlNickname()
        )
        self.game: Optional['GameNode'] = None
        self.group: Optional['GroupNode'] = None
        self.stream: Optional[socket.socket] = None
        self.last_recv: float = time.time()
        self.rx_buffer: bytearray = bytearray(1024)
        self.rx_pos: int = 0
        # Transmit queue for non-blocking sends
        self.tx_buffer: bytearray = bytearray()
        self.tx_pos: int = 0
    
    def clear_rx_buffer(self, clear_size: int = -1):
        if clear_size == -1 or clear_size > self.rx_pos:
            clear_size = self.rx_pos
        self.rx_buffer = self.rx_buffer[clear_size:] + bytearray(clear_size)
        self.rx_pos -= clear_size

    def enqueue_tx(self, data: bytes):
        """Append bytes to transmit queue."""
        if not data:
            return
        self.tx_buffer.extend(data)

class GameNode:
    def __init__(self):
        self.next: Optional['GameNode'] = None
        self.prev: Optional['GameNode'] = None
        self.game: SceNetAdhocctlProductCode = SceNetAdhocctlProductCode()
        self.playercount: int = 0
        self.groupcount: int = 0
        self.group: Optional['GroupNode'] = None

class GroupNode:
    def __init__(self):
        self.next: Optional['GroupNode'] = None
        self.prev: Optional['GroupNode'] = None
        self.game: Optional[GameNode] = None
        self.group: SceNetAdhocctlGroupName = SceNetAdhocctlGroupName()
        self.playercount: int = 0
        self.player: Optional[UserNode] = None
