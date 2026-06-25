import struct
from typing import Optional
from models import *
from config import *

class PacketBase:
    def __init__(self, opcode: int = 0):
        self.opcode = opcode
    
    def pack(self) -> bytes:
        return struct.pack('B', self.opcode)
    
    @classmethod
    def unpack(cls, data: bytes):
        opcode = struct.unpack('B', data[:1])[0]
        return cls(opcode)

class LoginPacketC2S(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_LOGIN)
        self.mac = SceNetEtherAddr()
        self.name = SceNetAdhocctlNickname()
        self.game = SceNetAdhocctlProductCode()
    
    def pack(self) -> bytes:
        return super().pack() + self.mac.data + self.name.data + self.game.data
    
    @classmethod
    def unpack(cls, data: bytes):
        packet = cls()
        packet.opcode = struct.unpack('B', data[0:1])[0]
        packet.mac = SceNetEtherAddr(data[1:7])
        packet.name = SceNetAdhocctlNickname(data[7:135])
        packet.game = SceNetAdhocctlProductCode(data[135:144])
        return packet

class ConnectPacketC2S(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_CONNECT)
        self.group = SceNetAdhocctlGroupName()
    
    def pack(self) -> bytes:
        return super().pack() + self.group.data
    
    @classmethod
    def unpack(cls, data: bytes):
        packet = cls()
        packet.opcode = struct.unpack('B', data[0:1])[0]
        packet.group = SceNetAdhocctlGroupName(data[1:9])
        return packet

class ChatPacketC2S(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_CHAT)
        self.message = ""
    
    def pack(self) -> bytes:
        msg_bytes = self.message.encode('utf-8')[:63]
        padded_msg = msg_bytes + b'\x00' * (64 - len(msg_bytes))
        return super().pack() + padded_msg
    
    @classmethod
    def unpack(cls, data: bytes):
        packet = cls()
        packet.opcode = struct.unpack('B', data[0:1])[0]
        message_data = data[1:65]
        packet.message = message_data.split(b'\x00')[0].decode('utf-8', errors='ignore')
        return packet

# S2C Packets (Server to Client)
class ConnectPacketS2C(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_CONNECT)
        self.name = SceNetAdhocctlNickname()
        self.mac = SceNetEtherAddr()
        self.ip = 0
    
    def pack(self) -> bytes:
        return super().pack() + self.name.data + self.mac.data + struct.pack('<I', self.ip)

class ConnectBSSIDPacketS2C(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_CONNECT_BSSID)
        self.mac = SceNetEtherAddr()
    
    def pack(self) -> bytes:
        return super().pack() + self.mac.data
        
class ScanPacketS2C(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_SCAN)
        self.group = SceNetAdhocctlGroupName()
        self.mac = SceNetEtherAddr()
    
    def pack(self) -> bytes:
        return super().pack() + self.group.data + self.mac.data
        
class DisconnectPacketS2C(PacketBase):
    def __init__(self):
        super().__init__(OPCODE_DISCONNECT)
        self.ip = 0
    
    def pack(self) -> bytes:
        return super().pack() + struct.pack('<I', self.ip)
        
class ChatPacketS2C:
    def __init__(self):
        self.base = ChatPacketC2S()
        self.name = SceNetAdhocctlNickname()
    
    def pack(self) -> bytes:
        return self.base.pack() + self.name.data

class PacketFactory:
    @staticmethod
    def create_packet(data: bytes) -> Optional[PacketBase]:
        if not data:
            return None
        
        opcode = data[0]
        
        if opcode == OPCODE_LOGIN:
            return LoginPacketC2S.unpack(data)
        elif opcode == OPCODE_CONNECT:
            return ConnectPacketC2S.unpack(data)
        elif opcode == OPCODE_CHAT:
            return ChatPacketC2S.unpack(data)
        elif opcode in [OPCODE_PING, OPCODE_DISCONNECT, OPCODE_SCAN]:
            return PacketBase(opcode)
        
        return None
        
__all__ = [
    'PacketBase',
    'LoginPacketC2S', 
    'ConnectPacketC2S',
    'ChatPacketC2S',
    'ConnectPacketS2C',
    'ConnectBSSIDPacketS2C', 
    'ScanPacketS2C',
    'DisconnectPacketS2C',
    'ChatPacketS2C',
    'PacketFactory'
]