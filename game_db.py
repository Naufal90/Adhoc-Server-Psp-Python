import json
import os
import logging
from debug_logger import setup_logger

logger = setup_logger()

# Path ke file database yang baru didownload
GAME_DB_FILE = "PSP.titles.json"

# Database PSP.titles.json TIDAK punya info max player. 
# Jadi kita buat dictionary kecil untuk game yang max playernya BUKAN 4.
MAX_PLAYERS_OVERRIDE = {
    # --- Monster Hunter Series ---
    "ULJM05800": 4, "ULJM-05800": 4,
    "ULUS10391": 4, "ULUS-10391": 4,
    "ULES01213": 4, "ULES-01213": 4,
    "NPJH50432": 4, "NPJH-50432": 4,
    "ULJM05500": 4, "ULJM-05500": 4,
    "UCUS98732": 4, "UCUS-98732": 4,
    
    # --- Dynasty Warriors / Warriors Orochi ---
    "ULJM05458": 4, "ULJM-05458": 4,
    "ULES01187": 4, "ULES-01187": 4,
    "ULJM06022": 4, "ULJM-06022": 4,
    
    # --- Rockstar Series ---
    "ULUS10160": 4, "ULUS-10160": 4,
    "ULES00182": 4, "ULES-00182": 4,
    "ULUS10141": 4, "ULUS-10141": 4,
    "ULUS10213": 2, "ULUS-10213": 2,
    
    # --- Racing ---
    "ULUS10265": 4, "ULUS-10265": 4,
    "ULES00486": 4, "ULES-00486": 4,
    "UCES00322": 8, "UCES-00322": 8,  # Wipeout Pure
    
    # --- RPG / Action ---
    "ULJM05356": 4, "ULJM-05356": 4,
    "ULJM05473": 4, "ULJM-05473": 4,
    "ULES01318": 4, "ULES-01318": 4,
    "NPUH10145": 4, "NPUH-10145": 4,
    "ULUS10439": 2, "ULUS-10439": 2,  # Dissidia 012
    "ULES01505": 2, "ULES-01505": 2,  # Dissidia 012 (EU)
    
    # --- Sports ---
    "ULUS10216": 4, "ULUS-10216": 4,
    "ULES00575": 4, "ULES-00575": 4,
}

DEFAULT_MAX_PLAYERS = 4

# Variabel penyimpan database di memory
_game_database = None
_normalized_db = None  # Database cadangan tanpa tanda hubung

def load_database():
    """Load PSP.titles.json ke memory sekali saja"""
    global _game_database, _normalized_db
    
    if _game_database is not None:
        return True
        
    if not os.path.exists(GAME_DB_FILE):
        logger.warning(f"⚠️ File {GAME_DB_FILE} tidak ditemukan! Nama game akan memakai ID.")
        _game_database = {}
        _normalized_db = {}
        return False
        
    try:
        with open(GAME_DB_FILE, 'r', encoding='utf-8') as f:
            _game_database = json.load(f)
            
        # MAGIC DISINI: Buat dictionary baru dengan key yang sudah dihilangkan tanda hubung dan spasi
        # Contoh: "ULJM-05800" akan jadi "ULJM05800"
        _normalized_db = {}
        for key, val in _game_database.items():
            clean_key = key.replace("-", "").replace(" ", "")
            _normalized_db[clean_key] = val
            
        logger.info(f"✅ Berhasil memuat database: {len(_game_database)} judul game")
        return True
    except Exception as e:
        logger.error(f"❌ Gagal memuat {GAME_DB_FILE}: {e}")
        _game_database = {}
        _normalized_db = {}
        return False

def get_game_info(product_id: str):
    """Mengembalikan (Nama Game, Max Player) berdasarkan ID Game"""
    # Pastikan database sudah di-load
    if _game_database is None:
        load_database()
        
    product_str = str(product_id).strip('\x00').strip()
    
    # 1. Cari Nama Game di JSON
    game_name = product_str  # Fallback jika tidak ditemukan
    
    if _game_database:
        # Prioritas 1: Cari exact match (ULJM05800)
        if product_str in _game_database:
            game_data = _game_database[product_str]
            
            # FIX: Cek apakah datanya string langsung atau dictionary
            if isinstance(game_data, dict):
                game_name = game_data.get("title") or game_data.get("name") or product_str
            elif isinstance(game_data, str):
                game_name = game_data
            
        # Prioritas 2: Cari di database yang sudah dinormalisasi (kalau di JSON pakai tanda hubung)
        elif _normalized_db:
            clean_id = product_str.replace("-", "").replace(" ", "")
            if clean_id in _normalized_db:
                game_data = _normalized_db[clean_id]
                
                # FIX: Cek apakah datanya string langsung atau dictionary
                if isinstance(game_data, dict):
                    game_name = game_data.get("title") or game_data.get("name") or product_str
                elif isinstance(game_data, str):
                    game_name = game_data
        
    # 2. Cari Max Player (cek ID asli, lalu ID normalisasi, lalu default)
    max_players = MAX_PLAYERS_OVERRIDE.get(product_str)
    if not max_players:
        clean_id = product_str.replace("-", "").replace(" ", "")
        max_players = MAX_PLAYERS_OVERRIDE.get(clean_id, DEFAULT_MAX_PLAYERS)
    
    return (game_name, max_players)