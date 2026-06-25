import os
import time
import socket
import struct
import json
import logging
from models import *
from config import *
from game_db import get_game_info
from debug_logger import setup_logger

logger = setup_logger()

class StatusManager:
    def __init__(self, user_manager, database=None):
        self.user_manager = user_manager
        self.database = database
        self.last_update_time = 0
        self.update_interval = 3  # Update file setiap 3 detik
        self.www_dir = os.path.dirname(SERVER_STATUS_XMLOUT)
        self.data_file = os.path.join(self.www_dir, "data.json")
        logger.info("✅ StatusManager initialized")
    
    def mark_dirty(self):
        """Paksa update pada cycle berikutnya"""
        self.last_update_time = 0
    
    def update_status_if_needed(self):
        """Update status JSON hanya jika sudah waktunya atau ada perubahan"""
        current_time = time.time()
        if (current_time - self.last_update_time) >= self.update_interval:
            self.update_status()
    
    def update_status(self):
        """Tulis status server ke file JSON"""
        self.last_update_time = time.time()
        
        # Pastikan folder www ada
        if self.www_dir and not os.path.exists(self.www_dir):
            os.makedirs(self.www_dir)
        
        json_data = self._generate_json()
        
        try:
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Gagal menulis data.json: {e}")

    def _generate_json(self) -> dict:
        """Generate dictionary data mentah"""
        total_players = self.user_manager.user_count
        
        games_list = []
        game_node = self.user_manager.games
        
        while game_node:
            if game_node.playercount > 0:
                product_id = str(game_node.game)
                game_name, max_players = get_game_info(product_id)
                
                groups_list = []
                group_node = game_node.group
                
                while group_node:
                    if group_node.playercount > 0:
                        group_name = str(group_node.group)
                        current_players = group_node.playercount
                        
                        players_list = []
                        player_node = group_node.player
                        
                        while player_node:
                            player_name = str(player_node.resolver.name)
                            
                            try:
                                ip_str = socket.inet_ntoa(struct.pack('<I', player_node.resolver.ip))
                            except:
                                ip_str = "0.0.0.0"
                                
                            players_list.append({
                                "name": player_name,
                                "ip": ip_str
                            })
                            
                            player_node = player_node.group_next
                            
                        groups_list.append({
                            "name": group_name,
                            "current_players": current_players,
                            "max_players": max_players,
                            "players": players_list
                        })
                        
                    group_node = group_node.next
                    
                games_list.append({
                    "id": product_id,
                    "name": game_name,
                    "max_players": max_players,
                    "groups": groups_list
                })
                
            game_node = game_node.next
            
        return {
            "total_players": total_players,
            "total_games": len(games_list),
            "games": games_list
        }